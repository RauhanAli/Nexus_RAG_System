import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, exists, func, select

from app.api.common import client_ip
from app.core.audit import audit
from app.core.deps import Admin, Member, Viewer, WorkspaceContext
from app.core.errors import APIError, Conflict, NotFound
from app.ingestion.indexes import find_or_create_index
from app.models import (
    Document,
    EvaluationRun,
    IngestionJob,
    KnowledgeIndex,
    PipelineVersion,
    RetrievalPipeline,
    RetrievalRequest,
)
from app.providers.catalog import EMBEDDING_MODELS, GENERATION_MODELS, RERANK_MODELS, is_configured, provider_status
from app.retrieval.config import IndexSpec, PipelineConfig
from app.services.workspaces import create_pipeline
from app.worker import dispatch_ingestion

router = APIRouter(prefix="/api", tags=["pipelines"])


def index_out(i: KnowledgeIndex, docs_total: int | None = None) -> dict:
    return {"id": i.id, "name": i.name, "fingerprint": i.fingerprint, "chunking_strategy": i.chunking_strategy,
            "chunk_size": i.chunk_size, "chunk_overlap": i.chunk_overlap, "embedding_provider": i.embedding_provider,
            "embedding_model": i.embedding_model, "embedding_dim": i.embedding_dim, "status": i.status, "is_default": i.is_default,
            "chunk_count": i.chunk_count, "avg_chunk_terms": round(i.avg_chunk_terms, 1), "error": i.error,
            "created_at": i.created_at, "built_at": i.built_at, "documents_total": docs_total}


def pipeline_out(ctx: WorkspaceContext, p: RetrievalPipeline, with_versions: bool = False) -> dict:
    v = ctx.db.execute(select(PipelineVersion).where(PipelineVersion.pipeline_id == p.id, PipelineVersion.version == p.current_version)).scalar_one()
    cfg = PipelineConfig(**v.config)
    warnings = []
    for prov, label in ((cfg.generation_provider, "Generation"), (cfg.rerank_provider, "Reranking")):
        if prov not in ("none", "extractive", "local") and not is_configured(prov):
            warnings.append(f"{label} provider '{prov}' is not configured (missing API key)")
    if p.index.status != "ready":
        warnings.append(f"Index is {p.index.status}; build it before use")
    out = {"id": p.id, "name": p.name, "description": p.description, "is_default": p.is_default, "current_version": p.current_version,
           "config": v.config, "mode": cfg.mode_label, "index": index_out(p.index), "created_at": p.created_at,
           "updated_at": p.updated_at, "warnings": warnings, "usable": p.index.status == "ready" and not any("not configured" in w for w in warnings)}
    if with_versions:
        out["versions"] = [{"version": x.version, "config": x.config, "change_note": x.change_note, "created_at": x.created_at}
                           for x in ctx.db.execute(select(PipelineVersion).where(PipelineVersion.pipeline_id == p.id).order_by(PipelineVersion.version.desc())).scalars()]
    return out


@router.get("/pipelines/catalog")
def catalog(ctx: WorkspaceContext = Viewer):
    return {"providers": provider_status(), "embedding_models": EMBEDDING_MODELS, "rerank_models": RERANK_MODELS,
            "generation_models": GENERATION_MODELS, "defaults": PipelineConfig().model_dump(), "index_defaults": IndexSpec().model_dump()}


@router.get("/pipelines")
def list_pipelines(ctx: WorkspaceContext = Viewer):
    rows = ctx.db.execute(select(RetrievalPipeline).where(RetrievalPipeline.workspace_id == ctx.workspace_id, RetrievalPipeline.archived.is_(False))
                          .order_by(RetrievalPipeline.is_default.desc(), RetrievalPipeline.created_at)).scalars()
    return {"data": [pipeline_out(ctx, p) for p in rows]}


def _get(ctx: WorkspaceContext, pid: uuid.UUID) -> RetrievalPipeline:
    p = ctx.db.get(RetrievalPipeline, pid)
    if not p or p.workspace_id != ctx.workspace_id or p.archived:
        raise NotFound("Pipeline not found")
    return p


@router.get("/pipelines/{pid}")
def get_pipeline(pid: uuid.UUID, ctx: WorkspaceContext = Viewer):
    return pipeline_out(ctx, _get(ctx, pid), with_versions=True)


class PipelineIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    index: IndexSpec
    config: PipelineConfig
    change_note: str = ""


def _validate_providers(cfg: PipelineConfig, spec: IndexSpec) -> None:
    missing = [p for p in {cfg.generation_provider, cfg.rerank_provider, spec.embedding_provider} if not is_configured(p)]
    if missing:
        raise APIError(f"Provider(s) not configured: {', '.join(missing)}. Add the API key(s) to the server environment.",
                       code="provider_not_configured", status_code=422, details={"providers": missing})


def _impact(ctx: WorkspaceContext, spec: IndexSpec, current: KnowledgeIndex | None) -> dict:
    from app.ingestion.indexes import fingerprint

    fp = fingerprint("structure_recursive", spec.chunk_size, spec.chunk_overlap, spec.embedding_provider, spec.embedding_model)
    existing = ctx.db.execute(select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == ctx.workspace_id, KnowledgeIndex.fingerprint == fp)).scalar_one_or_none()
    docs = ctx.db.execute(select(func.count(), func.coalesce(func.sum(Document.char_count), 0)).where(
        Document.workspace_id == ctx.workspace_id, Document.status == "indexed")).one()
    est_chunks = int(docs[1] / 4 / max(1, spec.chunk_size - spec.chunk_overlap)) + docs[0]
    changes = []
    if current:
        for field, label in (("chunk_size", "Chunk size"), ("chunk_overlap", "Chunk overlap"), ("embedding_provider", "Embedding provider"), ("embedding_model", "Embedding model")):
            if getattr(current, field) != getattr(spec, field):
                changes.append({"field": label, "from": getattr(current, field), "to": getattr(spec, field)})
    return {
        "requires_reindex": existing is None or existing.status != "ready",
        "index_exists": existing is not None, "index": index_out(existing) if existing else None,
        "index_changes": changes, "documents_affected": docs[0], "estimated_chunks": est_chunks,
        "estimated_embedding_tokens": int(docs[1] / 4),
        "note": None if existing and existing.status == "ready" else
        "These settings need a new index. Existing documents will be re-chunked and re-embedded only when you explicitly build it; "
        "the pipeline cannot be used for search until then.",
    }


class ImpactIn(BaseModel):
    index: IndexSpec
    pipeline_id: uuid.UUID | None = None


@router.post("/pipelines/impact")
def impact(body: ImpactIn, ctx: WorkspaceContext = Viewer):
    current = _get(ctx, body.pipeline_id).index if body.pipeline_id else None
    return _impact(ctx, body.index, current)


@router.post("/pipelines", status_code=201)
def create(body: PipelineIn, request: Request, ctx: WorkspaceContext = Member):
    _validate_providers(body.config, body.index)
    if ctx.db.execute(select(RetrievalPipeline).where(RetrievalPipeline.workspace_id == ctx.workspace_id, RetrievalPipeline.name == body.name,
                                                      RetrievalPipeline.archived.is_(False))).scalar_one_or_none():
        raise Conflict("A pipeline with this name already exists")
    imp = _impact(ctx, body.index, None)
    index, _ = find_or_create_index(ctx.db, ctx.workspace_id, created_by=ctx.user.id, **body.index.model_dump())
    p = create_pipeline(ctx.db, ctx.workspace_id, body.name, index.id, body.config, description=body.description, user_id=ctx.user.id)
    audit(ctx.db, "pipeline.created", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="pipeline", target_id=p.id, ip=client_ip(request))
    ctx.db.commit()
    return pipeline_out(ctx, p) | {"impact": imp}


@router.put("/pipelines/{pid}")
def update(pid: uuid.UUID, body: PipelineIn, request: Request, ctx: WorkspaceContext = Member):
    p = _get(ctx, pid)
    _validate_providers(body.config, body.index)
    imp = _impact(ctx, body.index, p.index)
    index, _ = find_or_create_index(ctx.db, ctx.workspace_id, created_by=ctx.user.id, **body.index.model_dump())
    p.name, p.description, p.index_id = body.name, body.description, index.id
    p.current_version += 1
    p.updated_at = datetime.now(UTC)
    ctx.db.add(PipelineVersion(pipeline_id=p.id, version=p.current_version, config=body.config.model_dump(),
                               change_note=body.change_note or "Updated configuration", created_by=ctx.user.id))
    audit(ctx.db, "pipeline.updated", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="pipeline", target_id=p.id,
          details={"version": p.current_version, "index_changes": imp["index_changes"]}, ip=client_ip(request))
    ctx.db.commit()
    ctx.db.refresh(p)
    return pipeline_out(ctx, p, with_versions=True) | {"impact": imp}


@router.post("/pipelines/{pid}/default")
def make_default(pid: uuid.UUID, ctx: WorkspaceContext = Admin):
    p = _get(ctx, pid)
    for other in ctx.db.execute(select(RetrievalPipeline).where(RetrievalPipeline.workspace_id == ctx.workspace_id)).scalars():
        other.is_default = other.id == p.id
    ctx.db.commit()
    return {"id": p.id, "is_default": True}


@router.delete("/pipelines/{pid}", status_code=204)
def archive(pid: uuid.UUID, ctx: WorkspaceContext = Admin):
    p = _get(ctx, pid)
    if p.is_default:
        raise APIError("Cannot archive the default pipeline", code="is_default", status_code=409)
    db = ctx.db
    used = db.execute(select(exists().where(RetrievalRequest.pipeline_id == p.id))).scalar() or db.execute(
        select(exists().where(EvaluationRun.pipeline_id == p.id))).scalar()
    if used:
        # Keep history intact: runs and requests still point at this pipeline.
        p.archived = True
        db.commit()
        return
    # Never used: remove it, and the index it created if that index was never built and is now orphaned.
    index_id = p.index_id
    db.execute(delete(PipelineVersion).where(PipelineVersion.pipeline_id == p.id))
    db.delete(p)
    db.flush()
    idx = db.get(KnowledgeIndex, index_id)
    if idx and idx.status == "pending" and idx.chunk_count == 0 and not idx.is_default:
        still_used = db.execute(select(exists().where(RetrievalPipeline.index_id == idx.id))).scalar() or db.execute(
            select(exists().where(IngestionJob.index_id == idx.id))).scalar()
        if not still_used:
            db.delete(idx)
    db.commit()


@router.get("/indexes")
def list_indexes(ctx: WorkspaceContext = Viewer):
    docs = ctx.db.execute(select(func.count()).where(Document.workspace_id == ctx.workspace_id, Document.status == "indexed")).scalar_one()
    rows = ctx.db.execute(select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == ctx.workspace_id).order_by(KnowledgeIndex.created_at)).scalars()
    return {"data": [index_out(i, docs) for i in rows]}


@router.post("/indexes/{index_id}/build")
def build_index(index_id: uuid.UUID, request: Request, ctx: WorkspaceContext = Admin):
    i = ctx.db.get(KnowledgeIndex, index_id)
    if not i or i.workspace_id != ctx.workspace_id:
        raise NotFound("Index not found")
    running = ctx.db.execute(select(IngestionJob).where(IngestionJob.index_id == i.id, IngestionJob.kind == "build_index",
                                                        IngestionJob.status.in_(["queued", "running"]))).scalars().first()
    if running:
        raise Conflict("This index is already being built", code="job_in_progress")
    job = IngestionJob(workspace_id=ctx.workspace_id, index_id=i.id, kind="build_index", stage="index", created_by=ctx.user.id)
    i.status = "building"
    ctx.db.add(job)
    audit(ctx.db, "index.build_started", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="index", target_id=i.id, ip=client_ip(request))
    ctx.db.commit()
    dispatch_ingestion(job.id)
    return {"job_id": job.id, "index": index_out(i)}
