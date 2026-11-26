import uuid

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.common import client_ip
from app.api.evaluations import RunIn, _dataset, _runs_query, create_run, run_out
from app.core.audit import audit
from app.core.deps import Member, Viewer, WorkspaceContext
from app.core.errors import APIError, NotFound
from app.models import EvaluationDataset, EvaluationRun, Experiment
from app.worker import dispatch_experiment

router = APIRouter(prefix="/api/experiments", tags=["experiments"])


class ArmIn(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    pipeline_id: uuid.UUID
    version: int | None = None


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    hypothesis: str = ""
    dataset_id: uuid.UUID
    arms: list[ArmIn] = Field(min_length=2, max_length=6)
    run_as_role: str | None = Field(None, pattern="^(owner|admin|member|viewer)$")
    generate_answers: bool = True
    run_now: bool = True


def exp_out(ctx: WorkspaceContext, e: Experiment, detail: bool = False) -> dict:
    ds = ctx.db.get(EvaluationDataset, e.dataset_id)
    rows = ctx.db.execute(_runs_query(ctx).where(EvaluationRun.experiment_id == e.id).order_by(EvaluationRun.arm_label)).all()
    runs = [run_out(*r) for r in rows]
    status = e.status
    if status == "running" and runs and all(r["status"] in ("completed", "failed") for r in runs):
        status = "completed" if all(r["status"] == "completed" for r in runs) else "failed"
    out = {"id": e.id, "name": e.name, "hypothesis": e.hypothesis, "dataset_id": e.dataset_id, "dataset_name": ds.name if ds else None,
           "arms": e.arms, "status": status, "conclusion": e.conclusion, "created_at": e.created_at, "completed_at": e.completed_at,
           "progress": {"completed": sum(r["completed_cases"] for r in runs), "total": sum(r["case_count"] for r in runs)}}
    out["runs"] = runs if detail else [{"id": r["id"], "arm_label": r["arm_label"], "pipeline_name": r["pipeline_name"], "status": r["status"],
                                         "metrics": {"retrieval": (r["metrics"] or {}).get("retrieval"), "operational": (r["metrics"] or {}).get("operational")}} for r in runs]
    return out


@router.get("")
def list_experiments(ctx: WorkspaceContext = Viewer):
    rows = ctx.db.execute(select(Experiment).where(Experiment.workspace_id == ctx.workspace_id).order_by(Experiment.created_at.desc())).scalars()
    return {"data": [exp_out(ctx, e) for e in rows]}


@router.post("", status_code=201)
def create(body: ExperimentIn, request: Request, ctx: WorkspaceContext = Member):
    _dataset(ctx, body.dataset_id)
    if len({a.label for a in body.arms}) != len(body.arms):
        raise APIError("Arm labels must be unique", code="validation_error", status_code=422)
    e = Experiment(workspace_id=ctx.workspace_id, name=body.name, hypothesis=body.hypothesis, dataset_id=body.dataset_id,
                   arms=[a.model_dump(mode="json") for a in body.arms], status="running" if body.run_now else "draft", created_by=ctx.user.id)
    ctx.db.add(e)
    ctx.db.flush()
    if body.run_now:
        _queue_runs(ctx, e, body.run_as_role, body.generate_answers)
    audit(ctx.db, "experiment.created", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="experiment", target_id=e.id, ip=client_ip(request))
    ctx.db.commit()
    if body.run_now:
        dispatch_experiment(e.id)
    return exp_out(ctx, e)


def _queue_runs(ctx: WorkspaceContext, e: Experiment, role: str | None, generate: bool) -> None:
    for arm in e.arms:
        create_run(ctx, RunIn(dataset_id=e.dataset_id, pipeline_id=uuid.UUID(arm["pipeline_id"]), run_as_role=role, generate_answers=generate),
                   experiment_id=e.id, arm_label=arm["label"], version=arm.get("version"))


def _get(ctx: WorkspaceContext, eid: uuid.UUID) -> Experiment:
    e = ctx.db.get(Experiment, eid)
    if not e or e.workspace_id != ctx.workspace_id:
        raise NotFound("Experiment not found")
    return e


@router.get("/{eid}")
def get_experiment(eid: uuid.UUID, ctx: WorkspaceContext = Viewer):
    return exp_out(ctx, _get(ctx, eid), detail=True)


@router.post("/{eid}/run", status_code=202)
def rerun(eid: uuid.UUID, ctx: WorkspaceContext = Member):
    e = _get(ctx, eid)
    if e.status == "running":
        raise APIError("Experiment is already running", code="job_in_progress", status_code=409)
    e.status = "running"
    _queue_runs(ctx, e, None, True)
    ctx.db.commit()
    dispatch_experiment(e.id)
    return {"id": e.id, "status": e.status}


class ConclusionIn(BaseModel):
    conclusion: str = Field(max_length=5000)


@router.patch("/{eid}")
def conclude(eid: uuid.UUID, body: ConclusionIn, ctx: WorkspaceContext = Member):
    e = _get(ctx, eid)
    e.conclusion = body.conclusion
    ctx.db.commit()
    return {"id": e.id, "conclusion": e.conclusion}
