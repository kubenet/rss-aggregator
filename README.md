# RSS Aggregator с FastAPI, Redis и SQLite

Учебный микросервис для агрегации RSS-лент с кэшированием и демонстрацией разницы в скорости доступа к данным из Redis и SQLite.

## Описание

Проект выполняет следующие задачи:

- Загружает статьи из списка RSS-лент по HTTP.
- Парсит заголовки, ссылки, дату публикации, HTML-тело и извлекает изображения.
- Сохраняет уникальные статьи в SQLite (поле `link` имеет ограничение `UNIQUE`).
- Кэширует статьи и пагинированные списки в Redis с настраиваемым TTL.
- При повторных запросах возвращает данные из Redis без обращения к БД.
- Автоматически инвалидирует кэш списков при появлении новых статей.
- Содержит бенчмарк, сравнивающий скорость чтения из SQLite и Redis.

## Стек разработк

- Python 3.11
- FastAPI — веб-фреймворк.
- Uvicorn — ASGI-сервер.
- SQLite — долговременное хранение статей.
- Redis — кэш, счётчики, инвалидация по версии.
- feedparser, BeautifulSoup4, requests — парсинг RSS и HTML.
- Docker и Docker Compose — унифицированный запуск на Windows и Linux.

## Возможности

- `POST /feeds/refresh` — загрузка и сохранение новых статей.
- `GET /articles` — список статей с пагинацией и фильтром по источнику.
- `GET /articles/{id}` — одна статья целиком.
- `GET /health` — проверка статуса БД и Redis.
- Заголовок ответа `X-Cache` показывает, откуда взяты данные: `HIT` (Redis) или `MISS` (SQLite).

## Структура проекта

```
rss_fastapi_redis_sqlite/
├── app/
│   ├── config.py          # настройки и список лент
│   ├── database.py        # работа с SQLite
│   ├── redis_client.py    # клиент Redis с fallback на fakeredis
│   ├── cache.py           # логика кэша
│   ├── rss_service.py     # загрузка и парсинг RSS
│   └── main.py            # FastAPI-приложение
├── scripts/
│   └── benchmark.py       # тест скорости
├── data/                  # папка с файлом SQLite (создаётся автоматически)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

## Предварительные требования

- Docker Desktop для Windows или Docker Engine + Docker Compose для Linux.
- Git для клонирования проекта.

Запуск через Docker — рекомендуемый способ, так как он одинаково работает на Windows и Linux и не требует установки Redis и Python вручную.

## Установка и запуск

### 1. Клонирование или распаковка проекта

```bash
git clone <адрес-репозитория>
cd rss_fastapi_redis_sqlite
```

### 2. Создание файла настроек

Linux:

```bash
cp .env.example .env
```

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
```

### 3. Запуск проекта

```bash
docker compose up --build
```

После успешного запуска:

- API доступен по адресу `http://127.0.0.1:8000`.
- Swagger UI: `http://127.0.0.1:8000/docs`.
- ReDoc: `http://127.0.0.1:8000/redoc`.
- Redis слушает порт `6379`.

### 4. Первичная загрузка статей

Linux:

```bash
curl -X POST http://127.0.0.1:8000/feeds/refresh
```

Windows (PowerShell):

```powershell
curl.exe -X POST http://127.0.0.1:8000/feeds/refresh
```

Важно: в Windows команда `curl` по умолчанию является алиасом на `Invoke-WebRequest`, у которого другой синтаксис параметров. Используйте именно `curl.exe` или `Invoke-RestMethod`.

### 5. Проверка кэширования

Получите статью по ID дважды:

```bash
curl.exe -i http://127.0.0.1:8000/articles/1
curl.exe -i http://127.0.0.1:8000/articles/1
```

Первый запрос вернёт заголовок `x-cache: MISS`, второй — `x-cache: HIT`.

## Запуск теста скорости (бенчмарка)

Бенчмарк сравнивает время чтения одной статьи по ID из SQLite и из Redis. Для получения репрезентативных результатов используется настоящий Redis, а не `fakeredis`.

### Вариант 1. Запуск внутри контейнера

```bash
docker compose exec api python -m scripts.benchmark
```

### Вариант 2. Переопределение параметров через переменные окружения

```bash
docker compose exec -e BENCH_OPS=500 -e BENCH_MIN_ARTICLES=300 api python -m scripts.benchmark
```

### Ожидаемый вывод

```
Бенчмарк чтения статей
----------------------
Статей в базе: 200
Операций: 300
Redis fake: False

Хранилище  | Среднее, мс | Медиана, мс | P95, мс
-----------+-------------+---------------+-----------
SQLite     |       2.1345|        1.9823 |     3.1045
Redis      |       0.1832|        0.1601 |     0.2765

Отношение скорости медианы SQLite/Redis: 12.38x
```

Числа зависят от нагрузки, размера статей и характеристик компьютера.

### Локальный запуск бенчмарка без Docker

Если проект запущен локально через `uvicorn`, бенчмарк можно выполнить так:

```bash
python -m scripts.benchmark
```

При этом должен быть запущен настоящий Redis (например, командой `docker run -d -p 6379:6379 redis:7-alpine`).

## Как добавить новые RSS-ленты

Список лент находится в файле `app/config.py` в переменной `FEEDS`:

```python
FEEDS = [
    {
        "name": "Habr News",
        "url": "https://habr.com/ru/rss/news/?fl=ru",
    },
    # ...
]
```

Чтобы добавить новую ленту:

1. Откройте файл `app/config.py`.
2. Добавьте новый словарь в список `FEEDS`:

```python
{
    "name": "Имя источника",
    "url": "https://example.com/rss",
}
```

3. Сохраните файл.
4. Перезапустите контейнер:

```bash
docker compose restart api
```

Или, если вы работаете без Docker, перезапустите `uvicorn`.

5. Вызовите эндпоинт обновления лент:

```bash
curl.exe -X POST http://127.0.0.1:8000/feeds/refresh
```

Новые статьи будут добавлены в SQLite, а существующие не дублируются благодаря ограничению `UNIQUE` на поле `link`.

### Рекомендации при добавлении лент

- Используйте публичные RSS/Atom-адреса, которые отдают корректный XML.
- Если лента имеет нестандартную структуру (например, текст статьи только в `description`), парсер в `app/rss_service.py` уже умеет это обрабатывать, проверяя поля `content`, `summary` и `description`.
- Изображения извлекаются из тегов `media:content`, `media:thumbnail`, `enclosures` и из `<img>` внутри HTML-тела.
- Для больших лент уменьшите `MAX_ENTRIES_PER_FEED` в `.env`, чтобы не перегружать первичную загрузку.

## Список 20 дополнительных RSS-лент

Ниже приведён подбор источников, которые можно добавить в проект. Разделены по категориям для удобства.

### Международные новости

1. Reuters — Top News
   - Name: `Reuters Top News`
   - URL: `https://www.reutersagency.com/feed/?taxonomy=best-sectors&post_type=best`
2. The Guardian — World
   - Name: `The Guardian World`
   - URL: `https://www.theguardian.com/world/rss`
3. Al Jazeera
   - Name: `Al Jazeera`
   - URL: `https://www.aljazeera.com/xml/rss/all.xml`
4. NPR News
   - Name: `NPR News`
   - URL: `https://feeds.npr.org/1001/rss.xml`
5. Deutsche Welle
   - Name: `DW News`
   - URL: `https://rss.dw.com/rdf/rss-en-all`
6. France 24
   - Name: `France 24`
   - URL: `https://www.france24.com/en/rss`

### Технологии и IT

7. TechCrunch
   - Name: `TechCrunch`
   - URL: `https://techcrunch.com/feed/`
8. The Verge
   - Name: `The Verge`
   - URL: `https://www.theverge.com/rss/index.xml`
9. Wired
   - Name: `Wired`
   - URL: `https://www.wired.com/feed/rss`
10. Ars Technica — Technology
    - Name: `Ars Technica Tech`
    - URL: `https://feeds.arstechnica.com/arstechnica/technology-lab`
11. Hacker News (Front Page)
    - Name: `Hacker News`
    - URL: `https://news.ycombinator.com/rss`
12. GitHub Blog
    - Name: `GitHub Blog`
    - URL: `https://github.blog/feed/`
13. Stack Overflow Blog
    - Name: `Stack Overflow Blog`
    - URL: `https://stackoverflow.blog/feed/`

### Разработка и Data Science

14. Python Insider
    - Name: `Python Insider`
    - URL: `https://blog.python.org/feeds/posts/default?alt=rss`
15. Planet PostgreSQL
    - Name: `Planet PostgreSQL`
    - URL: `https://planet.postgresql.org/rss20.xml`
16. ArXiv cs.CL (NLP)
    - Name: `ArXiv cs.CL`
    - URL: `https://rss.arxiv.org/rss/cs.CL`
17. ArXiv cs.AI
    - Name: `ArXiv cs.AI`
    - URL: `https://rss.arxiv.org/rss/cs.AI`
18. OpenAI Blog
    - Name: `OpenAI Blog`
    - URL: `https://openai.com/blog/rss.xml`

### Наука

19. NASA Breaking News
    - Name: `NASA Breaking News`
    - URL: `https://www.nasa.gov/rss/dyn/breaking_news.rss`
20. Nature — Current Issue
    - Name: `Nature`
    - URL: `https://www.nature.com/nature.rss`

### Пример полного блока `FEEDS` с добавлением всех 20 источников

```python
FEEDS = [
    {"name": "Habr News", "url": "https://habr.com/ru/rss/news/?fl=ru"},
    {"name": "BBC News", "url": "https://feeds.bbci.co.uk/news/rss.xml"},
    {"name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/index"},
    {"name": "Reuters Top News", "url": "https://www.reutersagency.com/feed/?taxonomy=best-sectors&post_type=best"},
    {"name": "The Guardian World", "url": "https://www.theguardian.com/world/rss"},
    {"name": "Al Jazeera", "url": "https://www.aljazeera.com/xml/rss/all.xml"},
    {"name": "NPR News", "url": "https://feeds.npr.org/1001/rss.xml"},
    {"name": "DW News", "url": "https://rss.dw.com/rdf/rss-en-all"},
    {"name": "France 24", "url": "https://www.france24.com/en/rss"},
    {"name": "TechCrunch", "url": "https://techcrunch.com/feed/"},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/index.xml"},
    {"name": "Wired", "url": "https://www.wired.com/feed/rss"},
    {"name": "Ars Technica Tech", "url": "https://feeds.arstechnica.com/arstechnica/technology-lab"},
    {"name": "Hacker News", "url": "https://news.ycombinator.com/rss"},
    {"name": "GitHub Blog", "url": "https://github.blog/feed/"},
    {"name": "Stack Overflow Blog", "url": "https://stackoverflow.blog/feed/"},
    {"name": "Python Insider", "url": "https://blog.python.org/feeds/posts/default?alt=rss"},
    {"name": "Planet PostgreSQL", "url": "https://planet.postgresql.org/rss20.xml"},
    {"name": "ArXiv cs.CL", "url": "https://rss.arxiv.org/rss/cs.CL"},
    {"name": "ArXiv cs.AI", "url": "https://rss.arxiv.org/rss/cs.AI"},
    {"name": "OpenAI Blog", "url": "https://openai.com/blog/rss.xml"},
    {"name": "NASA Breaking News", "url": "https://www.nasa.gov/rss/dyn/breaking_news.rss"},
    {"name": "Nature", "url": "https://www.nature.com/nature.rss"},
]
```

## Известные нюансы работы под Windows

1. **Файл `Dockerfile` должен быть создан без расширения.** Windows часто добавляет `.txt` при создании файла через блокнот. Проверьте в проводнике, что файл называется ровно `Dockerfile`, а не `Dockerfile.txt`.

2. **Команда `curl` в PowerShell — это алиас `Invoke-WebRequest`.** У него другой синтаксис параметров. Используйте `curl.exe` для совместимости с bash-командами или используйте `Invoke-RestMethod`/`Invoke-WebRequest` с параметром `-Method POST`.

3. **Пути в `.env`.** Используйте прямые слэши `/` или двойные обратные `\\` в строках, если указываете локальные пути. Для файла БД лучше оставить относительный путь `data/rss.db`, он работает одинаково на обеих платформах.

4. **Docker Desktop должен быть запущен.** Без него команды `docker compose` выполняться не будут.

## Развитие проекта

Дополнительные направления, которые можно реализовать в рамках учебной работы:

- Вынести список лент в таблицу БД и добавить эндпоинт `POST /feeds` для динамического добавления.
- Реализовать фоновую периодическую загрузку через Celery или APScheduler.
- Добавить полнотекстовый поиск по статьям (SQLite FTS5 или Elasticsearch).
- Подключить Prometheus-метрики для мониторинга времени ответа и hit/miss ratio кэша.
- Добавить авторизацию и административный интерфейс.
- Реализовать выгрузку сохранённых данных в JSON/Parquet для дальнейшего анализа.

