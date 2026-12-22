import json

from . import config, database
from .redis_client import redis_client

# Шаблон ключа для одной статьи.
ARTICLE_KEY_TEMPLATE = "article:{}"

# Ключ, в котором хранится версия кэша списков статей.
CACHE_VERSION_KEY = "cache:version"

# Шаблон ключа для списка статей.
# Версия кэша позволяет инвалидировать старые списки
# после добавления новых статей.
PAGE_KEY_TEMPLATE = (
    "articles:page:"
    "v{version}:"
    "limit:{limit}:"
    "offset:{offset}:"
    "source:{source}"
)


def get_cache_version() -> str:
    """
    Возвращает текущую версию кэша списков.

    Если версии ещё нет, используется версия 0.
    """
    version = redis_client.get(CACHE_VERSION_KEY)

    if version is None:
        return "0"

    return version


def bump_cache_version() -> None:
    """
    Увеличивает версию кэша списков.

    Это означает, что ранее закэшированные списки статей
    считаются устаревшими.
    """
    redis_client.incr(CACHE_VERSION_KEY)


def get_article_cached(article_id: int) -> tuple[dict | None, bool]:
    """
    Возвращает статью по идентификатору.

    Логика:
    1. Сначала ищем статью в Redis.
    2. Если статья найдена, возвращаем её из кэша.
    3. Если статьи в кэше нет, читаем её из SQLite.
    4. Сохраняем статью в Redis.
    5. Возвращаем результат.

    Возвращает кортеж:
        (статья, взято ли из кэша)
    """

    key = ARTICLE_KEY_TEMPLATE.format(article_id)

    # 1. Запрос к Redis.
    raw = redis_client.get(key)

    if raw is not None:
        return json.loads(raw), True

    # 2. Запрос к SQLite.
    with database.get_db() as conn:
        article = database.get_article_by_id(conn, article_id)

    if article is None:
        return None, False

    # 3. Кэшируем результат.
    redis_client.setex(
        key,
        config.CACHE_TTL,
        json.dumps(article, ensure_ascii=False)
    )

    return article, False


def get_articles_cached(
    limit: int,
    offset: int,
    source: str | None
) -> tuple[list[dict], bool]:
    """
    Возвращает список статей с пагинацией.

    Сначала список ищется в Redis.
    Если списка нет, он читается из SQLite и кэшируется.
    """

    version = get_cache_version()

    source_key = source or "all"

    key = PAGE_KEY_TEMPLATE.format(
        version=version,
        limit=limit,
        offset=offset,
        source=source_key
    )

    raw = redis_client.get(key)

    if raw is not None:
        return json.loads(raw), True

    with database.get_db() as conn:
        items = database.list_articles(
            conn,
            limit=limit,
            offset=offset,
            source=source
        )

    redis_client.setex(
        key,
        config.CACHE_TTL,
        json.dumps(items, ensure_ascii=False)
    )

    return items, False