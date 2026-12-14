# AeroAssist AI

A self-contained full-stack airline booking and customer-support demo adapted from the uploaded FastAPI RAG backend. AeroAir, its flight records, fares, policies, bookings and refunds are fictional. There is no connection to an airline, a payment gateway or a live flight tracker.

## Start the demo

Requirements: Python 3.12 or 3.13 and internet access for installing Python dependencies. Node.js is only needed for JavaScript tests; the frontend needs no npm dependencies or build step. No API key, GPU, Docker, MySQL or Qdrant is required in the default mode.

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Alternatively run `run.ps1` from the project directory (subject to your local PowerShell execution policy).

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Or `bash run.sh`. Open **http://localhost:8000** in a browser. API documentation: **http://localhost:8000/docs**. The server automatically creates `data/aeroassist.db`, seed users, 31 days of domestic sample flights, one demo booking and 11 policy documents. The database is persistent across restarts. The demo JWT secret changes on restart unless configured. Sign in again if necessary.

### Docker (optional)

With Docker Compose v2.24 or newer:

```bash
docker compose up --build
```

The server is bound to the local machine. `docker compose down` stops it; named volumes persist. The full optional MySQL/Qdrant/Redis profile is described below. Docker was not available in the delivery environment, so Compose is supplied but not runtime-certified.

## Demo accounts

Use the quick sign-in buttons at `/login`, or enter the following public demo credentials. Do not reuse these accounts or credentials in a real deployment.

| Account | Email | Password |
|---|---|---|
| Traveler | `traveler@aero.test` | `Travel123!` |
| Administrator | `admin@aero.test` | `Admin123!` |

Seeded booking reference: **AX7B92**. It is associated with the demo traveler only. Its flight is dated three days from initial seeding. Repeated demo sessions share that account's data, so create a new booking or new account when you need an untouched record.

## Demo walkthrough

1. On the homepage, choose Delhi (DEL) to Mumbai (BOM) and a departure date in the next 31 days. Search, select a flight, sign in as Demo traveler, enter a passenger name and explicitly confirm the fictional booking.
2. Open My bookings. Download a simulated text itinerary; use Change flight or Cancel / refund to get a quote. Confirm only after reviewing it. The database updates the booking and inventory. No funds move.
3. Open AI support. Try: `What is the Economy baggage allowance?`, `Find flights from Delhi to Mumbai tomorrow`, `Check my booking PNR AX7B92`, `What about 2026-12-25?` (replace with a date in the current demo window), `What is the cancellation and refund policy?`, `Cancel my booking PNR AX7B92`, `Connect me to a human agent`, or `कितना सामान ले जा सकते हैं?`.
4. Click a cited source to expand the retrieved policy. Flight and booking cards are generated from the database, not invented by the LLM. A cancellation quote does not cancel anything until the customer confirms it. Support tickets are stored in the local queue.
5. Sign out and sign in as Demo admin. Inspect the knowledge base, upload a policy, test retrieval, configure models, inspect conversation metadata, resolve a support ticket and view usage analytics. Admins do not receive a general-purpose endpoint for other users' private transcripts.

## Features and architecture

```text
Browser: responsive HTML/CSS + modular JavaScript (same origin)
        | REST + Server-Sent Events
FastAPI application
        |-- JWT access tokens / Argon2 passwords / role checks
        |-- Airline services: search, booking, status, quote, confirmation, tickets
        |-- Chat: persisted conversations, deterministic demo agent or LiteLLM tool loop
        |-- RAG: extraction, chunking, aliases, BM25, dense features, RRF, reranking
        |-- Admin: document CRUD, retrieval inspector, provider routing, analytics
        |
SQLite (default) or MySQL       Optional Qdrant / neural embeddings / cross-encoder
                                Optional Redis rate limiting / Langfuse tracing
```

The uploaded backend's hashed sparse representation and modular hybrid retrieval design are retained/adapted. The original application routers, authentication, dependency lock, and static provider adapters are replaced rather than shipped as a second conflicting app. Original README/architecture boilerplate and unrelated metadata are omitted; the uploaded archive contained no standalone license file. Verify you have the necessary redistribution rights for any reused code.

### Offline mode vs AI mode

- **Offline `demo`**: deterministic intent routing and extractive responses from real policy retrieval. BM25 + normalized hashed word/character features; reciprocal rank fusion and lightweight reranking. It is not a local neural LLM. SSE delivers the response progressively; no model tokens are billed. Hindi aliases and selected Hindi responses are supported, not comprehensive translation.
- **Cloud/local LLM**: optional LiteLLM gateway, bounded tool-calling loop, persistent history, streamed final answer when the provider supports it, configurable fallback, source citations, and usage/latency metrics. Only read-only tools or action proposals are exposed to the model; explicit API confirmation enforces booking mutations. The LLM may still make mistakes, so backend records and action cards are authoritative. Cloud requests can transmit user chat text and selected policy/booking evidence; do not enter sensitive data.
- Neural embeddings and cross-encoder reranking are optional. Qdrant can store/search versioned dense and sparse vectors. The default hash index is deliberately small and CPU-only. Qdrant sparse vectors use the original hashed log-TF approach; the local search path uses true BM25. Query expansion in the default path uses aliases, not an LLM-generated multi-query algorithm.

## Configure real LLM providers

1. Stop the demo, install the optional gateway dependencies in the same environment: `pip install -r requirements-providers.txt` (or `requirements-ai.txt` for local neural embedding/reranking models as well).
2. Copy `.env.example` to `.env` and enter the relevant API key. Keep keys out of the browser, source control, screenshots and logs. Restart the server.
3. Sign in as admin, open `/admin/models`, choose a provider, click **Discover available models** where supported or type the exact account-visible model/deployment ID. Click **Test connection** (may incur a small charge), then **Save configuration**. Set fallback to `demo` or a second configured `provider/model` if desired. Probe tests connectivity only; select a tool-capable model and run a real chat to verify compatibility.

| Provider prefix | Credential/configuration | Model selection |
|---|---|---|
| `openai/` | `OPENAI_API_KEY` | Account catalog; e.g. `gpt-sol-latest` if offered |
| `gemini/` | `GEMINI_API_KEY` | Account catalog; e.g. `gemini-flash-latest` |
| `anthropic/` | `ANTHROPIC_API_KEY` | Account catalog; e.g. `claude-sonnet-latest` if offered |
| `groq/` | `GROQ_API_KEY` | Account catalog |
| `deepseek/` | `DEEPSEEK_API_KEY` | Account catalog |
| `mistral/` | `MISTRAL_API_KEY` | Account catalog |
| `xai/` | `XAI_API_KEY` | Account catalog |
| `openrouter/` | `OPENROUTER_API_KEY` | Account catalog; use full vendor/model ID |
| `huggingface/` | `HUGGINGFACE_API_KEY` | Enter a supported hosted model ID |
| `azure/` | Azure key, base URL, API version | Enter deployment name |
| `bedrock/` | AWS credential chain and region | Enter model or inference-profile ID |
| `ollama_chat/` | `OLLAMA_API_BASE` | Installed model list; run Ollama separately |

Provider names, aliases and account catalogs can change. The UI allows any valid model ID under a supported prefix so a newer compatible model does not require code changes. Suggested IDs are examples, not guaranteed to exist on your account or installed SDK. Discovery retrieves the first catalog page; a listed ID is not necessarily a chat/tool-capable model. Latest model documentation was consulted during implementation (14 Dec 2026): https://docs.litellm.ai/docs/providers/ and https://docs.litellm.ai/docs/model_latest_aliases . No live provider credentials were available in the delivery environment. Provider integration logic was tested with mocked responses, not real inference. Metrics report provider-reported tokens and SDK-reported/estimated USD costs where available; missing usage/pricing is not a reliable billing total.

### Optional advanced infrastructure

Local installation: install `requirements-ai.txt`. To use neural dense vectors, set `EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2` or a supported Sentence Transformers model. Alternatively set `EMBEDDING_MODEL=openai/text-embedding-3-small` or a compatible `gemini/...` embedding ID with credentials. Set `RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2` for neural reranking. These downloads may be large. Set `QDRANT_URL` and optional `QDRANT_API_KEY`, and `REDIS_URL` for a shared rate limiter. The application caches its corpus index in process and builds new versioned Qdrant snapshots after changes. Old snapshots are not used by the current index; manually clean obsolete snapshots if needed. Do not upload private passenger data into the shared knowledge base.

Docker with optional services:

```bash
# Optional: set .env with provider credentials, models and custom MySQL passwords.
docker compose -f compose.yml -f compose.full.yml up --build
```

The full target installs the heavy neural dependencies. MySQL/Qdrant/Redis are not published to the host. To use local Ollama from the container, set `OLLAMA_API_BASE=http://host.docker.internal:11434`. For Langfuse, set `ENABLE_LANGFUSE=true` and relevant credentials/host only if you consent to external prompt/response tracing and your LiteLLM version supports the callback. Langfuse is not bundled as a separate server.

## Testing and evaluation

```bash
pip install -r requirements-test.txt
pytest -q -m 'not browser'
node --test tests/test_frontend.mjs
npm run check
python scripts/evaluate.py
# Browser E2E (normal desktop/CI environment):
python -m playwright install chromium
pytest -q -m browser
# With server running in demo mode, separately:
python scripts/smoke.py
```

All automated Python tests use isolated temporary databases, not the configured application database. Browser tests spawn their own Uvicorn instance. See `TEST_REPORT.md` for executed results and explicit blockers. `RAG_EVALUATION.json` contains the actual 12-case run and rankings; it is a small synthetic benchmark, not a production evaluation. GitHub Actions workflow runs backend, JS and browser tests.

## Project layout

```text
AeroAssist/
  app/                      FastAPI API, schemas, auth, booking, agent, provider gateway
    rag/                    Hybrid indexing/retrieval and file extraction
  frontend/                 Responsive customer and admin interface, styles, illustrations
  knowledge_base/           Fictional airline policy documents
  tests/                    Backend, retrieval, mocked-provider, JS and browser tests
  scripts/                  Smoke test and retrieval benchmark
  .github/workflows/ci.yml   CI workflow
  .env.example              Server-side configuration template
  Dockerfile / compose*.yml  Demo and optional infrastructure
  README.md                 Setup and demo instructions
  TASKS.md                   Implementation checklist
  TEST_REPORT.md             Verification report and limitations
  RAG_EVALUATION.json        Recorded retrieval evaluation
```

## Security and scope

This is a local portfolio demo, not a production airline or financial system. Public demo accounts are intentionally enabled by default; never expose them on the internet or attach valuable provider credentials to a publicly accessible demo. `DEMO_MODE=false` requires a fresh database without demo accounts, `JWT_SECRET` with at least 32 characters, and initial `ADMIN_EMAIL`/`ADMIN_PASSWORD` (minimum 12 characters). It still uses fictional flight data. For a public application, add managed identity/email verification, TLS, secret management, migration tooling, auditing, payment/airline integrations and proper compliance and abuse controls. The app currently creates tables on startup; there is no Alembic migration history. Use a fresh demo database for schema changes. The flight simulation uses calendar dates, not exact departure-time restrictions, and offers one passenger/one-way Economy domestic bookings only. No OCR for scanned PDFs, no actual seat assignment, no real payments or real agent contact, no international booking. Browser sessions use sessionStorage access tokens with one-hour expiry and sign-in renewal; no refresh-token workflow. Uploaded files are limited and text-extracted, but public deployment would need malware scanning, stronger upload isolation, and background ingestion for scale. See the task list for deferred features.
