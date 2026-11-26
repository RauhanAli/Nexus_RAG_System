# Architecture

## Components

| Component | Technology | Responsibility |
|---|---|---|
| `web` | Next.js 16 (App Router, standalone output), React 19 | UI. The `/api/[...path]` route handler proxies to the API, so auth cookies stay first-party. |
| `api` | FastAPI, SQLAlchemy 2, Alembic | REST API, auth and RBAC, synchronous search, enqueueing jobs |
| `worker` | Celery (Redis broker) | Ingestion, index builds, evaluation runs, experiments |
| `postgres` | PostgreSQL 16 + pgvector | Every piece of state: documents, chunks, vectors, tsvectors, runs, spans, audit |
| `redis` | Redis 7 | Celery broker and results |

The API and the worker share one codebase. `TASK_MODE=thread` replaces Celery with an in-process pool, so local development needs only Postgres.

## Ingestion

```mermaid
sequenceDiagram
  participant U as User
  participant A as API
  participant W as Worker
  participant DB as Postgres
  U->>A: POST /documents/upload (multipart)
  A->>A: validate type, magic bytes, size, SHA-256 dedupe
  A->>DB: Document(status=queued), IngestionJob
  A-->>U: 201 {document, job}
  A->>W: ingest(job_id)
  W->>W: extract → blocks (page, heading path)
  W->>W: chunk per index (token budget, overlap, context header)
  W->>W: embed (batched)
  W->>DB: chunks + embeddings for every ready index, status=indexed
  Note over W,DB: every step is a span and a job-log entry; failures keep the stage and error
```

When a document is uploaded, it is chunked and embedded into **every ready index**. A new index (for example a different chunk size) is filled only by an explicit *build*. The pipeline editor shows the impact of a build first: documents to re-chunk, estimated chunks, embedding tokens and estimated cost.

## Index lifecycle

```mermaid
stateDiagram-v2
  [*] --> pending: pipeline saved with new chunking or embedding
  pending --> building: Admin clicks "Build index"
  building --> ready
  building --> failed
  failed --> building: retry
  ready --> [*]
```

An index's identity is a fingerprint of `(chunking strategy, chunk size, overlap, embedding provider, model)` (`app/ingestion/indexes.py`). If two pipelines have the same fingerprint, they share an index. A pipeline whose index is not ready cannot serve queries, and the UI says so; it never falls back silently.

## Search request

`app/services/search.py` orchestrates a request:

1. Resolve the pipeline and its pinned configuration version.
2. Open a root span `search.request`.
3. `RetrievalEngine.retrieve` (`app/retrieval/engine.py`):
   - query processing;
   - dense and BM25 retrieval, each ACL-filtered in SQL;
   - fusion;
   - reranking;
   - the evidence gate;
   - context assembly with near-duplicate removal and a token budget.
4. Generation (`app/generation/generator.py`): extractive or LLM. Citations are resolved against the context passages, and each sentence gets a support score.
5. Persist the `RetrievalRequest` with per-stage candidates, timings, tokens and estimated cost, so the playground can replay the trace.

## Observability

`app/observability/tracing.py` configures an OpenTelemetry `TracerProvider` with two processors:

- a span processor that writes finished spans to `trace_spans`, used by the in-app waterfall and the latency statistics;
- an OTLP/HTTP exporter when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (Jaeger, Tempo, Honeycomb and others).

Logs are structured with structlog and carry `trace_id`, so a log line can be matched to its trace.

## Frontend structure

- `src/app/(app)/layout.tsx` renders the authenticated shell in the browser. Data comes from TanStack Query, keyed by workspace (`wsKey`), so switching workspaces can never show stale data from another one.
- `src/components/shell/` holds the sidebar (WORKSPACE / INTELLIGENCE / ADMINISTRATION), the topbar (breadcrumbs, ⌘K, notifications, user menu) and the command palette.
- `src/components/nexus/` holds the shared building blocks: panels, stat tiles, charts with a table view, the pipeline editor with reindex impact, and the evaluation widgets.
- The design tokens are in `src/app/globals.css`:
  - dark surfaces `#0C1420`;
  - teal `#48C9A5` for primary actions;
  - amber `#D6A86A` for warnings;
  - the paper reading surface `#F4F5F1`;
  - the fonts Manrope (headings), Inter (UI) and IBM Plex Mono (data).
