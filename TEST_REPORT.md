# Test report

Verification date: 14 December 2026. Tests ran against a new temporary SQLite database and seeded fictional policies, not a real booking system. No user credentials or real provider API keys were used.

| Check | Result | Notes |
|---|---|---|
| Python syntax compilation | PASS | `python -m compileall -q app` |
| Python backend/RAG/provider tests | **55 passed** | `pytest -q -m 'not browser'`; 4 browser cases deselected |
| JavaScript tests | **5 passed** | Node test runner: escaping, currency formatting, UTF-8/SSE fragmentation and truncation |
| Frontend module syntax | PASS | `node --check frontend/app.js` and `frontend/utils.mjs` |
| Real HTTP smoke test | PASS | Uvicorn process with isolated SQLite: health, login, sample booking and streamed policy response |
| RAG retrieval benchmark | **12/12 hit@1, 12/12 recall@3** | Small hand-authored policy query set; rankings and timings in `RAG_EVALUATION.json` |
| Compose and CI YAML parsing | PASS | YAML syntax only, not actual deployment |
| Playwright browser tests | **4 blocked** | Chromium launched but navigation to local HTTP app returned `net::ERR_BLOCKED_BY_ADMINISTRATOR` in this environment. Browser UI behavior and visual layout are therefore not certified. Tests remain included for local/CI execution. |
| Cloud/local LLM provider adapters | MOCKED PASS / LIVE NOT RUN | Tested tool calls, streaming and fallback with simulated provider responses; no keys or LiteLLM installation available for live inference |
| MySQL, Qdrant, neural models, Redis, Langfuse | NOT RUN | Optional services/dependencies unavailable. Implementation included, requires local validation. |
| Docker build and runtime | NOT RUN | Docker executable unavailable |

**60 automated tests passed** (55 Python + 5 JavaScript). Four additional browser acceptance tests could not execute their workflows due to the browser restriction. This is not a claim of complete production verification.

## Coverage highlights

- Authentication, invalid credentials/token handling, safe public user response and rejection of public registration role injection.
- RBAC on admin endpoints; booking, itinerary, conversation and action ownership isolation.
- Flight search, seeded booking, status, explicit checkout and inventory mutation.
- Cancellation math, quote expiry, replay prevention, stale quote rejection, rescheduling route/fee/inventory, support ticket access and updates.
- File ingestion (including generated PDF and DOCX), upload size and type restrictions, document deletion and reindexing, chunk overlap, deterministic dense vectors and rank fusion.
- Chat citations, stored history, follow-up dates, selected Hindi queries, unknown-topic behavior, cancellation/ticket proposals and no unauthorized tool writes.
- Model selection validation, mocked provider catalog and tool-calling response, fallback on provider failure, probe restrictions and metrics.
- Real HTTP and SSE parser tests. Frontend browser tests cover homepage/search/checkout/download/cancel, chat/source/history/tickets, admin knowledge/model settings/RBAC, mobile layout and theme. Those browser flows were not completed in the delivery environment.

## Runtime used for executed tests

Python 3.13.5; FastAPI 0.128.2; SQLAlchemy 2.0.50; Uvicorn 0.48.0; PyJWT 2.13.0; Pydantic 2.13.5; Node.js 22.16.0. Dependency manifests specify compatible ranges, not a fully locked dependency graph. The Docker image targets Python 3.12; that container build was not run.

## Reproduce

```bash
pip install -r requirements-test.txt
python -m compileall -q app
pytest -q -m 'not browser'
node --test tests/test_frontend.mjs
npm run check
python scripts/evaluate.py
python -m playwright install chromium
pytest -q -m browser
```

Use `python scripts/smoke.py` against a running demo server. Browser tests use a temporary local Uvicorn server and fail visibly if Chromium or browser navigation is unavailable. A successful demo does not validate actual provider costs, multilingual accuracy, latency under load or airline production requirements.
