import fakeredis
import redis

from . import config


def create_redis_client():
    """
    Создаёт клиент Redis.

    Возможны три варианта:

    1. Используется настоящий Redis.
    2. Используется фейковый Redis, потому что задан USE_FAKE_REDIS=true.
    3. Настоящий Redis недоступен, но разрешён автоматический переход
       на фейковый Redis.
    """

    if config.USE_FAKE_REDIS:
        print("USE_FAKE_REDIS=true. Используется фейковый Redis.")
        return fakeredis.FakeRedis(decode_responses=True), True

    try:
        client = redis.Redis.from_url(
            config.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )

        # Проверяем, что сервер отвечает.
        client.ping()

        print(f"Подключено к Redis: {config.REDIS_URL}")

        return client, False

    except Exception as error:
        if config.REDIS_FALLBACK_TO_FAKE:
            print(f"Redis недоступен: {error}")
            print("Выполняется переход на фейковый Redis.")
            print("Для реального теста скорости запустите настоящий Redis.")
            return fakeredis.FakeRedis(decode_responses=True), True

        raise


# Глобальный клиент Redis.
# redis_is_fake показывает, используется ли фейковый Redis.
redis_client, redis_is_fake = create_redis_client()