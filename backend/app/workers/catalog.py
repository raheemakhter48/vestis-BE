"""Celery beat polls the durable installation queue. Credentials never enter task payloads."""

from celery import Celery
from backend.app.core.config import options
from backend.app.core.database import connect
from backend.app.integrations.shopify.install import process
from backend.app.services.sync import sync

celery = Celery("vestis", broker=options.redis_url)
celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "catalog-poll": {
            "task": "vestis.catalog",
            "schedule": 3.0,
            "options": {"expires": 10},
        }
    },
)


@celery.task(name="vestis.catalog", acks_late=True, reject_on_worker_lost=True)
def poll():
    process(connect, sync)


@celery.task(name="vestis.expire", ignore_result=True)
def expire_previews():
    from backend.app.services.storage import expire
    from contextlib import closing
    import time

    with closing(connect()) as c, c:
        return expire(c, time.time())


celery.conf.beat_schedule["private-expiration"] = {
    "task": "vestis.expire",
    "schedule": 60.0,
}
