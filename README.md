# DealForge

A proposal and deal-room workspace for sales and delivery teams. Internal users prepare and approve proposals; clients receive a scoped, private bearer link to review the published snapshot, ask questions and record a decision.

## Run with PostgreSQL (Docker Compose)

Requires Docker Compose and a Gemini API key for live proposal generation. The OpenAI-compatible endpoint and verified model are preconfigured in `.env.example`. Compose binds PostgreSQL to `127.0.0.1:5432` for local development.

```sh
cp .env.example .env
python -c 'import secrets; print(secrets.token_hex(32))'
# Set JWT_SECRET in .env to the generated value.
# Set LLM_API_KEY in .env to your Gemini API key; keep .env private.
# For an isolated demo only, set DEMO_SEED=true.
docker compose up --build
```

Open http://localhost:8000. Demo sign-in: `demo@dealforge.local` / `DealForgeDemo!2026`. The sign-in screen identifies demo mode; **never enable DEMO_SEED in a public deployment**. To create your own account instead:

```sh
docker compose exec app python -m dealforge.seed --email you@example.com --name "Your Name" --workspace "Your Company"
```

## Local development without Docker

Python 3.12, Node 24. SQLite is a local-development/test fallback; PostgreSQL is the deployment database.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.lock
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DEMO_SEED=true
(cd frontend && npm ci && npm run build)
(cd backend && alembic upgrade head && python -m dealforge.seed --demo)
(cd backend && uvicorn dealforge.main:app --reload --port 8000)
```

For frontend development, run `npm run dev` in `frontend`; Vite proxies API requests to port 8000. The compiled application is served by FastAPI, avoiding cross-origin credential handling. On Windows use the corresponding PowerShell environment and virtual environment activation commands.

## Architecture

- React / TypeScript, Vite, local Inter font, Lucide icons, custom CSS design system.
- FastAPI, Pydantic request validation, SQLAlchemy 2, Alembic, PostgreSQL or SQLite.
- JWT authentication; salted scrypt password hashes; workspace ownership checks on internal requests.
- LangGraph linear workflow: collect source text → call configured model → validate structured document and pricing → persist version. Every step records measured duration, status and summary; failed runs are retriable.
- Pricing is stored in integer cents and summed server-side. A proposal must have all five sections, at least one price line and one milestone before approval.
- Editing a proposal creates a numbered revision with optimistic concurrency protection. Approval precedes publishing; publishing stores an immutable proposal snapshot. Client decisions use a conditional database update to avoid accepting or rejecting twice.
- Uploaded PDF/DOCX/TXT content is parsed and persisted in the database. Requirement documents are private by default; the owner must explicitly share each document before publishing.
- Public share tokens are cryptographically random capabilities. Anyone with the link may view or respond, so share only with the intended recipient.

## Repository map

```
backend/
  dealforge/   config, domain models, auth, API, document parser, proposal services, workflow
  alembic/     database migrations
  tests/       isolated API and workflow tests
frontend/
  src/        typed API, screens, editor, public DealRoom, shared UI and CSS
.github/      CI
Dockerfile
compose.yaml
```

## API overview

Interactive schemas: http://localhost:8000/docs.

| Method | Route | Use |
|---|---|---|
| POST | /api/auth/login | Sign in |
| GET | /api/me | Account and workspace |
| GET/POST | /api/deals | List/create opportunities |
| PUT | /api/deals/{id} | Edit deal |
| GET/POST | /api/deals/{id}/documents | List/upload source files |
| GET | /api/documents/{id} | Download source |
| PATCH | /api/documents/{id}/share?shared=true | Share on publication |
| GET/POST | /api/proposals | List/create blank proposal |
| PUT | /api/proposals/{id} | Save version |
| GET | /api/proposals/{id}/versions | Version history |
| POST | /api/proposals/{id}/approve | Internal approval |
| POST | /api/proposals/{id}/draft | Reopen approved/returned proposal |
| POST | /api/proposals/{id}/publish | Create/update public snapshot |
| POST | /api/deals/{id}/generate | Queue full/section generation |
| GET | /api/workflows | Execution history |
| POST | /api/workflows/{id}/retry | Retry failed execution |
| GET | /api/rooms | Published DealRooms |
| GET/POST | /api/rooms/{id}/messages | Internal replies |
| GET | /api/public/{token} | Read shared snapshot |
| GET | /api/public/{token}/documents/{id} | Download shared document |
| POST | /api/public/{token}/messages | Client question |
| POST | /api/public/{token}/decision | Accept/reject/request changes |
| GET | /api/overview | Record-derived financial and activity reporting |

## Checks

```sh
(cd backend && ../.venv/bin/pytest -q && ../.venv/bin/ruff check dealforge tests)
(cd frontend && npm run lint && npm run typecheck && npm run build)
```

The browser smoke script can be run with Playwright and Chromium installed. Its report is kept in `verification/browser-report.json`. Live model checks must use a configured Gemini key and incur provider usage; do not substitute mocked responses when recording live-provider results.

## Deployment and limitations

Use HTTPS at the reverse proxy, a strong deployment-only JWT secret, an external PostgreSQL backup policy, private model credentials and demo mode off. `DEMO_SEED=false` is the default; the application refuses to seed demo data unless explicitly enabled. Serve a single application instance for this MVP. Long-running workflows use FastAPI background tasks, not a durable distributed queue; an interrupted process can leave queued/running records requiring administrative recovery. A production system should use a durable worker, rate limiting, an identity provider with roles/MFA, expiring/revocable share links, and file malware scanning. OCR, email delivery, e-signature verification and cross-workspace membership are not included. Source documents are capped at 10 MB and the model input is bounded to 100,000 characters. Client acceptance is an application decision record, not a validated electronic signature. Model-generated material requires human review. Live provider verification is reported separately from the deterministic automated test suite.

## Public onboarding and usage limits

The sign-in page supports account creation and creates a private workspace in the same database transaction. Passwords are hashed with scrypt, requests are validated, and email addresses are normalized and unique. Email ownership verification and password reset are not included; add these via an identity provider before commercial production use.

The **Demo login** button creates a new isolated sample workspace (no shared credentials or global demo seed) with seven deals, four proposals, and two sample DealRooms. Sessions and their shared links expire after eight hours. Demo data is fictional; do not enter confidential client information. Expired demo records are not automatically purged in this MVP.

The following environment variables are optional and default to conservative limits:

| Variable | Default |
| --- | --- |
| PUBLIC_REGISTRATION | true |
| PUBLIC_DEMO | true |
| DEMO_SESSION_MINUTES | 480 |
| AI_WORKSPACE_DAILY_LIMIT | 5 |
| AI_DEMO_DAILY_LIMIT | 10 |
| AI_GLOBAL_DAILY_LIMIT | 20 |
| AI_GLOBAL_MONTHLY_LIMIT | 100 |
| AI_MAX_OUTPUT_TOKENS | 4096 |

Every queued generation, section generation, and retry reserves a budget unit in the same transaction as its workflow record. Only a successfully persisted proposal consumes the reservation. Failed or interrupted executions release it against the original UTC period. Requests are bounded by a separate abuse-prevention budget even when generation fails. Limits reset at UTC day/month boundaries. Database-backed, atomic counters remain enforceable across restarts and concurrent requests. Rejected attempts receive HTTP 429. Authentication and public workspace creation are also rate-limited; signup is not email-verified and peers behind shared proxies may share an IP allowance. Uploaded documents have capacity limits to protect the free database. The limits bound requests and output tokens, not provider billing; retain provider-side usage caps and monitoring. Set either public onboarding flag to false to close that entry point.

## Render public demo

The root `render.yaml` defines a Docker web service and PostgreSQL database for a public demo. In Render, create a Blueprint from `kyaswanthneeli-stack/DealForge` and provide `LLM_API_KEY` when prompted. Render generates `JWT_SECRET`; demo seeding stays disabled. The included free PostgreSQL plan expires after 30 days, so use a paid persistent database for a deployment that must retain data beyond the demo period. Free web services can spin down when idle and may respond slowly on the first request.

Temporary demo workspaces are available from the one-click Demo login; sample records are fictional and marked as demo data. Live analytics derive from the persisted records. Do not use real sensitive client information in the demo, and review your assessment's AI-use disclosure requirements.

For optional browser regression coverage after building the frontend:

```sh
pip install playwright
python -m playwright install chromium
python scripts/browser_smoke.py
```

The script starts an isolated SQLite demo, renders the internal screens and client document at 1440, 1280, 768 and 390 pixels, checks for document-level overflow, verifies that autosaved edits survive a reload, and reports browser exceptions.

See [verification/README.md](verification/README.md) and [verification/browser-report.json](verification/browser-report.json) for executed checks and limitations. The source archive also includes a built frontend for quick local inspection and a Git bundle with the actual commit history.

### Commercial proposal generation

Full generation requires a positive saved deal value. The model drafts client-facing content and scope-specific work packages using that value; integer-cent allocation reconciles the price list to the deal value exactly. If the model returns absent or unusable pricing, standard delivery phases receive the allocation. Missing terms receive neutral commercial language; identified drafting commentary is removed. Approving or publishing a zero-value quote is blocked. Section regeneration preserves existing pricing. Manual editing remains subject to approval.

The demo refresh migration expires previous temporary sessions and their share links without deleting records or changing registered workspaces. A new demo login starts with clean sample records and a ten-generation daily workspace limit, subject to the global daily/monthly limits.

### Generation reliability

The configured provider/model is unchanged. A compact positional response with five short business sections, three scope-specific fees and three milestones reduces output size; it is validated and expanded into the persisted schema. Minimal supported reasoning reduces latency. A single workflow has a 27-second processing budget, including queue time, with a 13-second per-attempt cap and up to three automatic attempts for transient transport errors, 503/other transient server responses and malformed JSON or schema. Actual attempt events are recorded; there is no simulated success or fallback document. Authentication and workspace limits remain in effect. External provider capacity, hosting cold starts and database stalls can prevent a successful result within 30 seconds; failure releases the reservation.
