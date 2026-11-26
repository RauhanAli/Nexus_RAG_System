import csv
import io
import json
import uuid

from fastapi import APIRouter, File, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.common import client_ip
from app.core.audit import audit
from app.core.deps import Member, Viewer, WorkspaceContext
from app.core.errors import APIError, Conflict, NotFound
from app.models import ROLE_RANK, Document, EvaluationCase, EvaluationDataset, EvaluationResult, EvaluationRun, RetrievalPipeline
from app.providers.catalog import is_configured
from app.services.pipelines import get_pipeline, resolve_config
from app.services.visibility import readable_titles
from app.worker import dispatch_evaluation

router = APIRouter(prefix="/api/evaluations", tags=["evaluations"])
CATEGORIES = ["exact", "semantic", "multi_document", "no_evidence", "conflicting", "outdated", "permission", "other"]


class RelevantDoc(BaseModel):
    document_id: uuid.UUID
    grade: int = Field(1, ge=1, le=3)


class CaseIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    reference_answer: str = ""
    relevant_documents: list[RelevantDoc] = []
    evidence: list[str] = []
    category: str = Field("semantic", pattern="^(" + "|".join(CATEGORIES) + ")$")
    expected_behavior: str = Field("answer", pattern="^(answer|abstain)$")
    access_role: str | None = Field(None, pattern="^(owner|admin|member|viewer)$")
    notes: str = ""


class DatasetIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    cases: list[CaseIn] = []


RESTRICTED = "[restricted — requires a higher role]"


def case_out(c: EvaluationCase, titles: dict, rank: int) -> dict:
    """Labels for permission cases can quote restricted documents; hide them from lower roles."""
    hidden = c.access_role is not None and ROLE_RANK[c.access_role] > rank
    return {"id": c.id, "question": c.question, "reference_answer": RESTRICTED if hidden else c.reference_answer, "category": c.category,
            "expected_behavior": c.expected_behavior, "access_role": c.access_role, "notes": c.notes,
            "evidence": [RESTRICTED] * len(c.evidence) if hidden else c.evidence, "redacted": hidden,
            "relevant_documents": [r | {"title": titles.get(r["document_id"]), "restricted": r["document_id"] not in titles} for r in c.relevant_documents]}


def _validate_case(ctx: WorkspaceContext, c: CaseIn) -> None:
    if c.expected_behavior == "answer" and not c.relevant_documents:
        raise APIError(f"Case '{c.question[:60]}' expects an answer but has no relevant documents labelled", code="validation_error", status_code=422)
    if c.expected_behavior == "abstain" and c.relevant_documents and not c.access_role:
        raise APIError(f"Case '{c.question[:60]}' expects abstention but lists relevant documents", code="validation_error", status_code=422)
    ids = [r.document_id for r in c.relevant_documents]
    if ids:
        found = set(ctx.db.execute(select(Document.id).where(Document.id.in_(ids), Document.workspace_id == ctx.workspace_id)).scalars())
        if missing := [str(i) for i in ids if i not in found]:
            raise APIError("Relevant documents must belong to this workspace", code="validation_error", status_code=422, details=missing)


def _add_cases(ctx: WorkspaceContext, ds: EvaluationDataset, cases: list[CaseIn]) -> None:
    for c in cases:
        _validate_case(ctx, c)
        ctx.db.add(EvaluationCase(dataset_id=ds.id, question=c.question, reference_answer=c.reference_answer,
                                  relevant_documents=[{"document_id": str(r.document_id), "grade": r.grade} for r in c.relevant_documents],
                                  evidence=c.evidence, category=c.category, expected_behavior=c.expected_behavior,
                                  access_role=c.access_role, notes=c.notes))


def _dataset(ctx: WorkspaceContext, dsid: uuid.UUID) -> EvaluationDataset:
    ds = ctx.db.get(EvaluationDataset, dsid)
    if not ds or ds.workspace_id != ctx.workspace_id:
        raise NotFound("Dataset not found")
    return ds


@router.get("/datasets")
def list_datasets(ctx: WorkspaceContext = Viewer):
    rows = ctx.db.execute(
        select(EvaluationDataset, func.count(EvaluationCase.id)).outerjoin(EvaluationCase).where(EvaluationDataset.workspace_id == ctx.workspace_id)
        .group_by(EvaluationDataset.id).order_by(EvaluationDataset.created_at.desc())
    ).all()
    out = []
    for ds, n in rows:
        cats = dict(ctx.db.execute(select(EvaluationCase.category, func.count()).where(EvaluationCase.dataset_id == ds.id).group_by(EvaluationCase.category)).all())
        runs = ctx.db.execute(select(func.count()).where(EvaluationRun.dataset_id == ds.id)).scalar_one()
        out.append({"id": ds.id, "name": ds.name, "description": ds.description, "is_demo": ds.is_demo, "case_count": n,
                    "categories": cats, "run_count": runs, "created_at": ds.created_at})
    return {"data": out}


@router.post("/datasets", status_code=201)
def create_dataset(body: DatasetIn, request: Request, ctx: WorkspaceContext = Member):
    if ctx.db.execute(select(EvaluationDataset).where(EvaluationDataset.workspace_id == ctx.workspace_id, EvaluationDataset.name == body.name)).scalar_one_or_none():
        raise Conflict("A dataset with this name already exists")
    ds = EvaluationDataset(workspace_id=ctx.workspace_id, name=body.name, description=body.description, created_by=ctx.user.id)
    ctx.db.add(ds)
    ctx.db.flush()
    _add_cases(ctx, ds, body.cases)
    audit(ctx.db, "dataset.created", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="dataset", target_id=ds.id,
          details={"cases": len(body.cases)}, ip=client_ip(request))
    ctx.db.commit()
    return {"id": ds.id, "name": ds.name, "case_count": len(body.cases)}


@router.post("/datasets/upload", status_code=201)
async def upload_dataset(request: Request, file: UploadFile = File(...), ctx: WorkspaceContext = Member):
    """Upload JSON ({name, description, cases:[...]}) or CSV (question, reference_answer, relevant_document_ids,
    evidence, category, expected_behavior, access_role). Document references may be IDs or exact titles."""
    raw = (await file.read(2_000_001))
    if len(raw) > 2_000_000:
        raise APIError("Dataset file exceeds 2 MB", code="file_too_large", status_code=413)
    name = (file.filename or "dataset").rsplit(".", 1)[0]
    titles = {t.lower(): i for i, t in ctx.db.execute(select(Document.id, Document.title).where(Document.workspace_id == ctx.workspace_id)).all()}

    def ref(v: str) -> str:
        v = v.strip()
        try:
            return str(uuid.UUID(v))
        except ValueError:
            if v.lower() in titles:
                return str(titles[v.lower()])
            raise APIError(f"Unknown document reference '{v}'", code="validation_error", status_code=422) from None

    try:
        if (file.filename or "").endswith(".json"):
            data = json.loads(raw)
            name = data.get("name", name)
            cases = []
            for c in data.get("cases", []):
                c = dict(c)
                c["relevant_documents"] = [{"document_id": ref(r["document_id"] if isinstance(r, dict) else r),
                                            "grade": r.get("grade", 1) if isinstance(r, dict) else 1} for r in c.get("relevant_documents", [])]
                cases.append(CaseIn(**c))
            body = DatasetIn(name=name, description=data.get("description", ""), cases=cases)
        else:
            rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
            body = DatasetIn(name=name, description=f"Uploaded from {file.filename}", cases=[
                CaseIn(question=r["question"], reference_answer=r.get("reference_answer", ""),
                       relevant_documents=[{"document_id": ref(x)} for x in (r.get("relevant_document_ids") or "").split("|") if x.strip()],
                       evidence=[e for e in (r.get("evidence") or "").split("|") if e.strip()], category=r.get("category") or "semantic",
                       expected_behavior=r.get("expected_behavior") or "answer", access_role=r.get("access_role") or None)
                for r in rows])
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError, ValueError) as e:
        if isinstance(e, APIError):
            raise
        raise APIError(f"Could not parse dataset: {e}", code="invalid_dataset", status_code=422) from e
    return create_dataset(body, request, ctx)


@router.get("/datasets/{dsid}")
def get_dataset(dsid: uuid.UUID, ctx: WorkspaceContext = Viewer):
    ds = _dataset(ctx, dsid)
    cases = list(ctx.db.execute(select(EvaluationCase).where(EvaluationCase.dataset_id == ds.id).order_by(EvaluationCase.created_at)).scalars())
    titles = readable_titles(ctx.db, ctx.access)
    return {"id": ds.id, "name": ds.name, "description": ds.description, "is_demo": ds.is_demo, "created_at": ds.created_at,
            "cases": [case_out(c, titles, ctx.access.rank) for c in cases]}


@router.post("/datasets/{dsid}/cases", status_code=201)
def add_case(dsid: uuid.UUID, body: CaseIn, ctx: WorkspaceContext = Member):
    ds = _dataset(ctx, dsid)
    _add_cases(ctx, ds, [body])
    ctx.db.commit()
    return {"ok": True}


@router.delete("/datasets/{dsid}/cases/{case_id}", status_code=204)
def delete_case(dsid: uuid.UUID, case_id: uuid.UUID, ctx: WorkspaceContext = Member):
    ds = _dataset(ctx, dsid)
    c = ctx.db.get(EvaluationCase, case_id)
    if not c or c.dataset_id != ds.id:
        raise NotFound("Case not found")
    ctx.db.delete(c)
    ctx.db.commit()


@router.delete("/datasets/{dsid}", status_code=204)
def delete_dataset(dsid: uuid.UUID, ctx: WorkspaceContext = Member):
    ds = _dataset(ctx, dsid)
    if ds.is_demo:
        raise APIError("The demo dataset cannot be deleted", code="forbidden", status_code=403)
    ctx.db.delete(ds)
    ctx.db.commit()


class RunIn(BaseModel):
    dataset_id: uuid.UUID
    pipeline_id: uuid.UUID
    run_as_role: str | None = Field(None, pattern="^(owner|admin|member|viewer)$")
    generate_answers: bool = True
    judge_model: str | None = Field(None, description="e.g. 'openai:gpt-4.1-mini'")


def create_run(ctx: WorkspaceContext, body: RunIn, experiment_id: uuid.UUID | None = None, arm_label: str | None = None,
               version: int | None = None) -> EvaluationRun:
    ds = _dataset(ctx, body.dataset_id)
    pipeline = get_pipeline(ctx.db, ctx.workspace_id, body.pipeline_id)
    cfg, ver = resolve_config(ctx.db, pipeline, version)
    role = body.run_as_role or ctx.role
    if ROLE_RANK[role] > ROLE_RANK[ctx.role]:
        raise APIError("Evaluations can only run with your role or a lower one", code="forbidden", status_code=403)
    if body.judge_model:
        prov = body.judge_model.split(":", 1)[0]
        if ":" not in body.judge_model or not is_configured(prov):
            raise APIError(f"Judge provider '{prov}' is not configured", code="provider_not_configured", status_code=422)
    if body.generate_answers and cfg.generation_provider not in ("extractive",) and not is_configured(cfg.generation_provider):
        raise APIError(f"Generation provider '{cfg.generation_provider}' is not configured", code="provider_not_configured", status_code=422)
    run = EvaluationRun(workspace_id=ctx.workspace_id, dataset_id=ds.id, pipeline_id=pipeline.id, pipeline_version=ver,
                        config_snapshot=cfg.model_dump() | {"_index": {"id": str(pipeline.index_id), "name": pipeline.index.name,
                                                                       "chunk_size": pipeline.index.chunk_size, "chunk_overlap": pipeline.index.chunk_overlap,
                                                                       "embedding_model": pipeline.index.embedding_model}},
                        experiment_id=experiment_id, arm_label=arm_label, run_as_role=role, generate_answers=body.generate_answers,
                        judge_model=body.judge_model, status="queued", created_by=ctx.user.id)
    ctx.db.add(run)
    ctx.db.flush()
    return run


@router.post("/run", status_code=202)
def run_evaluation(body: RunIn, request: Request, ctx: WorkspaceContext = Member):
    run = create_run(ctx, body)
    audit(ctx.db, "evaluation.started", workspace_id=ctx.workspace_id, user_id=ctx.user.id, target_type="evaluation_run", target_id=run.id, ip=client_ip(request))
    ctx.db.commit()
    dispatch_evaluation(run.id)
    return {"id": run.id, "status": run.status}


def run_out(r: EvaluationRun, pipeline_name: str | None, dataset_name: str | None) -> dict:
    return {"id": r.id, "dataset_id": r.dataset_id, "dataset_name": dataset_name, "pipeline_id": r.pipeline_id, "pipeline_name": pipeline_name,
            "pipeline_version": r.pipeline_version, "config": {k: v for k, v in r.config_snapshot.items() if k != "_index"},
            "index": r.config_snapshot.get("_index"), "experiment_id": r.experiment_id, "arm_label": r.arm_label,
            "run_as_role": r.run_as_role, "generate_answers": r.generate_answers, "judge_model": r.judge_model, "status": r.status,
            "error": r.error, "case_count": r.case_count, "completed_cases": r.completed_cases, "metrics": r.metrics,
            "created_at": r.created_at, "started_at": r.started_at, "finished_at": r.finished_at}


def _runs_query(ctx: WorkspaceContext):
    return select(EvaluationRun, RetrievalPipeline.name, EvaluationDataset.name).join(RetrievalPipeline, RetrievalPipeline.id == EvaluationRun.pipeline_id).join(
        EvaluationDataset, EvaluationDataset.id == EvaluationRun.dataset_id).where(EvaluationRun.workspace_id == ctx.workspace_id)


@router.get("/runs")
def list_runs(dataset_id: uuid.UUID | None = None, limit: int = 100, ctx: WorkspaceContext = Viewer):
    q = _runs_query(ctx)
    if dataset_id:
        q = q.where(EvaluationRun.dataset_id == dataset_id)
    rows = ctx.db.execute(q.order_by(EvaluationRun.created_at.desc()).limit(min(limit, 500))).all()
    return {"data": [run_out(*r) for r in rows]}


@router.get("/runs/{run_id}")
def get_run(run_id: uuid.UUID, ctx: WorkspaceContext = Viewer):
    row = ctx.db.execute(_runs_query(ctx).where(EvaluationRun.id == run_id)).first()
    if not row:
        raise NotFound("Run not found")
    run = row[0]
    results = ctx.db.execute(select(EvaluationResult, EvaluationCase).join(EvaluationCase).where(EvaluationResult.run_id == run.id)
                             .order_by(EvaluationCase.created_at)).all()
    titles = readable_titles(ctx.db, ctx.access)
    # A run executed with a higher role than the viewer's may have answered from documents the viewer
    # cannot read: aggregate metrics stay visible, but per-case text from unreadable documents is hidden.
    elevated = ROLE_RANK[run.run_as_role] > ctx.access.rank

    def result_out(res: EvaluationResult, case: EvaluationCase) -> dict:
        unreadable = any(d not in titles for d in res.ranked_documents[:10])
        hide = elevated and unreadable
        return {"id": res.id, "case": case_out(case, titles, ctx.access.rank), "request_id": None if elevated else res.request_id,
                "metrics": res.metrics, "passed": res.passed, "failure_reason": res.failure_reason,
                "answer": RESTRICTED if hide and res.answer else res.answer, "abstained": res.abstained,
                "judge": None if hide else res.judge, "redacted": hide, "latency_ms": res.latency_ms, "tokens": res.tokens, "cost_usd": res.cost_usd,
                "ranked_documents": [{"document_id": d, "title": titles.get(d), "restricted": d not in titles} for d in res.ranked_documents[:10]],
                "ranked_chunks": [c | {"title": titles.get(c.get("document_id"), RESTRICTED)} for c in res.ranked_chunks]}

    return run_out(*row) | {"results": [result_out(res, case) for res, case in results]}


@router.get("/compare")
def compare(a: uuid.UUID, b: uuid.UUID, ctx: WorkspaceContext = Viewer):
    runs = {}
    for rid in (a, b):
        row = ctx.db.execute(_runs_query(ctx).where(EvaluationRun.id == rid)).first()
        if not row:
            raise NotFound("Run not found")
        runs[rid] = row
    if runs[a][0].dataset_id != runs[b][0].dataset_id:
        raise APIError("Runs must use the same dataset to be compared", code="dataset_mismatch", status_code=422)
    per_case = {}
    for rid, key in ((a, "a"), (b, "b")):
        for res in ctx.db.execute(select(EvaluationResult).where(EvaluationResult.run_id == rid)).scalars():
            per_case.setdefault(str(res.case_id), {})[key] = {"passed": res.passed, "mrr@10": res.metrics.get("mrr@10"),
                                                              "hit@5": res.metrics.get("hit@5"), "first_relevant_rank": res.metrics.get("first_relevant_rank"),
                                                              "latency_ms": res.latency_ms, "failure_reason": res.failure_reason}
    cases = {str(c.id): c for c in ctx.db.execute(select(EvaluationCase).where(EvaluationCase.dataset_id == runs[a][0].dataset_id)).scalars()}
    diffs = []
    for cid, d in per_case.items():
        ra, rb = d.get("a", {}), d.get("b", {})
        status = "same" if ra.get("passed") == rb.get("passed") else ("improved" if rb.get("passed") else "regressed")
        diffs.append({"case_id": cid, "question": cases[cid].question if cid in cases else None, "category": cases[cid].category if cid in cases else None,
                      "a": ra, "b": rb, "change": status})
    order = {"regressed": 0, "improved": 1, "same": 2}
    diffs.sort(key=lambda x: order[x["change"]])
    return {"a": run_out(*runs[a]), "b": run_out(*runs[b]), "cases": diffs,
            "summary": {k: sum(1 for d in diffs if d["change"] == k) for k in order}}
