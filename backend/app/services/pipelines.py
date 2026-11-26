import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError, NotFound
from app.models import PipelineVersion, RetrievalPipeline
from app.retrieval.config import PipelineConfig


def get_pipeline(db: Session, workspace_id: uuid.UUID, pipeline_id: uuid.UUID | None) -> RetrievalPipeline:
    q = select(RetrievalPipeline).where(RetrievalPipeline.workspace_id == workspace_id, RetrievalPipeline.archived.is_(False))
    q = q.where(RetrievalPipeline.id == pipeline_id) if pipeline_id else q.where(RetrievalPipeline.is_default.is_(True))
    p = db.execute(q).scalars().first()
    if not p:
        raise NotFound("Retrieval pipeline not found" if pipeline_id else "Workspace has no default retrieval pipeline")
    return p


def get_version(db: Session, pipeline: RetrievalPipeline, version: int | None = None) -> PipelineVersion:
    v = db.execute(
        select(PipelineVersion).where(PipelineVersion.pipeline_id == pipeline.id, PipelineVersion.version == (version or pipeline.current_version))
    ).scalar_one_or_none()
    if not v:
        raise NotFound(f"Pipeline version {version} not found")
    return v


def resolve_config(db: Session, pipeline: RetrievalPipeline, version: int | None = None) -> tuple[PipelineConfig, int]:
    v = get_version(db, pipeline, version)
    if pipeline.index.status != "ready":
        raise APIError(
            f"Index '{pipeline.index.name}' is {pipeline.index.status}. Build it before searching with this pipeline.",
            code="index_not_ready", status_code=409, details={"index_id": str(pipeline.index_id)},
        )
    return PipelineConfig(**v.config), v.version
