# Verification — 29 December 2026

## Executed in this checkout

- Backend integration suite: **6 passed** using an isolated SQLite database. Coverage includes authentication/workspace isolation, deal and document creation, extraction and sharing, proposal validation and version conflicts, approval and publication, public and internal messages, acceptance, request changes, republishing, rejection, analytics, and workflow retry behavior. The successful test-suite model path uses an explicit test provider; live Gemini is recorded separately below.
- Backend Ruff: passed.
- PostgreSQL 16 started with Docker Compose. Alembic applied through revision `c2a89a7230cc` and reported current.
- PostgreSQL persistence/relationship checks: workspace, user, deal, document, proposal, proposal version, room, message, activity, and workflow records committed and read from a new session. Related version/deal join passed; invalid foreign key was rejected; rollback left no row. The named volume preserved deal/proposal/room/message records across a database container restart.
- PostgreSQL API lifecycle: created 3 deals and proposals; edited, priced, approved, published, and opened DealRooms; extracted/shared a requirement document; exercised client message, acceptance, rejection, change request and republish; analytics reflected persisted Won/Lost records (`won_value_cents=325000`, `win_rate=33`). Synthetic verification records remain in the local database.
- Frontend ESLint, TypeScript no-emit, and Vite production build: passed with Vite 7.3.8.
- npm audit: **0 vulnerabilities**.
- Browser smoke: **36** screen/viewport combinations across Overview, Deals, Proposals, DealRooms, Agent Operations, Analytics, Settings, Proposal Studio, and Client DealRoom at widths 1440, 1280, 768, and 390. No page-level horizontal overflow or uncaught browser errors; autosaved proposal edits survived reload. See [browser-report.json](browser-report.json).

The backend suite ran on the available Python 3.11 interpreter. The repository’s container target remains Python 3.12.

## Live Gemini result

The configured key is accepted by the Gemini OpenAI-compatible `/models` endpoint. The requested `gemini-2.5-flash` returned HTTP 404 for this project. Google’s deprecation page says it is no longer available and identifies `gemini-3.5-flash-lite` as its replacement. That replacement returned HTTP 503 twice, including through DealForge’s actual failed-run retry path. A minimal `gemini-3.8-flash` probe timed out after 45 seconds.

Using the currently documented `gemini-helium` model, the real LangGraph proposal workflow **completed** in 44,877 ms. All four steps completed; document extraction returned 127 characters; the result had five sections, three milestones, and five risks. Pricing was empty because the synthetic brief specified a budget cap rather than an explicit quote. The schema/pricing validation step passed. Individual Executive summary regeneration completed in 45,903 ms. A manual $12,000 price edit passed validation, then approval, publication, DealRoom open, client message, and acceptance all passed.

See [live-provider-report.json](live-provider-report.json) for sanitized statuses and timings. No credentials or proposal text are recorded. The local and example config now use `gemini-helium`, the tested model.

## Remaining limitations

Gemini 2.5 is unavailable for this project; the verified working model is `gemini-helium`. Deployment health remains unverified because no hosting destination is configured or authorized. Workflows use in-process FastAPI background tasks rather than a durable queue. Share links are bearer capabilities without expiry/revocation. OCR, malware scanning, email delivery, verified e-signature, and cross-workspace membership are not implemented. Client acceptance records an application decision and is not a verified electronic signature. Model-generated text needs human review.
