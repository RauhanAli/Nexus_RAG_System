"""NEXUS relational data model.

Every tenant-owned row carries a ``workspace_id`` so that isolation can be enforced
with a single predicate. Chunks denormalise ``workspace_id`` so retrieval queries never
need to join back through documents to scope a search.
"""
from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> uuid.UUID:
    return uuid.uuid4()


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)


def ts(nullable: bool = False, **kw: Any) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=nullable, **kw)


def fk(target: str, nullable: bool = False, ondelete: str = "CASCADE", index: bool = True):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=index)


class RoleName(str, enum.Enum):
    owner = "owner"
    admin = "admin"
    member = "member"
    viewer = "viewer"


ROLE_RANK = {"viewer": 10, "member": 20, "admin": 30, "owner": 40}


# --------------------------------------------------------------------------- identity


class Role(Base):
    """Reference table: role name, rank and the permissions it grants."""

    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(20), primary_key=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    permissions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = ts(default=utcnow)
    last_login_at: Mapped[datetime | None] = ts(nullable=True)


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = ts(default=utcnow)


class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_membership"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    user_id: Mapped[uuid.UUID] = fk("users.id")
    role: Mapped[str] = mapped_column(String(20), ForeignKey("roles.name"), nullable=False)
    created_at: Mapped[datetime] = ts(default=utcnow)

    user: Mapped[User] = relationship(lazy="joined")
    workspace: Mapped[Workspace] = relationship(lazy="joined")


# --------------------------------------------------------------------------- knowledge


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # upload | url | google_drive | notion | slack | confluence
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # active | syncing | error | unconfigured
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    last_synced_at: Mapped[datetime | None] = ts(nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = ts(default=utcnow)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("workspace_id", "content_hash", name="uq_document_hash"),
        CheckConstraint("visibility in ('workspace','restricted')", name="ck_document_visibility"),
        Index("ix_documents_ws_status", "workspace_id", "status"),
    )
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    source_id: Mapped[uuid.UUID] = fk("knowledge_sources.id")
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # pdf docx txt md csv url
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="application/octet-stream")
    source_uri: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    storage_path: Mapped[str | None] = mapped_column(Text)
    # queued | processing | indexed | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    doc_metadata: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    page_count: Mapped[int | None] = mapped_column(Integer)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extracted_text: Mapped[str | None] = mapped_column(Text)
    # Snapshot of chunking/embedding config used for the chunks of the default index.
    indexing_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    visibility: Mapped[str] = mapped_column(String(20), nullable=False, default="workspace")
    uploaded_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    uploaded_at: Mapped[datetime] = ts(default=utcnow)
    indexed_at: Mapped[datetime | None] = ts(nullable=True)

    source: Mapped[KnowledgeSource] = relationship(lazy="joined")


class DocumentPermission(Base):
    """Grant on a *restricted* document, to a single user or to every member at/above a role."""

    __tablename__ = "document_permissions"
    __table_args__ = (
        CheckConstraint("(user_id IS NOT NULL) <> (min_role IS NOT NULL)", name="ck_perm_target"),
        Index("ix_docperm_doc_user", "document_id", "user_id"),
    )
    id: Mapped[uuid.UUID] = pk()
    document_id: Mapped[uuid.UUID] = fk("documents.id")
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    min_role: Mapped[str | None] = mapped_column(String(20), ForeignKey("roles.name"))
    granted_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)


class KnowledgeIndex(Base):
    """An immutable chunking + embedding configuration and the chunks built with it.

    Changing chunk size or embedding model means a *new* index that must be explicitly
    built; existing indexes keep serving the pipelines that reference them.
    """

    __tablename__ = "knowledge_indexes"
    __table_args__ = (UniqueConstraint("workspace_id", "fingerprint", name="uq_index_fingerprint"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    chunking_strategy: Mapped[str] = mapped_column(String(40), nullable=False, default="structure_recursive")
    chunk_size: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_overlap: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_provider: Mapped[str] = mapped_column(String(40), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(200), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    # pending (needs build) | building | ready | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_chunk_terms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)
    built_at: Mapped[datetime | None] = ts(nullable=True)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("index_id", "document_id", "ordinal", name="uq_chunk_ordinal"),
        Index("ix_chunks_tsv", "tsv", postgresql_using="gin"),
        Index("ix_chunks_index_ws", "index_id", "workspace_id"),
    )
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", index=False)
    document_id: Mapped[uuid.UUID] = fk("documents.id")
    index_id: Mapped[uuid.UUID] = fk("knowledge_indexes.id", index=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Header (title + section path) prepended for embedding & BM25 ("contextual chunk header").
    context_header: Mapped[str] = mapped_column(Text, nullable=False, default="")
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    term_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(Text)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(context_header,'')), 'B') || "
            "setweight(to_tsvector('english', text), 'A')",
            persisted=True,
        ),
    )
    created_at: Mapped[datetime] = ts(default=utcnow)


class ChunkEmbedding(Base):
    """Embeddings live in their own table so one chunk table can serve indexes of any dimension.

    An HNSW expression index exists per dimension (see migration / ``ensure_vector_index``).
    """

    __tablename__ = "chunk_embeddings"
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    index_id: Mapped[uuid.UUID] = fk("knowledge_indexes.id")
    dim: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(), nullable=False)
    created_at: Mapped[datetime] = ts(default=utcnow)


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (Index("ix_jobs_ws_created", "workspace_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", index=False)
    document_id: Mapped[uuid.UUID | None] = fk("documents.id", nullable=True)
    source_id: Mapped[uuid.UUID | None] = fk("knowledge_sources.id", nullable=True)
    index_id: Mapped[uuid.UUID | None] = fk("knowledge_indexes.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="ingest")  # ingest | reindex | build_index
    # queued | running | succeeded | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    stage: Mapped[str] = mapped_column(String(30), nullable=False, default="upload")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error: Mapped[str | None] = mapped_column(Text)
    stage_log: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    trace_id: Mapped[str | None] = mapped_column(String(32))
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)
    started_at: Mapped[datetime | None] = ts(nullable=True)
    finished_at: Mapped[datetime | None] = ts(nullable=True)


# --------------------------------------------------------------------------- retrieval


class RetrievalPipeline(Base):
    __tablename__ = "retrieval_pipelines"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_pipeline_name"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    index_id: Mapped[uuid.UUID] = fk("knowledge_indexes.id", ondelete="NO ACTION")
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)
    updated_at: Mapped[datetime] = ts(default=utcnow)

    index: Mapped[KnowledgeIndex] = relationship(lazy="joined")


class PipelineVersion(Base):
    """Immutable snapshot of a pipeline's retrieval configuration (the 'retrieval configuration')."""

    __tablename__ = "pipeline_versions"
    __table_args__ = (UniqueConstraint("pipeline_id", "version", name="uq_pipeline_version"),)
    id: Mapped[uuid.UUID] = pk()
    pipeline_id: Mapped[uuid.UUID] = fk("retrieval_pipelines.id")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False)
    change_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)


class RetrievalRequest(Base):
    __tablename__ = "retrieval_requests"
    __table_args__ = (Index("ix_requests_ws_created", "workspace_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", index=False)
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    pipeline_id: Mapped[uuid.UUID | None] = fk("retrieval_pipelines.id", nullable=True, ondelete="SET NULL")
    pipeline_version: Mapped[int | None] = mapped_column(Integer)
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="playground")  # playground | api | evaluation
    query: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_query: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rewritten_query: Mapped[str | None] = mapped_column(Text)
    filters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    trace_id: Mapped[str | None] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="succeeded")
    error: Mapped[str | None] = mapped_column(Text)
    answer: Mapped[dict | None] = mapped_column(JSONB)
    results: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    stage_timings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    feedback: Mapped[str | None] = mapped_column(String(10))  # up | down
    feedback_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = ts(default=utcnow)


class TraceSpan(Base):
    """OpenTelemetry spans persisted by ``DatabaseSpanExporter`` ("retrieval traces")."""

    __tablename__ = "trace_spans"
    __table_args__ = (Index("ix_spans_ws_start", "workspace_id", "start_time"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trace_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    span_id: Mapped[str] = mapped_column(String(16), nullable=False)
    parent_span_id: Mapped[str | None] = mapped_column(String(16))
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="internal")
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="ok")
    status_message: Mapped[str | None] = mapped_column(Text)
    start_time: Mapped[datetime] = ts()
    end_time: Mapped[datetime] = ts()
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    attributes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    events: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)


# --------------------------------------------------------------------------- evaluation


class EvaluationDataset(Base):
    __tablename__ = "evaluation_datasets"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_dataset_name"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)


class EvaluationCase(Base):
    __tablename__ = "evaluation_cases"
    id: Mapped[uuid.UUID] = pk()
    dataset_id: Mapped[uuid.UUID] = fk("evaluation_datasets.id")
    question: Mapped[str] = mapped_column(Text, nullable=False)
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # [{"document_id": "...", "grade": 1..3}] — document-level graded relevance labels.
    relevant_documents: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    # Verbatim evidence snippets; a chunk containing one counts as a relevant passage.
    evidence: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="semantic")
    expected_behavior: Mapped[str] = mapped_column(String(20), nullable=False, default="answer")  # answer | abstain
    # Permission-dependent label: if the evaluating role ranks below this, the relevant documents
    # are invisible to it, so the correct outcome is to abstain (and retrieve nothing relevant).
    access_role: Mapped[str | None] = mapped_column(String(20), ForeignKey("roles.name"))
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = ts(default=utcnow)


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dataset_id: Mapped[uuid.UUID] = fk("evaluation_datasets.id")
    # [{"label": "A", "pipeline_id": "...", "version": 1}]
    arms: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")  # draft|running|completed|failed
    conclusion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)
    completed_at: Mapped[datetime | None] = ts(nullable=True)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (Index("ix_runs_ws_created", "workspace_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", index=False)
    dataset_id: Mapped[uuid.UUID] = fk("evaluation_datasets.id")
    pipeline_id: Mapped[uuid.UUID] = fk("retrieval_pipelines.id")
    pipeline_version: Mapped[int] = mapped_column(Integer, nullable=False)
    config_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    experiment_id: Mapped[uuid.UUID | None] = fk("experiments.id", nullable=True, ondelete="SET NULL")
    arm_label: Mapped[str | None] = mapped_column(String(40))
    # Runs may only *drop* privileges relative to the user who started them.
    run_as_role: Mapped[str] = mapped_column(String(20), nullable=False)
    generate_answers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    judge_model: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    case_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    created_at: Mapped[datetime] = ts(default=utcnow)
    started_at: Mapped[datetime | None] = ts(nullable=True)
    finished_at: Mapped[datetime | None] = ts(nullable=True)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (UniqueConstraint("run_id", "case_id", name="uq_result_case"),)
    id: Mapped[uuid.UUID] = pk()
    run_id: Mapped[uuid.UUID] = fk("evaluation_runs.id")
    case_id: Mapped[uuid.UUID] = fk("evaluation_cases.id")
    request_id: Mapped[uuid.UUID | None] = fk("retrieval_requests.id", nullable=True, ondelete="SET NULL", index=False)
    ranked_documents: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    ranked_chunks: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    answer: Mapped[str | None] = mapped_column(Text)
    abstained: Mapped[bool | None] = mapped_column(Boolean)
    judge: Mapped[dict | None] = mapped_column(JSONB)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = ts(default=utcnow)


# --------------------------------------------------------------------------- audit


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_ws_created", "workspace_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID | None] = fk("workspaces.id", nullable=True, index=False)
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL", index=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = ts(default=utcnow)
