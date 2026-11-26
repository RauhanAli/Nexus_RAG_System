# Security model

## Roles

Roles are per workspace and strictly ordered: **Owner > Admin > Member > Viewer**. Every route declares a minimum role (`app/core/deps.py`). The UI hides controls the current role cannot use. The UI is a convenience only: the API is the enforcement point.

| Capability | Viewer | Member | Admin | Owner |
|---|:-:|:-:|:-:|:-:|
| Search, read documents they can access, view evaluations, experiments, traces | ✓ | ✓ | ✓ | ✓ |
| Upload documents, add URL sources, retry or reindex a document | | ✓ | ✓ | ✓ |
| Create or edit pipelines (new versions) | | ✓ | ✓ | ✓ |
| Create datasets, run evaluations and experiments | | ✓ | ✓ | ✓ |
| Delete documents or sources, edit document permissions | | | ✓ | ✓ |
| Set the default pipeline, archive pipelines, **build indexes** | | | ✓ | ✓ |
| Manage members and roles, view the audit log, edit workspace settings | | | ✓ | ✓ |
| Delete the workspace | | | | ✓ |

Admins cannot grant a role higher than their own, and cannot change the role of an Owner (`_guard_role_change`).

## Document access

- `visibility = workspace`: readable by every member of the workspace.
- `visibility = restricted`: readable by Admins and Owners, plus any user or minimum role listed in `document_permissions`.

The rule is a single SQL predicate (`document_access_clause` and `ACL_SQL` in `app/core/access.py`). It is embedded in:

- the **dense** retriever's pgvector query and the **BM25** retriever's statistics and scoring queries, so restricted chunks are never candidates;
- document lists, document detail, chunks and content;
- source history, failed-job lists and notifications.

### Why pre-filtering and not post-filtering

Removing restricted hits *after* ranking leaks information:
- top-k counts shrink;
- scores and latency change depending on hidden content;
- BM25 document frequencies would include hidden text.

NEXUS computes BM25 statistics over the caller's readable chunks only, so even IDF values reveal nothing.

### Derived artefacts

The policy is in `app/services/visibility.py`.

| Artefact | Rule |
|---|---|
| Search requests and their traces | Visible to the requester and to Admins and Owners |
| Ingestion traces and job logs | Hidden from non-admins when the document is restricted. Job logs store document IDs, never titles. |
| Evaluation results | Runs can execute *as* a higher role. When a viewer's rank is below the run role, answers, labels, evidence and titles of restricted documents are redacted, and the underlying request is not linked. |

`tests/test_security.py` covers:
- retrieval isolation for each role;
- cross-workspace isolation;
- derived-artefact leaks (traces, jobs, evaluations and history).

## Authentication

- Passwords are hashed with bcrypt.
- Sessions are HS256 JWTs (`JWT_SECRET`, at least 32 characters) in an `httpOnly`, `SameSite=Lax` cookie. Set `COOKIE_SECURE=true` behind HTTPS.
- The browser talks only to the Next.js origin, which proxies `/api/*`, so the cookie is first-party.
- Every request names its workspace in `X-Workspace-ID`. Membership is checked on each request.

## Input handling

- **Uploads:** an extension allow-list, a magic-byte check (PDF and DOCX), a binary-content check for text formats, a size limit (`MAX_UPLOAD_MB`), and SHA-256 deduplication per workspace.
- **URL ingestion:** http(s) only. DNS is resolved and private, loopback, link-local and reserved addresses are refused. Redirects are followed manually so every hop is re-checked. Pages are limited to 5 MB and to HTML or text content types.
- **Errors:** they use a consistent envelope `{error: {code, message, details}}` and never include stack traces.

## Audit log

The following are written to `audit_events` with the actor, target, details and IP:
- sign-in;
- workspace, member and role changes;
- document upload and deletion;
- permission changes;
- pipeline creation and versions;
- index builds;
- evaluation and experiment runs.

## Secrets

Secrets are read from environment variables only (`.env` is git-ignored; `.env.example` holds placeholders). Provider keys are never returned by the API. `/settings` reports only whether a provider is configured.
