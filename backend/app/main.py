import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import (
    auth,
    documents,
    evaluations,
    experiments,
    jobs,
    observability,
    overview,
    pipelines,
    search,
    settings,
    sources,
    workspaces,
)
from app.config import get_settings
from app.core.errors import APIError, api_error_handler, validation_error_handler
from app.db import SessionLocal
from app.observability.logging import configure_logging, get_logger
from app.observability.tracing import configure_tracing

log = get_logger("nexus.api")


def _warm_models() -> None:
    """Load local ONNX models in the background so the first search isn't slow."""
    try:
        from app.providers.embeddings import _fastembed_model
        from app.providers.rerankers import _cross_encoder

        _fastembed_model("BAAI/bge-small-en-v1.5")
        _cross_encoder("Xenova/ms-marco-MiniLM-L-6-v2")
        log.info("models.warm")
    except Exception as e:  # noqa: BLE001
        log.warning("models.warm_failed", error=str(e))


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    configure_tracing()
    if get_settings().environment != "test":
        threading.Thread(target=_warm_models, daemon=True).start()
    yield


app = FastAPI(title="NEXUS API", version="1.0.0", lifespan=lifespan,
              description="Enterprise knowledge intelligence: ingestion, hybrid retrieval, grounded generation, evaluation.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(APIError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
for r in (auth, workspaces, overview, sources, documents, jobs, search, pipelines, evaluations, experiments, observability, settings):
    app.include_router(r.router)


@app.get("/api/health", tags=["health"])
def health():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        ok = True
    except Exception:  # noqa: BLE001
        ok = False
    finally:
        db.close()
    return {"status": "ok" if ok else "degraded", "database": ok}
