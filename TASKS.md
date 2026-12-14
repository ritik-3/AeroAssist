# Implementation checklist

[x] = implemented in the delivered source (see test report for verification); [ ] = not completed or not verified. This distinguishes implementation from external service validation.

## 1. Foundation
- [x] Inspect the supplied ZIP and adapt its modular RAG design and sparse-vector implementation.
- [x] Remove old duplicate app, unused dependencies/lockfile, legacy metadata, boilerplate README and unrelated files.
- [x] Separate application, RAG, frontend, knowledge base, tests and runtime configuration.
- [x] Add FastAPI REST APIs, request schemas, Swagger and health endpoint.
- [x] Create relational database models, automatic local seed, isolated SQLite and optional MySQL.
- [x] Fix role injection, hash passwords using Argon2, expire signed JWTs, return safe public user fields.
- [x] Enforce booking and conversation ownership, admin authorization, rate limits and input limits.
- [ ] Production migration history (Alembic), email verification, refresh token rotation, distributed deployment hardening.

## 2. Airline simulation
- [x] Fictional airline identity, airport/route inventory and rolling 31-day seed flights.
- [x] Search by origin, destination and date; show prices, availability, schedules and flight status.
- [x] One-passenger booking checkout, explicit confirmation, generated PNR, account booking list.
- [x] Inventory updates and itinerary download.
- [x] Cancellation/refund quotes and backend-calculated fees.
- [x] Same-route rescheduling with fee/fare difference and inventory transfer.
- [x] Expiring, account-bound, versioned and single-use action confirmation.
- [x] Support ticket creation, customer tracking and admin status update.
- [ ] Actual airline, real payment/refund processing, seat-map assignments, international/multi-passenger bookings (out of fictional demo scope).

## 3. RAG and LLM gateway
- [x] 11 original fictional policy documents with consistent business rules.
- [x] TXT/Markdown/CSV/JSON/PDF/DOCX file ingestion with size and extracted-text limits.
- [x] Overlapping chunking, in-process cached index, true local BM25, deterministic dense features, sparse representation and RRF.
- [x] Local alias expansion and lightweight reranking; optional neural embeddings, optional cross-encoder and Qdrant vector retrieval adapters.
- [x] Cite retrieved text and document/section metadata; abstain when offline retrieval has no evidence.
- [x] No-key deterministic demo mode (not an LLM).
- [x] LiteLLM gateway adapter supporting OpenAI, Gemini, Anthropic, Groq, DeepSeek, Mistral, xAI, OpenRouter, Hugging Face, Azure, Bedrock and Ollama.
- [x] Flexible model IDs, example aliases, account catalog discovery where supported, health probe and fallback selection.
- [x] Bounded model tool loop, database flight/booking lookup and knowledge retrieval, read-only or proposal-only operations.
- [x] Persist conversations and messages; use recent history for context; support selected Hindi questions in demo and multilingual cloud prompting.
- [x] SSE API and frontend stream parser; structured cards, sources and error reporting.
- [x] Model usage, latency, error rate and optional reported/estimated cost analytics.
- [x] Optional Redis rate limiter and Langfuse callback configuration.
- [ ] Live inference verification for every provider, neural model download and external Qdrant/Redis/Langfuse service verification (requires credentials/dependencies/services).
- [ ] Comprehensive multilingual evaluation, OCR, background ingestion worker, full semantic cache, large-scale RAG evaluation and LLM-generated query expansion.

## 4. Frontend
- [x] Responsive original airline landing page and SVG artwork; local assets, dark/light theme.
- [x] Flight search/results, checkout, booking management and status pages.
- [x] Login/register and demo account shortcuts.
- [x] Floating AI support entry, full conversation view, history sidebar and prompt suggestions.
- [x] Streaming response parser, expandable citations, flight/booking/action/ticket cards, confirmation dialogs.
- [x] Admin overview, knowledge upload/text entry/view/delete, retrieval inspector.
- [x] Admin provider/model/fallback settings, discovery/probe, retrieval toggles, tickets, conversation metadata and analytics.
- [x] Keyboard-accessible forms and controls, escaped user content and responsive CSS.
- [ ] Browser E2E and visual/accessibility certification in delivery environment (browser navigation blocked).
- [ ] React/Next.js, shadcn/ui, Tailwind and Motion (deliberately replaced by build-free modular HTML/CSS/JS to reduce demo setup and avoid unavailable package installs).

## 5. Packaging and tests
- [x] Cross-platform local setup scripts, dependency manifests, `.env.example`, Dockerfile and Compose configurations.
- [x] GitHub Actions workflow; Python unit/API/integration tests, mocked provider tests, JS tests, and browser acceptance suite.
- [x] Test auth, ownership, registration abuse, action expiry/replay, flight inventory, refund math, reschedule, ticket operations, document ingestion, retrieval and chat history.
- [x] Test model-ID validation, provider discovery/probe access, mocked function calling, SSE output and fallback; test JS escaping and Unicode stream fragmentation.
- [x] Run real Uvicorn HTTP smoke test and 12-case local retrieval benchmark.
- [x] Document test results, limitations, setup, and demo walkthrough.
- [ ] Run browser tests on a normal unrestricted local machine or CI; test actual provider calls and full Docker service deployment.
