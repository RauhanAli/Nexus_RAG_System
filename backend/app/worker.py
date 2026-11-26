"""Background task execution.

TASK_MODE=celery  → Celery workers over Redis (docker-compose / production)
TASK_MODE=thread  → in-process thread pool (single-process local dev)
TASK_MODE=sync    → run inline (tests; deterministic)
"""
import uuid
from concurrent.futures import ThreadPoolExecutor

from celery import Celery

from app.config import get_settings

celery_app = Celery("nexus", broker=get_settings().redis_url, backend=get_settings().redis_url)
celery_app.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, task_serializer="json")
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="nexus-task")


@celery_app.task(name="nexus.ingest", autoretry_for=(ConnectionError,), retry_backoff=True, max_retries=3)
def ingest_task(job_id: str) -> None:
    from app.ingestion.pipeline import run_ingestion_job

    run_ingestion_job(uuid.UUID(job_id))


@celery_app.task(name="nexus.evaluate")
def evaluate_task(run_id: str) -> None:
    from app.evaluation.runner import execute_run

    execute_run(uuid.UUID(run_id))


@celery_app.task(name="nexus.experiment")
def experiment_task(experiment_id: str) -> None:
    from app.evaluation.runner import execute_experiment

    execute_experiment(uuid.UUID(experiment_id))


def _dispatch(task, arg: uuid.UUID) -> None:
    mode = get_settings().task_mode
    if mode == "celery":
        task.delay(str(arg))
    elif mode == "thread":
        _pool.submit(task.run, str(arg))
    else:
        task.run(str(arg))


def dispatch_ingestion(job_id: uuid.UUID) -> None:
    _dispatch(ingest_task, job_id)


def dispatch_evaluation(run_id: uuid.UUID) -> None:
    _dispatch(evaluate_task, run_id)


def dispatch_experiment(experiment_id: uuid.UUID) -> None:
    _dispatch(experiment_task, experiment_id)
