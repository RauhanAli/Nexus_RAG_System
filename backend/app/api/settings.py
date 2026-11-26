from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from app.config import get_settings
from app.core.deps import Viewer, WorkspaceContext
from app.models import EvaluationRun, IngestionJob, KnowledgeIndex
from app.providers.catalog import provider_status

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
def settings(ctx: WorkspaceContext = Viewer):
    s = get_settings()
    return {
        "providers": provider_status(),
        "environment": s.environment, "demo_mode": s.demo_mode, "task_mode": s.task_mode, "max_upload_mb": s.max_upload_mb,
        "otlp_export": bool(s.otel_exporter_otlp_endpoint),
        "workspace": {"id": ctx.workspace.id, "name": ctx.workspace.name, "slug": ctx.workspace.slug, "is_demo": ctx.workspace.is_demo, "role": ctx.role},
    }


@router.get("/notifications")
def notifications(ctx: WorkspaceContext = Viewer):
    """Derived from real events in the last 7 days — no notification table to drift out of sync."""
    since = datetime.now(UTC) - timedelta(days=7)
    out = []
    for j in ctx.db.execute(select(IngestionJob).where(IngestionJob.workspace_id == ctx.workspace_id, IngestionJob.status == "failed",
                                                       IngestionJob.created_at >= since).order_by(IngestionJob.created_at.desc()).limit(10)).scalars():
        out.append({"id": f"job-{j.id}", "level": "warning", "title": "Ingestion failed", "body": (j.error or "")[:160],
                    "href": f"/documents/{j.document_id}" if j.document_id else "/sources", "at": j.created_at})
    for r in ctx.db.execute(select(EvaluationRun).where(EvaluationRun.workspace_id == ctx.workspace_id, EvaluationRun.status.in_(["completed", "failed"]),
                                                        EvaluationRun.finished_at >= since).order_by(EvaluationRun.finished_at.desc()).limit(5)).scalars():
        out.append({"id": f"run-{r.id}", "level": "info" if r.status == "completed" else "warning",
                    "title": f"Evaluation {r.status}", "body": r.arm_label and f"Experiment arm {r.arm_label}" or "", "href": f"/evaluation/runs/{r.id}", "at": r.finished_at})
    for i in ctx.db.execute(select(KnowledgeIndex).where(KnowledgeIndex.workspace_id == ctx.workspace_id, KnowledgeIndex.built_at >= since)).scalars():
        out.append({"id": f"idx-{i.id}", "level": "info", "title": f"Index {i.status}", "body": i.name, "href": "/pipelines", "at": i.built_at})
    out.sort(key=lambda x: x["at"] or since, reverse=True)
    return out[:15]
