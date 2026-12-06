from celery import Celery
import redis

from voiceguard.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "voiceguard",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["voiceguard.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=4,
    task_time_limit=60,
    task_soft_time_limit=45,
    broker_connection_retry_on_startup=True,
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    task_eager_propagates=True,
)


def get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=1.5)


def get_queue_depth() -> tuple[bool, int]:
    """Return (redis_connected, queue_depth) safely."""
    try:
        client = get_redis_client()
        client.ping()
        depth = int(client.llen("celery"))
        return True, depth
    except Exception:
        return False, 0
