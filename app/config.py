import os
from pathlib import Path

from dotenv import load_dotenv

# Загружаем переменные окружения из файла .env, если он существует.
load_dotenv()

# Базовая директория проекта.
# Файл config.py находится в папке app, поэтому поднимаемся на один уровень вверх.
BASE_DIR = Path(__file__).resolve().parent.parent

# Папка для данных. Здесь будет находиться файл SQLite.
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def resolve_path(path_value: str) -> Path:
    """
    Преобразует строковый путь в объект Path.

    Если путь относительный, он считается относительно корня проекта.
    Это важно для одинаковой работы под Windows и Linux.
    """
    path = Path(path_value)

    if not path.is_absolute():
        path = BASE_DIR / path

    return path


# Путь к базе данных SQLite.
DATABASE_FILE = resolve_path(os.getenv("DATABASE_FILE", str(DATA_DIR / "rss.db")))

# Гарантируем, что папка для базы данных существует.
DATABASE_FILE.parent.mkdir(parents=True, exist_ok=True)

# Адрес Redis.
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Если USE_FAKE_REDIS=true, приложение сразу использует фейковый Redis.
# Это удобно для запуска без реального сервера, но не подходит
# для демонстрации реальной скорости работы Redis.
USE_FAKE_REDIS = os.getenv("USE_FAKE_REDIS", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

# Если реальный Redis недоступен и этот параметр разрешён,
# приложение автоматически переключится на фейковый Redis.
REDIS_FALLBACK_TO_FAKE = os.getenv("REDIS_FALLBACK_TO_FAKE", "true").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

# Время жизни кэша в секундах.
CACHE_TTL = int(os.getenv("CACHE_TTL", "600"))

# Таймаут для HTTP-запросов к RSS-лентам.
HTTP_TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "20"))

# Сколько записей обрабатывать из одной ленты за одно обновление.
MAX_ENTRIES_PER_FEED = int(os.getenv("MAX_ENTRIES_PER_FEED", "50"))

# User-Agent для HTTP-запросов.
# Некоторые сайты блокируют запросы без пользовательского агента.
USER_AGENT = os.getenv(
    "USER_AGENT",
    "FastAPI RSS Redis SQLite educational example"
)

# Список RSS-лент по умолчанию.
# При необходимости можно заменить на любые другие открытые источники.
FEEDS = [
    {
        "name": "Habr News",
        "url": "https://habr.com/ru/rss/news/?fl=ru",
    },
    {
        "name": "BBC News",
        "url": "https://feeds.bbci.co.uk/news/rss.xml",
    },
    {
        "name": "Ars Technica",
        "url": "https://feeds.arstechnica.com/arstechnica/index",
    },
]