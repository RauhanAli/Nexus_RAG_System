# Operations

## Running with Docker Compose

```bash
cp .env.example .env     # set JWT_SECRET for anything shared
docker compose up --build -d
docker compose logs -f api worker
```

The API container's command is:

```
alembic upgrade head && python -m app.seed.seed --if-empty && uvicorn …
```

- With `DEMO_MODE=true`, the first start seeds the Meridian workspace and runs the baseline evaluations and the experiment. This takes about 2–3 minutes on CPU.
- Models download once into the `models` volume. Until they have downloaded, the first search can take noticeably longer.

| Volume | Contents |
|---|---|
| `pgdata` | Database |
| `uploads` | Original files (`STORAGE_DIR`) |
| `models` | ONNX model cache (`MODEL_CACHE_DIR`) |

### Production checklist

- Set `JWT_SECRET` (32+ random characters) and `COOKIE_SECURE=true`, and serve over HTTPS.
- Set `DEMO_MODE=false` so demo personas and seeding are disabled.
- Use a managed Postgres with the `vector` extension. Run `alembic upgrade head` as a release step.
- Scale `worker` replicas for ingestion throughput. The API is stateless.
- Point `OTEL_EXPORTER_OTLP_ENDPOINT` at your collector.
- Back up `pgdata` and `uploads` together. Chunks and vectors can always be rebuilt from the uploads with an index build.

## Observability

- **In-app:** *Observability* shows query volume, p50/p95 latency per stage, error rate, failed jobs and a trace list. Each trace opens a waterfall with the attributes of every span.
- **External:** with `OTEL_EXPORTER_OTLP_ENDPOINT=http://collector:4318`, the same spans are exported over OTLP/HTTP. The service name comes from `OTEL_SERVICE_NAME`.
- **Logs:** structured JSON on stdout. Lines written inside a span carry `trace_id`.

Span names:

| Span | Meaning |
|---|---|
| `search.request` | Root span of a query |
| `query.process`, `query.embed` | Normalisation and rewriting, then embedding the query |
| `retrieve.dense`, `retrieve.sparse`, `retrieve.fusion`, `retrieve.rerank` | Retrieval stages (`retrieve.sparse` is BM25) |
| `context.assemble` | Deduplication and token budgeting |
| `generate.answer`, `citations.verify` | Answer generation and the citation support check |
| `ingest.document` / `ingest.build_index` | Ingestion roots, with `ingest.extract`, `ingest.normalize`, `ingest.chunk`, `ingest.embed` and `ingest.index` beneath |

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| A document stays *Queued* | The worker is not running, or `TASK_MODE` doesn't match the deployment. Check `docker compose logs worker`. |
| "No extractable text" for a PDF | The PDF is scanned. OCR is not supported. |
| A URL source fails with an SSRF guard error | The URL resolves to a private address. `ALLOW_PRIVATE_URLS=true` is for local testing only. |
| A pipeline shows *Index not built* | Chunking or the embedding model changed. An Admin must click *Build index*. |
| A provider is greyed out in the pipeline editor | Its API key is not set. See `/settings`. |
| An upload says "An identical document already exists" | SHA-256 deduplication. The same bytes are already in the workspace. |
