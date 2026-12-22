import sqlite3
from contextlib import contextmanager

from .config import DATABASE_FILE

# Схема базы данных.
# Таблица articles хранит статьи.
# Таблица images хранит изображения, связанные со статьями.
SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    link TEXT NOT NULL UNIQUE,
    published TEXT,
    body_html TEXT,
    body_text TEXT,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    FOREIGN KEY (article_id)
        REFERENCES articles(id)
        ON DELETE CASCADE,
    UNIQUE (article_id, url)
);

CREATE INDEX IF NOT EXISTS idx_articles_source
    ON articles(source);

CREATE INDEX IF NOT EXISTS idx_articles_published
    ON articles(published);

CREATE INDEX IF NOT EXISTS idx_images_article
    ON images(article_id);
"""


def get_connection() -> sqlite3.Connection:
    """
    Создаёт новое соединение с SQLite.

    Для учебного проекта соединение создаётся на каждый запрос.
    Это делает код простым и безопасным с точки зрения потоков.
    """
    conn = sqlite3.connect(DATABASE_FILE, timeout=30)

    # sqlite3.Row позволяет обращаться к колонкам и по имени, и по индексу.
    conn.row_factory = sqlite3.Row

    # Включаем поддержку внешних ключей.
    conn.execute("PRAGMA foreign_keys = ON;")

    return conn


@contextmanager
def get_db():
    """
    Контекстный менеджер для работы с базой данных.

    Использование:
        with get_db() as conn:
            conn.execute(...)

    При успешном завершении блока изменения фиксируются.
    При ошибке выполняется откат.
    """
    conn = get_connection()

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """
    Создаёт таблицы, если они ещё не существуют.
    """
    with get_db() as conn:
        conn.executescript(SCHEMA)


def get_article_by_id(conn: sqlite3.Connection, article_id: int) -> dict | None:
    """
    Возвращает одну статью по идентификатору вместе с изображениями.
    """
    row = conn.execute(
        """
        SELECT
            id,
            source,
            title,
            link,
            published,
            body_html,
            body_text,
            fetched_at
        FROM articles
        WHERE id = ?
        """,
        (article_id,)
    ).fetchone()

    if row is None:
        return None

    article = dict(row)

    image_rows = conn.execute(
        """
        SELECT url
        FROM images
        WHERE article_id = ?
        ORDER BY id
        """,
        (article_id,)
    ).fetchall()

    article["images"] = [image_row["url"] for image_row in image_rows]

    return article


def list_articles(
    conn: sqlite3.Connection,
    limit: int = 20,
    offset: int = 0,
    source: str | None = None
) -> list[dict]:
    """
    Возвращает список статей.

    Для списка возвращается не полный текст статьи,
    а только короткий предварительный текст.
    """
    params = []
    where_parts = []

    if source:
        where_parts.append("source = ?")
        params.append(source)

    where_sql = ""

    if where_parts:
        where_sql = " WHERE " + " AND ".join(where_parts)

    query = f"""
        SELECT
            id,
            source,
            title,
            link,
            published,
            substr(COALESCE(body_text, ''), 1, 300) AS body_preview,
            (
                SELECT COUNT(*)
                FROM images
                WHERE images.article_id = articles.id
            ) AS image_count
        FROM articles
        {where_sql}
        ORDER BY COALESCE(published, fetched_at) DESC
        LIMIT ? OFFSET ?
    """

    params.extend([limit, offset])

    rows = conn.execute(query, params).fetchall()

    return [dict(row) for row in rows]