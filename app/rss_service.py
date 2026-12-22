import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from . import cache, config, database


def fetch_feed(feed_url: str):
    """
    Загружает RSS-ленту и возвращает список записей.
    """
    headers = {
        "User-Agent": config.USER_AGENT
    }

    try:
        response = requests.get(
            feed_url,
            headers=headers,
            timeout=config.HTTP_TIMEOUT
        )
        response.raise_for_status()

    except requests.RequestException as error:
        print(f"Ошибка загрузки ленты {feed_url}: {error}")
        return [], ""

    parsed = feedparser.parse(response.content)

    if parsed.bozo:
        print(f"Предупреждение при разборе ленты {feed_url}: {parsed.bozo_exception}")

    feed_link = getattr(parsed, "feed", {}).get("link", "")

    return parsed.entries, feed_link


def extract_html(entry) -> str:
    """
    Извлекает HTML-тело статьи из записи RSS.
    """
    content = entry.get("content")

    if content and len(content) > 0:
        return content[0].get("value", "")

    if entry.get("summary"):
        return entry.get("summary")

    if entry.get("description"):
        return entry.get("description")

    return ""


def html_to_text(html_text: str) -> str:
    """
    Преобразует HTML в обычный текст.
    """
    if not html_text:
        return ""

    soup = BeautifulSoup(html_text, "html.parser")

    for tag in soup(["script", "style"]):
        tag.decompose()

    text = soup.get_text(separator=" ", strip=True)

    return re.sub(r"\s+", " ", text).strip()


def format_entry_time(time_struct) -> str | None:
    """
    Преобразует время из формата feedparser в строку.
    """
    if not time_struct:
        return None

    return time.strftime("%Y-%m-%d %H:%M:%S", time_struct)


def normalize_image_url(raw_url: str, base_url: str) -> str | None:
    """
    Преобразует ссылку на изображение в абсолютную ссылку.
    """
    if not raw_url:
        return None

    raw_url = raw_url.strip()

    if raw_url.startswith("data:"):
        return None

    absolute_url = urljoin(base_url, raw_url)

    parsed = urlparse(absolute_url)

    if parsed.scheme not in {"http", "https"}:
        return None

    return absolute_url


def extract_images(entry, html_text: str, feed_link: str) -> list[str]:
    """
    Извлекает ссылки на изображения из записи RSS.

    Изображения могут находиться:
    - в media:content;
    - в media:thumbnail;
    - в enclosures;
    - в HTML-теле статьи внутри тегов <img>.
    """

    candidates = []

    # Изображения из media:content.
    for media in entry.get("media_content", []):
        url = media.get("url")

        if not url:
            continue

        media_type = str(media.get("type", "")).lower()
        medium = str(media.get("medium", "")).lower()

        if medium == "image" or media_type.startswith("image"):
            candidates.append(url)
        else:
            parsed_path = urlparse(url).path.lower()

            if parsed_path.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
                candidates.append(url)

    # Миниатюры.
    for thumbnail in entry.get("media_thumbnail", []):
        url = thumbnail.get("url")

        if url:
            candidates.append(url)

    # Вложения.
    for enclosure in entry.get("enclosures", []):
        url = enclosure.get("href") or enclosure.get("url")

        if not url:
            continue

        enclosure_type = str(enclosure.get("type", "")).lower()

        if enclosure_type.startswith("image"):
            candidates.append(url)

    # Изображения из HTML-тела.
    if html_text:
        soup = BeautifulSoup(html_text, "html.parser")

        for img in soup.find_all("img"):
            src = img.get("src")

            if not src:
                src = img.get("data-src")

            if not src:
                src = img.get("data-original")

            if not src:
                srcset = img.get("srcset")

                if srcset:
                    first_candidate = srcset.split(",")[0].strip()
                    src = first_candidate.split(" ")[0]

            if src:
                candidates.append(src)

    base_url = entry.get("link") or feed_link

    unique_urls = []
    seen = set()

    for raw_url in candidates:
        url = normalize_image_url(raw_url, base_url)

        if url and url not in seen:
            seen.add(url)
            unique_urls.append(url)

    return unique_urls


def save_entry(conn, source_name: str, entry, feed_link: str) -> bool:
    """
    Сохраняет одну запись ленты в SQLite.

    Если статья с такой ссылкой уже существует,
    она не сохраняется повторно.
    """

    link = entry.get("link")

    if not link:
        return False

    existing = conn.execute(
        "SELECT id FROM articles WHERE link = ?",
        (link,)
    ).fetchone()

    if existing:
        return False

    title = (entry.get("title") or "").strip()

    if not title:
        title = "(без заголовка)"

    html_text = extract_html(entry)
    body_text = html_to_text(html_text)

    published = format_entry_time(
        entry.get("published_parsed") or entry.get("updated_parsed")
    )

    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    cursor = conn.execute(
        """
        INSERT INTO articles (
            source,
            title,
            link,
            published,
            body_html,
            body_text,
            fetched_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source_name,
            title,
            link,
            published,
            html_text,
            body_text,
            fetched_at
        )
    )

    article_id = cursor.lastrowid

    images = extract_images(entry, html_text, feed_link)

    if images:
        conn.executemany(
            """
            INSERT OR IGNORE INTO images (
                article_id,
                url
            )
            VALUES (?, ?)
            """,
            [(article_id, url) for url in images]
        )

    return True


def refresh_feeds(feeds: list[dict]) -> dict:
    """
    Загружает RSS-ленты и сохраняет новые статьи.

    Возвращает отчёт по каждому источнику.
    """

    results = []
    total_new = 0

    with database.get_db() as conn:
        for feed in feeds:
            print(f"Обработка источника: {feed['name']}")

            entries, feed_link = fetch_feed(feed["url"])

            # Ограничиваем количество записей,
            # чтобы не загружать слишком много данных за один раз.
            entries = entries[:config.MAX_ENTRIES_PER_FEED]

            saved_count = 0
            error_count = 0

            for entry in entries:
                try:
                    if save_entry(conn, feed["name"], entry, feed_link):
                        saved_count += 1

                except Exception as error:
                    error_count += 1
                    print(f"Ошибка обработки записи: {error}")

            results.append(
                {
                    "name": feed["name"],
                    "url": feed["url"],
                    "entries_received": len(entries),
                    "new_saved": saved_count,
                    "errors": error_count,
                }
            )

            total_new += saved_count

    # Если появились новые статьи, списки статей в кэше нужно считать устаревшими.
    if total_new > 0:
        cache.bump_cache_version()

    return {
        "total_new": total_new,
        "feeds": results,
    }