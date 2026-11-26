import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingestion.indexes import default_index_spec, find_or_create_index
from app.models import KnowledgeSource, PipelineVersion, RetrievalPipeline, Workspace, WorkspaceMembership
from app.retrieval.config import PipelineConfig

CONNECTORS = ["google_drive", "notion", "slack", "confluence"]


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "workspace"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def create_pipeline(db: Session, workspace_id: uuid.UUID, name: str, index_id: uuid.UUID, cfg: PipelineConfig, *,
                    description: str = "", is_default: bool = False, user_id: uuid.UUID | None = None) -> RetrievalPipeline:
    p = RetrievalPipeline(workspace_id=workspace_id, name=name, description=description, index_id=index_id,
                          current_version=1, is_default=is_default, created_by=user_id)
    db.add(p)
    db.flush()
    db.add(PipelineVersion(pipeline_id=p.id, version=1, config=cfg.model_dump(), change_note="Initial version", created_by=user_id))
    return p


def create_workspace(db: Session, name: str, owner_id: uuid.UUID, *, is_demo: bool = False) -> Workspace:
    ws = Workspace(name=name, slug=slugify(name), is_demo=is_demo, settings={})
    db.add(ws)
    db.flush()
    db.add(WorkspaceMembership(workspace_id=ws.id, user_id=owner_id, role="owner"))
    db.add(KnowledgeSource(workspace_id=ws.id, name="Direct uploads", source_type="upload", status="active", created_by=owner_id))
    index, _ = find_or_create_index(db, ws.id, is_default=True, created_by=owner_id, **default_index_spec())
    index.status = "ready"  # empty index is trivially "built"; new documents are indexed into it on ingest
    create_pipeline(db, ws.id, "Hybrid + Rerank (default)", index.id,
                    PipelineConfig(rerank_provider=get_settings().default_rerank_provider,
                                   rerank_model="Xenova/ms-marco-MiniLM-L-6-v2" if get_settings().default_rerank_provider == "local" else None),
                    description="BM25 + dense retrieval fused with RRF, reranked by a local cross-encoder.",
                    is_default=True, user_id=owner_id)
    db.flush()
    return ws


def upload_source(db: Session, workspace_id: uuid.UUID) -> KnowledgeSource:
    src = db.execute(
        select(KnowledgeSource).where(KnowledgeSource.workspace_id == workspace_id, KnowledgeSource.source_type == "upload")
        .order_by(KnowledgeSource.created_at)
    ).scalars().first()
    if not src:
        src = KnowledgeSource(workspace_id=workspace_id, name="Direct uploads", source_type="upload")
        db.add(src)
        db.flush()
    return src
