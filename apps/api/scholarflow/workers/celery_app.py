from celery import Celery

from ..core.config import get_settings
from ..core.logging import configure_logging

configure_logging()
_s = get_settings()
celery_app = Celery("scholarflow", broker=_s.redis_url or "memory://", backend=None)
celery_app.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, task_time_limit=900,
                       task_serializer="json", broker_connection_retry_on_startup=True)


@celery_app.task(name="scholarflow.process_document", bind=True, max_retries=2, default_retry_delay=10)
def process_document_task(self, document_id: str) -> None:
    from ..services.ingestion import process_document

    process_document(document_id)
