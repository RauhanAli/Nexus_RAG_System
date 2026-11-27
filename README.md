# NEXUS — Enterprise Knowledge Intelligence

NEXUS is a retrieval-augmented generation (RAG) platform that treats **retrieval quality as something you measure, not assume**. It ingests company documents, answers questions with verifiable citations (or declines to answer), enforces document-level permissions inside retrieval itself, and ships an evaluation centre and experiment framework so pipeline changes are judged against labelled data.

The demo workspace uses **Meridian Technologies**, a fictional logistics-software company. Every number shown in the demo comes from a real evaluation run against that corpus. Nothing is hard-coded.

**Live demo:** https://nexus-rag-three.vercel.app. Use the one-click persona buttons on the sign-in page. The API is hosted on demand, so if the page says the API is unreachable, it is offline at the moment.

**Stack:** FastAPI · PostgreSQL 16 + pgvector · Celery + Redis · OpenTelemetry · local ONNX models (bge-small, MiniLM cross-encoder) · Next.js 16 · React 19 · TanStack Query · Tailwind · Playwright · Docker Compose

![Search Playground: a cited answer with the full retrieval trace](docs/screenshots/search-playground.png)

---

## Contents

- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [Demo credentials](#demo-credentials)
- [What is implemented and what is planned](#what-is-implemented-and-what-is-planned)
- [Architecture](#architecture)
- [Retrieval pipeline](#retrieval-pipeline)
- [Permission-aware retrieval](#permission-aware-retrieval)
- [Evaluation methodology](#evaluation-methodology)
- [Demo results](#demo-results)
- [Design decisions and trade-offs](#design-decisions-and-trade-offs)
- [Configuration (environment variables)](#configuration-environment-variables)
- [Local development](#local-development)
- [Testing](#testing)
- [Repository layout](#repository-layout)
- [Further documentation](#further-documentation)

---

## Screenshots

| | |
|---|---|
| ![Overview](docs/screenshots/overview.png) **Overview:** live KPIs and activity, with demo data clearly labelled | ![Experiment](docs/screenshots/experiment.png) **Experiment:** five pipeline arms on the same 34 labelled cases |
| ![Evaluation run](docs/screenshots/evaluation-run.png) **Evaluation run:** label-based metrics, by category, with model-judged scores kept separate | ![Trace waterfall](docs/screenshots/trace-waterfall.png) **Trace:** an OpenTelemetry waterfall for one query, stage by stage |
| ![Document reader](docs/screenshots/document-reader.png) **Document reader:** the paper reading surface, chunk map and per-index status | |

---

## Quick start

Requirements: Docker with Compose v2, about 3 GB of free disk space, and internet access on first start (the ONNX models download once into a volume).

```bash
cp .env.example .env          # optional: every value has a working default for the demo
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API + OpenAPI docs | http://localhost:8000/docs |

On first start the API container:

1. runs the migrations;
2. seeds the Meridian demo workspace (about 2–3 minutes on a laptop CPU);
3. runs the seeded evaluation runs and the experiment for real.

After that, `--if-empty` makes seeding a no-op. To reseed from scratch:

```bash
docker compose exec api python -m app.seed.seed --reset
```

## Demo credentials

On the sign-in page you can use the one-click persona buttons, or sign in with a password:

| Persona | Email | Role | What it demonstrates |
|---|---|---|---|
| Ava Chen | `ava.chen@meridian.example` | Owner | Everything, including restricted documents (compensation bands, incident report) |
| Leo Park | `leo.park@meridian.example` | Member | Can search, upload and run evaluations; restricted documents are invisible |
| Maya Ross | `maya.ross@meridian.example` | Viewer | Read-only; upload and edit controls are absent, and the API returns 403 |

The password for all three is `nexus-demo-2026`. Demo personas exist only when `DEMO_MODE=true`.

Try these things:

- **Answer with citations:** ask *"What is the minimum password length?"* in the Search Playground. You get a cited answer and the full stage-by-stage pipeline trace.
- **Permissions:** ask *"What is the salary band for an L5 Senior Software Engineer?"* as Ava, then as Leo. Leo gets an abstention, because the document never enters his candidate set.
- **Outdated sources:** ask *"How long do we keep support tickets?"*. Retention policy v3 supersedes v2, and the answer cites the current version.
- **Experiment:** open *Experiments → Does hybrid retrieval + reranking beat dense-only?* to see five arms on the same 34 labelled cases.
- **Reindex impact:** open a pipeline and change the chunk size. The editor shows what a reindex would cost and refuses to change silently.

---

## What is implemented and what is planned

### Implemented and verified

| Area | Details |
|---|---|
| Ingestion | PDF (pypdf, running header/footer stripping, page numbers), DOCX (heading hierarchy, tables), TXT, Markdown (front matter, heading paths), CSV (row → record), public URLs (SSRF-guarded, manual redirects re-validated). Magic-byte validation, SHA-256 deduplication, 25 MB limit, retries, per-stage job logs. |
| Chunking | Structure-aware recursive chunking with a token budget and overlap. Each chunk carries a context header (title › section path) that is indexed with it. |
| Embeddings | Local ONNX `BAAI/bge-small-en-v1.5` via fastembed (default, no key needed). OpenAI `text-embedding-3-*` when `OPENAI_API_KEY` is set. A deterministic feature-hash baseline is used for tests. |
| Dense search | pgvector with cosine distance and a partial HNSW index per dimension. |
| Sparse search | True Okapi BM25 (k1 and b configurable), computed from PostgreSQL `tsvector` statistics. It is not `ts_rank`. |
| Fusion | Reciprocal Rank Fusion (k configurable) or weighted score fusion. |
| Reranking | Local ONNX cross-encoder `ms-marco-MiniLM-L-6-v2`, scored at chunk level or MaxP (best sentence window). Cohere `rerank-v3.5` when `COHERE_API_KEY` is set. |
| Generation | **Extractive generator by default** (offline, no LLM: it selects and cites supporting sentences). OpenAI generation when `OPENAI_API_KEY` is set. Citations are resolved and checked for support. Unsupported markers are removed and counted. |
| Abstention | An evidence gate on reranker relevance or dense similarity. The answer says why it abstained. |
| Permissions | Owner > Admin > Member > Viewer. Document visibility is `workspace` or `restricted`, with per-user or minimum-role grants. **Filtering happens inside the SQL of both retrievers**, and derived artefacts (traces, job logs, evaluation results, history) are filtered too. |
| Pipelines | Versioned configurations. Each pipeline references an immutable *knowledge index* (chunking + embedding fingerprint). Changing chunking or the embedding model shows the reindex impact (documents, estimated chunks, embedding tokens and cost) and requires an explicit build. |
| Evaluation | Datasets with graded relevance labels, evidence snippets and an expected behaviour (answer or abstain). Runs execute *as a role*, so permission cases are evaluated honestly. Label-based metrics and model-judged metrics are kept apart. There are run comparison, per-case diffs and failure analysis. |
| Experiments | Multi-arm A/B/n over pipelines on one dataset, with computed findings. The findings are derived from the data, not written by hand. |
| Observability | OpenTelemetry spans for every query and ingestion job, stored in Postgres for the trace waterfall and optionally exported over OTLP/HTTP. Latency percentiles, failure lists and stage breakdowns. |
| Platform | JWT in an httpOnly cookie, bcrypt, workspaces and membership management, an audit log, an RFC 7807-style error envelope, Celery workers (or an in-process thread pool for development), Docker Compose. |
| Frontend | Next.js 16 (App Router), React 19, TanStack Query, shadcn on Base UI, Recharts. Pages cover overview, sources, documents (with a reading surface and chunk map), search playground, pipelines, evaluation, experiments, observability, team and settings. ⌘K command palette, notifications and a responsive layout. |

### Planned, or deliberately not built

| Item | Status |
|---|---|
| SaaS connectors (Google Drive, Notion, Slack, Confluence) | Listed in the UI as **not implemented in this build**. Sources support uploads and public URLs only. |
| LLM query rewriting | Implemented as a pipeline option (`query_rewrite: llm`). It needs an OpenAI key and **is not exercised by the demo numbers**, which use rule-based rewriting. |
| Model-judged metrics (faithfulness, answer relevance, context precision and recall) | Implemented. They need a provider key. The demo runs have none, so the UI shows "not run" instead of invented scores. |
| OCR for scanned PDFs | Not implemented. Such files fail with an explicit "no extractable text" error. |
| SSO/SAML, email invitations, billing | Not implemented. Members are added by an admin, by email. |
| Horizontal scaling of the BM25 statistics | Statistics are computed per query from Postgres. That is fine at this corpus scale; a production deployment would cache document frequencies per index. |

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["Next.js app<br/>(React 19, TanStack Query)"]
  end
  subgraph web["web container"]
    Proxy["/api/* route handler<br/>(same-origin proxy)"]
  end
  subgraph api["api container (FastAPI)"]
    Routes["REST API<br/>auth · RBAC · audit"]
    Engine["Retrieval engine"]
    Gen["Generation + citation check"]
    Eval["Evaluation runner"]
    OTel["OpenTelemetry tracer"]
  end
  subgraph worker["worker container (Celery)"]
    Ingest["Ingestion pipeline"]
    EvalW["Evaluation / experiment jobs"]
  end
  PG[("PostgreSQL 16<br/>+ pgvector")]
  R[("Redis")]
  Models[["ONNX models<br/>bge-small · MiniLM"]]
  Ext[["Optional: OpenAI · Cohere"]]
  Collector[["Optional: OTLP collector"]]

  UI -->|cookie auth| Proxy --> Routes
  Routes --> Engine --> PG
  Engine --> Gen
  Routes -->|enqueue| R --> Ingest & EvalW
  Ingest --> PG
  EvalW --> Engine
  Engine -.-> Models
  Gen -.-> Ext
  OTel --> PG
  OTel -.-> Collector
```

- The browser only ever talks to the Next.js origin. The `/api/[...path]` route handler forwards requests to the API (`API_INTERNAL_URL`), so cookies stay first-party and no CORS setup is needed in production.
- The same Python code runs in the API and the worker. With `TASK_MODE=thread`, jobs run in an in-process pool, so local development needs only Postgres.

### Data model (core)

```mermaid
erDiagram
  WORKSPACE ||--o{ MEMBERSHIP : has
  USER ||--o{ MEMBERSHIP : has
  WORKSPACE ||--o{ KNOWLEDGE_SOURCE : has
  KNOWLEDGE_SOURCE ||--o{ DOCUMENT : contains
  DOCUMENT ||--o{ DOCUMENT_PERMISSION : "restricted grants"
  WORKSPACE ||--o{ KNOWLEDGE_INDEX : "chunking+embedding fingerprint"
  KNOWLEDGE_INDEX ||--o{ DOCUMENT_CHUNK : holds
  DOCUMENT ||--o{ DOCUMENT_CHUNK : "split into"
  DOCUMENT_CHUNK ||--|| CHUNK_EMBEDDING : "vector(dim)"
  KNOWLEDGE_INDEX ||--o{ RETRIEVAL_PIPELINE : "served by"
  RETRIEVAL_PIPELINE ||--o{ PIPELINE_VERSION : versioned
  RETRIEVAL_PIPELINE ||--o{ RETRIEVAL_REQUEST : logs
  RETRIEVAL_REQUEST ||--o{ TRACE_SPAN : traced
  EVALUATION_DATASET ||--o{ EVALUATION_CASE : labels
  EVALUATION_RUN ||--o{ EVALUATION_RESULT : "per case"
  EXPERIMENT ||--o{ EVALUATION_RUN : arms
```

A **knowledge index** is immutable: the same documents chunked and embedded one specific way. Several indexes can coexist, for example 400/60 and 200/30 token chunks. A pipeline points at exactly one index. This is what lets an experiment compare chunk sizes on identical documents, and it is why changing chunking means building a new index instead of silently mutating the live one.

---

## Retrieval pipeline

```mermaid
flowchart TD
  Q["Question"] --> QP["1 · Query processing<br/>normalise, rule or LLM rewrite"]
  QP --> D["2 · Dense search<br/>pgvector cosine, top-k, ACL in SQL"]
  QP --> S["3 · BM25 search<br/>tsvector + Okapi BM25, ACL in SQL"]
  D --> F["4 · Fusion<br/>RRF (k=60) or weighted"]
  S --> F
  F --> RR["5 · Rerank<br/>cross-encoder on top-n, MaxP"]
  RR --> G{"Evidence gate"}
  G -->|"weak evidence"| A["Abstain, with reason"]
  G -->|"enough evidence"| C["6 · Context assembly<br/>dedupe, token budget"]
  C --> GEN["7 · Generate<br/>extractive or LLM"]
  GEN --> CIT["8 · Citation resolution<br/>support score per sentence"]
  CIT --> OUT["Answer + citations + trace"]
```

Every stage is an OpenTelemetry span (`query.process`, `retrieve.dense`, `retrieve.sparse`, `retrieve.fusion`, `retrieve.rerank`, `context.assemble`, `generate.answer`, `citations.verify`) with its inputs, outputs and timings. The Search Playground shows the same information per query: each candidate's dense rank, BM25 rank, fused score and reranker score.

**Why hybrid plus reranking?**
- Dense embeddings handle paraphrase ("I'm about to become a dad" → parental leave) but blur exact tokens such as `P1`, `RPO` or `v1 REST API`.
- BM25 is the opposite.
- RRF merges the two rankings without calibrating their incomparable scores.
- A cross-encoder then reads the query and passage *together*, which fixes ordering errors that neither first-stage retriever can see.

The demo results below show that this trade-off is real rather than assumed.

## Permission-aware retrieval

Permissions are enforced **before ranking, inside the SQL of both retrievers** (`app/core/access.py`). A restricted chunk is never fetched for a user who cannot read it. It is not fetched and then hidden afterwards. Post-filtering would leak information through scores, candidate counts and latency, and it would hand the generator fewer than k results.

The same policy covers derived artefacts (`app/services/visibility.py`):
- Request history and traces show only the caller's own requests, unless the caller is an admin.
- Ingestion traces and job logs for restricted documents are hidden.
- Evaluation results that were run at a higher role than the viewer's redact answers, labels, evidence and titles.

`backend/tests/test_security.py` covers these paths, including cross-workspace isolation.

---

## Evaluation methodology

NEXUS separates two kinds of numbers and never mixes them in one figure.

### 1. Label-based metrics (ground truth, no model involved)

Every case has graded relevance labels and verbatim evidence snippets. The labelling rules are documented in `backend/app/seed/dataset.py`:
- Grade 3 is the authoritative source.
- Grade 2 is a supporting source.
- Grade 1 is related but not authoritative, for example a superseded policy.

| Metric | Definition |
|---|---|
| Hit@k | 1 if any relevant document is in the top k |
| Recall@k / Precision@k | Over relevant *documents*. Ranked chunks are collapsed to documents by first occurrence, so labels stay valid across chunk sizes. |
| MRR@10 | Reciprocal rank of the first relevant document |
| nDCG@k | Graded gain (2^grade − 1), log2 discount |
| Evidence hit@k | A verbatim evidence snippet appears in a top-k chunk (passage-level check) |
| Citation precision | Fraction of cited documents that are labelled relevant |
| Citation support | Lexical support of each answer sentence by the passage it cites |
| Answer F1 | Token F1 against the reference answer |
| Abstention accuracy / false-abstention rate | On `abstain` cases and `answer` cases respectively |
| Latency p50 / p95, tokens, estimated cost | Operational |

A case **passes** when:
- for answerable cases: a relevant document is in the top 5, the system did not abstain, and its citations point mainly at relevant documents (precision ≥ 0.5 and at least one grade ≥ 2 source);
- for abstain cases: the system abstained.

### 2. Model-judged metrics (opinions, labelled as such)

These are faithfulness, answer relevance, context precision and context recall, scored by an LLM judge (`app/evaluation/judge.py`). They run only when a judge model is selected and a key is configured. They are stored separately and always shown with a "model-judged" label.

### Dataset

The Meridian dataset has **34 cases in 7 categories**:

| Category | Cases | What it tests |
|---|---|---|
| exact | 9 | Exact facts |
| semantic | 9 | Paraphrased questions |
| multi-document | 4 | Answers that need two sources |
| conflicting | 2 | Sources that disagree; the answer must surface the conflict |
| outdated | 3 | A superseded policy is present; only the current one counts |
| permission | 3 | Restricted documents; correct behaviour depends on the role |
| no-evidence | 4 | Nothing in the corpus answers it; the system must abstain |

A run executes **as a role**. Permission cases become *abstain* cases for members and viewers, so a member run measures what a member actually gets.

## Demo results

These numbers come from the seeded experiment: 34 cases, executed as Owner, CPU-only, extractive generation, no LLM. Ranking and pass-rate figures are reproducible: two independent seeds (local and a fresh Docker database) produced identical values. Ties in BM25 and RRF are broken by content, not by random IDs. Latency is not reproducible in the same way: it depends on the machine and its load. The figures below come from an otherwise idle laptop CPU.

| Arm | Pipeline | Hit@1 | MRR@10 | nDCG@5 | Pass rate | p95 latency |
|---|---|---|---|---|---|---|
| A | Dense only | 0.90 | 0.933 | 0.911 | 0.74 | 263 ms |
| B | BM25 only | 0.90 | 0.939 | 0.906 | 0.82 | 280 ms |
| C | Hybrid RRF | 0.87 | 0.916 | 0.895 | 0.76 | 290 ms |
| D | **Hybrid + rerank (default)** | **1.00** | **1.000** | **0.976** | 0.79 | 1621 ms |
| E | Hybrid + rerank, 200-token chunks | 1.00 | 1.000 | 0.976 | 0.76 | 988 ms |

What the data shows:

- **Reranking is what reaches perfect top-1 ranking.** Fusion on its own (C) was slightly *worse* than either retriever alone on this small corpus. RRF promotes documents that both retrievers rank moderately, and here that sometimes displaced the single best document. The cross-encoder fixes this.
- **Pass rate is not driven by ranking alone.** Arms B and D fail the same five answerable cases: four semantic and one multi-document, all *abstained although relevant evidence was retrieved*. The difference is in the no-evidence questions. D answers 2 of the 4, while BM25-only answers only 1, because weak lexical matches give the abstention gate a clearer signal. Calibrating the abstention thresholds per pipeline, and trying an LLM generator on the paraphrased questions, are the next experiments.
- **Reranking costs latency.** The cross-encoder runs on CPU, and p95 rises roughly sixfold. With 200-token chunks (E) there are fewer, shorter rerank pairs, which cuts p95 by about 40% for the same ranking quality.
- A **Member run** of the default pipeline has 27 answerable and 7 abstain cases, a pass rate of 0.79 and abstention accuracy of 0.71. All three permission cases pass, because the restricted documents are never retrieved.

---

## Design decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| Postgres + pgvector for vectors, text and metadata | One transactional store makes ACL joins, BM25 statistics and vectors consistent, with no sync jobs | A dedicated vector database scales further past roughly 10⁷ chunks |
| BM25 computed from `tsvector` instead of `ts_rank` | `ts_rank` is not BM25 (no IDF saturation or length normalisation), which made lexical-only comparisons unfair | One extra statistics query per search |
| Local ONNX models by default | The demo and the tests run offline with no keys, and the numbers are reproducible | Lower quality than large hosted models; reranking latency on CPU |
| Extractive generator by default | No fabricated text: every sentence is copied from a cited source | Answers are less fluent, and multi-document synthesis is weak |
| Immutable knowledge indexes | Experiments on chunking are honest, and live traffic never reads a half-built index | Storage grows with every configuration you keep |
| Document-level relevance labels | Labels survive changes to chunk size | Passage precision is covered only by the evidence-snippet metric |
| Traces stored in Postgres (and optionally exported) | The in-app waterfall works with zero extra infrastructure | Not a replacement for a real tracing backend at high volume |

---

## Configuration (environment variables)

All secrets come from the environment. Nothing is committed. See `.env.example`.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://nexus:nexus@localhost:55433/nexus` | Postgres with pgvector |
| `REDIS_URL` | `redis://localhost:56380/0` | Celery broker and result backend |
| `TASK_MODE` | `thread` (`celery` in compose) | Where background jobs run |
| `JWT_SECRET` | dev-only value | **Set a random value of 32+ characters in any shared deployment** |
| `JWT_TTL_MINUTES` | `720` | Session length |
| `COOKIE_SECURE` | `false` | Set `true` behind HTTPS |
| `DEMO_MODE` | `true` | Seeds the Meridian workspace and enables persona login |
| `STORAGE_DIR` | `./data/uploads` | Original uploaded files |
| `MODEL_CACHE_DIR` | `~/.cache/nexus-models` | ONNX model cache |
| `MAX_UPLOAD_MB` | `25` | Upload size limit |
| `OPENAI_API_KEY` | — | Enables OpenAI embeddings, generation, LLM query rewriting and the LLM judge |
| `COHERE_API_KEY` | — | Enables Cohere reranking |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | — | Also export spans over OTLP/HTTP |
| `OTEL_SERVICE_NAME` | `nexus-api` | Service name on exported spans |
| `ALLOW_PRIVATE_URLS` | `false` | Disables the SSRF guard. **Local testing only.** |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Only needed if the browser calls the API directly |
| `API_INTERNAL_URL` (web) | `http://localhost:8000` | Where the Next.js proxy forwards `/api/*` |

Providers without keys appear in the UI as *not configured* and cannot be selected. They are never simulated.

## Local development

```bash
# 1. Infrastructure only
docker compose up -d postgres redis

# 2. Backend (Python 3.12)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed.seed --if-empty
uvicorn app.main:app --reload --port 8000

# 3. Frontend (Node 20.9+)
cd frontend
npm install
npm run dev            # http://localhost:3000
```

## Testing

```bash
cd backend && pytest            # 63 tests: chunking, extractors, BM25/RRF/rerank, metrics, generation, ACL and leak tests, API
cd backend && ruff check .

cd frontend && npm run typecheck && npm run build
cd frontend && npx playwright install chromium && npm run test:e2e   # needs the app running on :3000
```

The Playwright suite has 12 tests over desktop and mobile projects:
- sign-in and redirects;
- a cited answer with a pipeline trace;
- restricted documents (UI and API);
- viewer restrictions;
- upload → index → delete;
- explicit reindex for chunking changes;
- run comparison, experiments and the trace waterfall;
- mobile navigation.

Set `E2E_BASE_URL` to target another host, or `PW_CHANNEL=chrome` to use an installed Chrome.

## Repository layout

```
backend/
  app/
    api/            REST routers (auth, documents, search, pipelines, evaluations, …)
    core/           access control, auth, audit, error envelope
    ingestion/      extractors, chunking, ingestion pipeline
    retrieval/      dense, BM25, fusion, engine, pipeline config
    generation/     extractive and LLM generation, citation resolution
    evaluation/     metrics, LLM judge, run and experiment runner
    observability/  OpenTelemetry tracer → Postgres span exporter, logging
    providers/      embeddings, rerankers, LLMs, catalog and pricing
    services/       search orchestration, pipelines, visibility policy
    seed/           Meridian corpus (22 docs), 34-case dataset, seeding
  alembic/          migrations
  tests/            pytest suite
frontend/
  src/app/          App Router pages ((app)/… is the authenticated shell)
  src/components/   shell (sidebar, topbar, ⌘K) and nexus UI building blocks
  e2e/              Playwright tests
docs/               architecture, evaluation, security, operations, implementation checklist
```

## Further documentation

- [docs/architecture.md](docs/architecture.md): components, request flow and the index lifecycle
- [docs/evaluation.md](docs/evaluation.md): metric formulas, labelling guide and how to add a dataset
- [docs/security.md](docs/security.md): RBAC matrix, ACL enforcement and the threat model
- [docs/operations.md](docs/operations.md): deployment, observability and troubleshooting
- [docs/implementation-checklist.md](docs/implementation-checklist.md): the specification, item by item

All company names, people and data in the demo are fictional.
