# Implementation checklist

Each item from the NEXUS specification is listed with its status and where it lives. ✅ means implemented and verified by tests or screenshots. ◐ means implemented, but it needs an external key or is limited. ✗ means not implemented.

## Ingestion
| Item | Status | Where |
|---|---|---|
| PDF, DOCX, TXT, MD, CSV upload | ✅ | `backend/app/ingestion/extractors.py`, `tests/test_extractors.py` |
| URL ingestion with SSRF guard | ✅ | `extractors.fetch_url` |
| SaaS connectors (Drive, Notion, Slack, Confluence) | ✗ | Shown as "not implemented in this build" |
| Validation, deduplication, size limits, retries, job logs | ✅ | `app/api/documents.py`, `app/ingestion/pipeline.py` |
| Structure-aware chunking with context headers | ✅ | `app/ingestion/chunking.py`, `tests/test_chunking.py` |
| OCR | ✗ | Explicit error message |

## Retrieval and generation
| Item | Status | Where |
|---|---|---|
| Local embeddings (ONNX) | ✅ | `app/providers/embeddings.py` |
| OpenAI embeddings | ◐ | Needs `OPENAI_API_KEY` |
| pgvector dense search (HNSW) | ✅ | `app/retrieval/dense.py`, migration 0001 |
| BM25 (Okapi, from tsvector) | ✅ | `app/retrieval/sparse.py`, `tests/test_retrieval.py` |
| Hybrid RRF and weighted fusion | ✅ | `app/retrieval/fusion.py`, `tests/test_fusion_and_rerank.py` |
| Cross-encoder reranking (local, MaxP) | ✅ | `app/providers/rerankers.py`, `app/retrieval/engine.py` |
| Cohere reranking | ◐ | Needs `COHERE_API_KEY` |
| Rule-based query rewriting | ✅ | `app/retrieval/query.py` |
| LLM query rewriting | ◐ | Needs `OPENAI_API_KEY`; not used in the demo numbers |
| Grounded generation with citations | ✅ | `app/generation/`, `tests/test_generation.py` |
| Citation support verification | ✅ | `app/generation/citations.py` |
| Abstention with a reason | ✅ | `RetrievalEngine._evidence_gate` |
| LLM generation (OpenAI) | ◐ | Needs `OPENAI_API_KEY` |

## Security and access
| Item | Status | Where |
|---|---|---|
| Owner, Admin, Member and Viewer RBAC | ✅ | `app/core/deps.py`, [security.md](security.md) |
| Permission-aware retrieval (in SQL) | ✅ | `app/core/access.py`, `tests/test_security.py` |
| No leaks through traces, jobs, evaluations or history | ✅ | `app/services/visibility.py`, `test_derived_artefacts_do_not_leak_restricted_text` |
| Audit log | ✅ | `app/core/audit.py`, *Team & Access* page |
| Secrets only from the environment | ✅ | `app/config.py`, `.env.example` |

## Evaluation and experiments
| Item | Status | Where |
|---|---|---|
| Datasets with graded labels and evidence | ✅ | `app/seed/dataset.py` (34 cases), dataset UI, JSON/CSV upload |
| Label-based metrics | ✅ | `app/evaluation/metrics.py`, `tests/test_metrics.py` |
| Model-judged metrics, labelled separately | ◐ | `app/evaluation/judge.py`; needs a key |
| Run as a role | ✅ | `app/evaluation/runner.py` |
| Run comparison and per-case diffs | ✅ | `/evaluation/compare` |
| Failure analysis | ✅ | Run detail page |
| Experiments with computed findings | ✅ | `/experiments/[id]` |
| No fabricated metrics | ✅ | Every number in the UI comes from stored runs. Empty states say "not run". |

## Pipelines
| Item | Status | Where |
|---|---|---|
| Versioned pipeline configuration | ✅ | `pipeline_versions` |
| Reindex impact shown before saving | ✅ | `POST /pipelines/impact`, `components/nexus/pipeline-editor.tsx` |
| Explicit reindex required | ✅ | Index lifecycle, e2e test "changing chunking requires an explicit reindex" |

## Observability
| Item | Status | Where |
|---|---|---|
| OpenTelemetry spans for queries and ingestion | ✅ | `app/observability/tracing.py` |
| Trace waterfall, latency percentiles, failures | ✅ | `/observability` |
| OTLP export | ◐ | Set `OTEL_EXPORTER_OTLP_ENDPOINT` |
| Structured logs with trace ids | ✅ | `app/observability/logging.py` |

## Frontend and design
| Item | Status | Where |
|---|---|---|
| Dark palette, teal and amber accents, paper reading surface | ✅ | `frontend/src/app/globals.css` |
| Manrope, Inter and IBM Plex Mono | ✅ | `frontend/src/app/layout.tsx` |
| No purple gradients or glassmorphism | ✅ | — |
| Sidebar WORKSPACE / INTELLIGENCE / ADMINISTRATION | ✅ | `components/shell/nav.ts` |
| Topbar: breadcrumbs, ⌘K, notifications, user menu | ✅ | `components/shell/topbar.tsx` |
| Responsive (mobile sheet navigation) | ✅ | e2e `mobile.spec.ts` |
| Charts with a table view and an accessible palette | ✅ | `components/nexus/charts.tsx` |

## Delivery
| Item | Status | Where |
|---|---|---|
| Docker Compose (postgres, redis, api, worker, web) | ✅ | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`; verified from an empty database |
| Demo mode (Meridian, 22 documents, 34 cases) | ✅ | `app/seed/` |
| Backend tests | ✅ | 63 passing |
| Playwright e2e | ✅ | 12 passing (desktop and mobile) |
| Production builds | ✅ | `next build`, Docker images |
