from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Response

from . import cache, config, database, rss_service
from .redis_client import redis_client, redis_is_fake

app = FastAPI(
    title="RSS + FastAPI + Redis + SQLite",
    description=(
        "Учебный пример: загрузка RSS, хранение в SQLite, "
        "кэширование в Redis и ускоренный повторный доступ."
    ),
    version="1.0.0",
)


@app.on_event("startup")
def startup() -> None:
    """
    Инициализация при запуске приложения.
    """
    database.init_db()


@app.get("/")
def root() -> dict:
    """
    Корневой маршрут со списком основных маршрутов.
    """
    return {
        "message": "RSS + FastAPI + Redis + SQLite",
        "docs": "/docs",
        "health": "/health",
        "refresh_feeds": "POST /feeds/refresh",
        "articles": "GET /articles",
        "article_by_id": "GET /articles/{article_id}",
    }


@app.get("/health")
def health() -> dict:
    """
    Проверка состояния приложения.
    """

    db_ok = True
    redis_ok = True

    try:
        with database.get_db() as conn:
            conn.execute("SELECT 1")
    except Exception:
        db_ok = False

    try:
        redis_client.ping()
    except Exception:
        redis_ok = False

    return {
        "db": db_ok,
        "redis": redis_ok,
        "redis_fake": redis_is_fake,
    }


@app.post("/feeds/refresh")
def refresh_feeds() -> dict:
    """
    Загружает статьи из RSS-лент и сохраняет новые статьи в SQLite.

    Уже сохранённые статьи не дублируются благодаря уникальному полю link.
    """
    return rss_service.refresh_feeds(config.FEEDS)


@app.get("/articles")
def articles(
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    source: Optional[str] = Query(default=None),
) -> dict:
    """
    Возвращает список статей.

    Сначала список ищется в Redis.
    Если его там нет, он читается из SQLite и кэшируется.
    """

    items, from_cache = cache.get_articles_cached(
        limit=limit,
        offset=offset,
        source=source
    )

    # Заголовок X-Cache показывает, откуда взяты данные.
    # HIT - данные взяты из кэша.
    # MISS - данные прочитаны из SQLite и затем закэшированы.
    response.headers["X-Cache"] = "HIT" if from_cache else "MISS"

    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "source": source,
        "items": items,
    }


@app.get("/articles/{article_id}")
def article(response: Response, article_id: int) -> dict:
    """
    Возвращает одну статью по идентификатору.

    Сначала статья ищется в Redis.
    Если её там нет, она читается из SQLite и кэшируется.
    """

    article, from_cache = cache.get_article_cached(article_id)

    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")

    response.headers["X-Cache"] = "HIT" if from_cache else "MISS"

    return article