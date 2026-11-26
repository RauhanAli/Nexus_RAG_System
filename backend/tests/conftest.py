"""Test configuration: real PostgreSQL + pgvector (database ``nexus_test``), synchronous tasks,
deterministic hash embeddings and no reranker by default for speed."""
import os
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://nexus:nexus@localhost:55433/nexus_test")
os.environ.update({"TASK_MODE": "sync", "ENVIRONMENT": "test", "DEMO_MODE": "false", "DEFAULT_EMBEDDING_PROVIDER": "hash",
                   "DEFAULT_EMBEDDING_MODEL": "feature-hash-v1", "DEFAULT_RERANK_PROVIDER": "none", "OPENAI_API_KEY": "",
                   "COHERE_API_KEY": ""})
os.environ.setdefault("STORAGE_DIR", f"/tmp/nexus-test-storage-{os.getpid()}")

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from alembic import command  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import reset_engine  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def database():
    url = get_settings().database_url
    eng = create_engine(url, isolation_level="AUTOCOMMIT")
    with eng.connect() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    eng.dispose()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")
    reset_engine(url)
    yield


@pytest.fixture(scope="session")
def app():
    from app.main import app as fastapi_app

    return fastapi_app


def _client(app):
    return TestClient(app)


@pytest.fixture
def make_user(app):
    """Register a user (gets an owner workspace). Returns (client, user_json, workspace_id)."""

    def _make(name: str = "User"):
        c = _client(app)
        email = f"{name.lower().replace(' ', '.')}-{uuid.uuid4().hex[:8]}@test.example"
        r = c.post("/api/auth/register", json={"email": email, "name": name, "password": "correct-horse-battery", "workspace_name": f"{name} WS"})
        assert r.status_code == 201, r.text
        body = r.json()
        ws = body["user"]["workspaces"][0]["id"]
        c.headers["X-Workspace-ID"] = ws
        return c, body["user"], ws

    return _make


def upload(client, filename: str, content: bytes, **form):
    r = client.post("/api/documents/upload", files=[("files", (filename, content))], data=form)
    return r


HANDBOOK_MD = b"""# Leave Policy
## Vacation
Full-time employees receive 25 days of paid vacation per calendar year. Up to 5 unused days carry over.
## Parental leave
Primary caregivers receive 16 weeks of fully paid parental leave. Secondary caregivers receive 6 weeks.
"""

SECURITY_MD = b"""# Security Standard
## Authentication
Multi-factor authentication is mandatory. Hardware keys are required for production access.
## Laptops
All laptops must use full-disk encryption and lock after five minutes of inactivity.
"""

SECRET_MD = b"""# Executive Compensation
The CEO base salary is 480000 USD with a target bonus of 60 percent. Board approval is required for changes.
"""
