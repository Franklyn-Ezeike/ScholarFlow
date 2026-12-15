"""Task dispatch: Celery when TASK_MODE=celery, otherwise a background thread (or synchronous in tests)."""
from __future__ import annotations

import threading
from collections.abc import Callable

from ..core.config import get_settings


def dispatch(task_name: str, fn: Callable[..., None], *args: str) -> None:
    s = get_settings()
    if s.task_mode == "celery":
        from ..workers.celery_app import celery_app

        celery_app.send_task(task_name, args=list(args))
    elif s.env == "test":
        fn(*args)
    else:
        threading.Thread(target=fn, args=args, daemon=True).start()


def enqueue_process_document(document_id: str) -> None:
    from .ingestion import process_document

    dispatch("scholarflow.process_document", process_document, document_id)
