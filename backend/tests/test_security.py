"""Workspace isolation, RBAC and permission-aware retrieval — enforced on the backend."""
import uuid

from sqlalchemy import select, text

from app.core.access import ACL_SQL, AccessContext, acl_params, can_read_document
from app.db import SessionLocal
from app.models import Document, WorkspaceMembership
from tests.conftest import HANDBOOK_MD, SECRET_MD, upload


def _add_member(owner_client, email, role):
    r = owner_client.post("/api/workspaces/members", json={"email": email, "role": role})
    assert r.status_code == 201, r.text


def _search_chunk_docs(client, query):
    r = client.post("/api/search", json={"query": query})
    assert r.status_code == 200, r.text
    return r.json()


def test_cross_workspace_isolation(make_user):
    alice, _, ws_a = make_user("Alice")
    bob, _, ws_b = make_user("Bob")
    doc = upload(alice, "secret.md", SECRET_MD).json()["data"][0]
    assert alice.get(f"/api/documents/{doc['id']}").json()["status"] == "indexed"

    # Bob cannot read Alice's document, chunks or content — and gets 404 (no existence leak).
    for path in ("", "/chunks", "/content", "/permissions"):
        assert bob.get(f"/api/documents/{doc['id']}{path}").status_code == 404
    assert bob.delete(f"/api/documents/{doc['id']}").status_code in (403, 404)
    # Bob cannot address Alice's workspace even by setting the header.
    bob.headers["X-Workspace-ID"] = ws_a
    assert bob.get("/api/documents").status_code == 404
    assert bob.post("/api/search", json={"query": "CEO base salary"}).status_code == 404
    bob.headers["X-Workspace-ID"] = ws_b
    # Bob's own search never surfaces Alice's chunks.
    upload(bob, "handbook.md", HANDBOOK_MD)
    res = _search_chunk_docs(bob, "CEO base salary bonus board approval")
    assert all(r["document_id"] != doc["id"] for r in res["results"])
    assert "480000" not in str(res)
    # Listing is scoped.
    assert all(d["id"] != doc["id"] for d in bob.get("/api/documents").json()["data"])


def test_restricted_documents_are_filtered_inside_retrieval(make_user):
    owner, _, ws = make_user("Olga Owner")
    member, member_user, _ = make_user("Mike Member")
    viewer, viewer_user, _ = make_user("Vera Viewer")
    _add_member(owner, member_user["email"], "member")
    _add_member(owner, viewer_user["email"], "viewer")
    for c in (member, viewer):
        c.headers["X-Workspace-ID"] = ws
    upload(owner, "handbook.md", HANDBOOK_MD)
    secret = upload(owner, "exec-comp.md", SECRET_MD, visibility="restricted").json()["data"][0]

    q = "CEO base salary target bonus board approval"
    owner_hits = {r["document_id"] for r in _search_chunk_docs(owner, q)["results"]}
    assert secret["id"] in owner_hits  # the uploader was auto-granted and owners see everything
    for c in (member, viewer):
        body = _search_chunk_docs(c, q)
        assert secret["id"] not in {r["document_id"] for r in body["results"]}
        assert "480000" not in str(body)
        assert c.get(f"/api/documents/{secret['id']}").status_code == 404
        assert secret["id"] not in {d["id"] for d in c.get("/api/documents").json()["data"]}

    # Granting by role makes it visible to members but not viewers.
    r = owner.put(f"/api/documents/{secret['id']}/permissions", json={"visibility": "restricted", "grants": [{"min_role": "member"}]})
    assert r.status_code == 200, r.text
    assert secret["id"] in {r["document_id"] for r in _search_chunk_docs(member, q)["results"]}
    assert secret["id"] not in {r["document_id"] for r in _search_chunk_docs(viewer, q)["results"]}

    # A per-user grant works for that user only.
    owner.put(f"/api/documents/{secret['id']}/permissions", json={"visibility": "restricted", "grants": [{"user_id": viewer_user["id"]}]})
    assert secret["id"] in {r["document_id"] for r in _search_chunk_docs(viewer, q)["results"]}
    assert secret["id"] not in {r["document_id"] for r in _search_chunk_docs(member, q)["results"]}


def test_sql_and_python_acl_agree(make_user):
    owner, owner_user, ws = make_user("Agree Owner")
    upload(owner, "a.md", HANDBOOK_MD)
    upload(owner, "b.md", SECRET_MD, visibility="restricted")
    db = SessionLocal()
    try:
        docs = db.execute(select(Document).where(Document.workspace_id == uuid.UUID(ws))).scalars().all()
        for role in ("owner", "admin", "member", "viewer"):
            ctx = AccessContext(uuid.uuid4(), uuid.UUID(ws), role)
            sql_ids = {r[0] for r in db.execute(text(f"SELECT d.id FROM documents d WHERE {ACL_SQL}"), acl_params(ctx))}
            py_ids = {d.id for d in docs if can_read_document(db, ctx, d)}
            assert sql_ids == py_ids, role
    finally:
        db.close()


def test_rbac_enforced_on_backend(make_user):
    owner, _, ws = make_user("Rita Owner")
    viewer, viewer_user, _ = make_user("Victor Viewer")
    member, member_user, _ = make_user("Mona Member")
    _add_member(owner, viewer_user["email"], "viewer")
    _add_member(owner, member_user["email"], "member")
    viewer.headers["X-Workspace-ID"] = ws
    member.headers["X-Workspace-ID"] = ws
    doc = upload(owner, "h.md", HANDBOOK_MD).json()["data"][0]

    assert upload(viewer, "x.md", b"# hi\nviewer upload").status_code == 403
    assert viewer.post("/api/sources", json={"name": "s", "source_type": "upload"}).status_code == 403
    assert member.delete(f"/api/documents/{doc['id']}").status_code == 403
    assert member.put(f"/api/documents/{doc['id']}/permissions", json={"visibility": "restricted", "grants": []}).status_code == 403
    assert member.post("/api/workspaces/members", json={"email": viewer_user["email"], "role": "admin"}).status_code == 403
    assert viewer.post("/api/search", json={"query": "vacation"}).status_code == 200  # viewers can search
    # Admins cannot create owners; evaluations cannot escalate role.
    admin, admin_user, _ = make_user("Adam Admin")
    _add_member(owner, admin_user["email"], "admin")
    admin.headers["X-Workspace-ID"] = ws
    assert admin.post("/api/workspaces/members", json={"email": "nobody@test.example", "role": "owner"}).status_code == 403


def test_last_owner_cannot_be_removed(make_user):
    owner, owner_user, ws = make_user("Solo Owner")
    db = SessionLocal()
    mid = db.execute(select(WorkspaceMembership.id).where(WorkspaceMembership.workspace_id == uuid.UUID(ws))).scalar_one()
    db.close()
    assert owner.patch(f"/api/workspaces/members/{mid}", json={"role": "member"}).status_code == 409
    assert owner.delete(f"/api/workspaces/members/{mid}").status_code == 409


def test_authentication_required(app):
    from fastapi.testclient import TestClient

    c = TestClient(app)
    assert c.get("/api/auth/me").status_code == 401
    assert c.get("/api/documents", headers={"X-Workspace-ID": str(uuid.uuid4())}).status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer forged.token.value"}).status_code == 401
    r = c.post("/api/auth/login", json={"email": "nobody@test.example", "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"


def test_upload_validation(make_user):
    c, _, _ = make_user("Uma Uploader")
    assert upload(c, "evil.exe", b"MZ\x90\x00").status_code == 415
    assert upload(c, "fake.pdf", b"<html>not a pdf</html>").status_code == 415
    assert upload(c, "empty.txt", b"").status_code == 415
    assert upload(c, "a.md", HANDBOOK_MD).status_code == 201
    dup = upload(c, "copy.md", HANDBOOK_MD)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_document"


def test_derived_artefacts_do_not_leak_restricted_text(make_user):
    """Search history, traces and evaluation results respect the viewer's access, not the executor's."""
    owner, _, ws = make_user("Odin Owner")
    member, member_user, _ = make_user("Mia Member")
    _add_member(owner, member_user["email"], "member")
    member.headers["X-Workspace-ID"] = ws
    upload(owner, "handbook.md", HANDBOOK_MD)
    secret = upload(owner, "exec-comp.md", SECRET_MD, visibility="restricted").json()["data"][0]

    # The owner's interactive search is invisible to the member (request + trace).
    res = owner.post("/api/search", json={"query": "CEO base salary"}).json()
    assert member.get(f"/api/search/{res['id']}").status_code == 404
    assert member.get(f"/api/observability/traces/{res['trace_id']}").status_code == 404

    # Ingestion trace/log of the restricted document is hidden from the member.
    job_trace = owner.get(f"/api/documents/{secret['id']}").json()["jobs"][0]["trace_id"]
    assert member.get(f"/api/observability/traces/{job_trace}").status_code == 404
    listed = {t["trace_id"] for t in member.get("/api/observability/traces?page_size=200").json()["data"]}
    assert job_trace not in listed

    # An evaluation executed as owner: the member sees metrics but not restricted answers/labels.
    pid = owner.get("/api/pipelines").json()["data"][0]["id"]
    ds = owner.post("/api/evaluations/datasets", json={"name": "perm", "cases": [
        {"question": "What is the CEO base salary?", "reference_answer": "480000 USD", "category": "permission", "access_role": "admin",
         "relevant_documents": [{"document_id": secret["id"], "grade": 3}], "evidence": ["480000"]}]}).json()
    run = owner.post("/api/evaluations/run", json={"dataset_id": ds["id"], "pipeline_id": pid, "run_as_role": "owner"}).json()
    as_member = member.get(f"/api/evaluations/runs/{run['id']}").json()
    assert as_member["metrics"] is not None
    body = str(as_member["results"])
    assert "480000" not in body and "Executive Compensation" not in body
    assert as_member["results"][0]["request_id"] is None
    assert "480000" not in str(member.get(f"/api/evaluations/datasets/{ds['id']}").json())
    # The owner still sees everything.
    assert "Executive Compensation" in str(owner.get(f"/api/evaluations/runs/{run['id']}").json()["results"])
