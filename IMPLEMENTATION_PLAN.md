# AI Trip Planner (rebuild): Decisions & Implementation Plan

Companion to `PROJECT_NOTES.md` (how the original worked). This file records the **decisions for the new version** and the **build order**.
Rule for versions: install the latest stable release when a package is first added, then pin a compatible range (`pyproject.toml`) or lock it (`package-lock.json`, committed).

---

## 1. Decisions (final)

| # | Topic | Decision | Why |
|---|---|---|---|
| D1 | Stack | **React + TypeScript (Vite) frontend, Python FastAPI backend** | Python is the main language for AI/ML roles; Pydantic does for Python what Zod does for TS |
| D2 | LLM access | **Own provider layer**: a `LLMProvider` interface with a `GeminiProvider` built on the official `google-genai` SDK | Switching to OpenAI, Anthropic or a bigger paid model means writing one new adapter class and changing `LLM_PROVIDER` / model in `.env`; no route or prompt code changes |
| D3 | Structured output | **Pydantic models are the single source of truth.** The same model is passed to Gemini as the response schema and used to validate the answer | Gemini's schema and the validator can never disagree (the cause of the original's "missing stop id" bug) |
| D4 | Frontend validation | **TS types (and Zod schemas where runtime checks are needed) generated from FastAPI's OpenAPI spec**, never hand-written | Hand-written copies drift. Generated files are re-created with one command, and CI fails if they're stale |
| D5 | Streaming | **Build non-streaming first**, add streaming in phase 7 (SSE over POST, read with `fetch` + reader) | A working end-to-end app sooner; streaming is an add-on, not a rewrite |
| D6 | Partial JSON | **Own brace-depth scanner** that emits complete days, written in Python with tests | Small, explainable, testable |
| D7 | Preferences | **Structured fields** `{description, preferences:{...}}`, validated by Pydantic, turned into prompt text on the server | The server controls and validates the prompt; easy to unit-test |
| D8 | Auth | **No accounts in v1.** Anonymous use with per-IP rate limits and a daily global LLM-call cap. Saved trips are reachable through unguessable share links | Auth isn't the point of this project. The real risk is strangers spending your Gemini quota on a public EC2 server, and rate limits solve that. Optional later: "Sign in with Google" for a "my trips" page |
| D9 | Database | **Postgres on Neon free tier**, SQLAlchemy 2 (async) + `asyncpg` + Alembic migrations | Production-grade, works from EC2, standard Python stack |
| D10 | Styling | Decided at phase 13. Until then the UI is plain, unstyled markup | All logic lives in hooks and `lib/`, so design work never touches it |
| D11 | Testing | `pytest` (backend), Vitest + Testing Library (frontend), a fake LLM provider in tests, plus `smoke` scripts that make real Gemini calls | All 7 bugs in the original appeared only with the real API |
| D12 | Deploy | **AWS EC2** (Ubuntu), nginx serving the built frontend and proxying `/api` to uvicorn under systemd; HTTPS with certbot; GitHub Actions CI | Uses your AWS credit; good DevOps talking point. Set an AWS **budget alert** on day one |
| D13 | Extra features | **Map view**, **weather-aware plans**, then streaming. Strong AI/ML extras: an **evaluation harness** and **LLM call logging** (tokens, latency, validation failures per model) | These are the clearest differences from the original, and the eval and logging work fits AI/ML interviews |

### D2 in detail: the provider layer

```python
class LLMProvider(Protocol):
    async def generate(self, prompt: Prompt, schema: type[T]) -> LLMResult[T]: ...
    def stream(self, prompt: Prompt, schema: type[BaseModel]) -> AsyncIterator[str]: ...
```
- `Prompt` is our own provider-neutral type (system text + user text), so prompts don't depend on Gemini's request format.
- `LLMResult` carries the parsed object plus metadata: model name, input/output tokens, latency. This feeds the call log (D13).
- Every provider maps its own errors to one `LLMError` with a `kind`: `timeout`, `rate_limited`, `auth`, `bad_request`, `upstream`. Routes only ever see `LLMError`.
- `FakeProvider` returns canned data for tests.
- Adding a provider later: `OpenAIProvider`, `AnthropicProvider`, or LiteLLM behind the same interface.

### D3 in detail: two Pydantic layers
1. **Wire model**: what the LLM must produce. Strict and simple, using only JSON Schema features Gemini supports (the original got a 400 for `maxItems`). It is passed to Gemini as the response schema.
2. **App model**: what the API returns. Built from the wire model after cleanup (trim text, drop malformed optional extras, add server-made ids and geocoded coordinates).
- **Ids come from the server, not the LLM.** That removes a whole class of "duplicate/missing id" failures.

### Map view
- **Map:** Leaflet + `react-leaflet` with OpenStreetMap tiles (respect the OSM tile usage policy; switch to a free MapTiler/Stadia key if traffic grows).
- **Coordinates:** the LLM gives a place name and area; the **server geocodes** it. Coordinates written by an LLM are often wrong, so don't trust them.
  - Geocoder: Nominatim (free; maximum 1 request/second, a real User-Agent required), with every result cached in Postgres so each place is looked up once.
  - A stop that can't be geocoded is shown in the list but not on the map.
- **Map UI:** numbered markers per day, a line connecting stops in order, and clicking a stop in the list highlights it on the map.

### Weather-aware plans

| Approach | Pros | Cons |
|---|---|---|
| **A. Fetch weather first, put it in the prompt** | One LLM call; predictable cost; easy to test | Needs trip dates and a geocoded destination before generating |
| **B. Gemini function calling** (`get_weather(city, date)` tool) | A real "agent with tools" talking point | Extra round-trips; harder to stream; the model decides when to call the tool |

- **Plan:** build A first, then add B as an "agent mode" to compare. Weather source: **Open-Meteo** (free, no key).
- Dates within the forecast range use the daily forecast. Later dates use historical climate averages, labelled "typical weather".
- The UI shows a weather badge per day. The prompt tells the model to put indoor stops on rainy days.

### Evaluation harness (AI/ML talking point)
- A fixed set of ~20 test trip requests.
- The script runs them through the real pipeline and scores automatic checks:
  - Valid on first try?
  - Day count matches the request?
  - Stops per day within the pace limits?
  - Share of stops that could be geocoded?
  - Budget total equals the sum of items?
  - Latency and token usage.
- Results are saved as a JSON report. Use it to compare models and prompt versions with numbers, e.g. "prompt v3 raised geocodable stops from 71% to 93%".

---

## 2. Environment

- Conda env **`trip-planner`** (Python 3.13). Activate with `conda activate trip-planner`.
- Backend install (from `backend/`): `pip install -e ".[dev]"`
- Node 24 + npm for the frontend (from `frontend/`): `npm install`
- Secrets live in the repo-root `.env` (copied from `.env.example`). `.env` is git-ignored.

Run in two terminals:
```powershell
# terminal 1
conda activate trip-planner; cd backend; uvicorn app.main:app --reload
# terminal 2
cd frontend; npm run dev        # http://localhost:5173, /api proxied to :8000
```

---

## 3. Build plan

Rules: each phase ends **working and committed** (tests + lint + typecheck pass). A phase starts only when the phases it depends on are done.

```
P0 Setup ─ P1 Schemas ─ P2 Prompts ─ P3 LLM layer ─ P4 Generate API ─┬─ P5 Frontend client + hook ─ P6 Minimal UI ─┐
                                                                     ├─ P8 Refinement ◄──────────────────────────┤
                                                                     └─ P9 Database (trips, share links, call log)│
                                                                              │                                  ▼
                                                                              ├─ P10 Geocoding + map ◄────── P7 Streaming
                                                                              └─ P11 Weather
P12 Hardening + eval harness + CI (after P4–P11) ─ P13 UI design ─ P14 Deploy to EC2 + README
```

### P0: Setup ✅
- Conda env, FastAPI app factory, `pydantic-settings` config (`.env`; the key is a `SecretStr`, never logged), CORS, `GET /api/health` that reports `llm_configured` without exposing the key.
- Vite + React + TS (strict) with a dev proxy to `:8000`, and a Vitest test.
- `.gitignore` (`.env`, caches, `node_modules`), `.env.example`.
- **Backend packages:** fastapi, uvicorn[standard], pydantic, pydantic-settings, google-genai. Dev: pytest, pytest-asyncio, httpx2, ruff.
- **Frontend packages:** react, react-dom. Dev: vite, @vitejs/plugin-react, typescript, @types/react(-dom), vitest, jsdom, @testing-library/react, /dom, /jest-dom.

### P1: Schemas (`backend/app/schemas/`) ✅
- `TripRequest`: `description` 1–2000 chars, plus `preferences`: days 1–14 or null, travelers, budget, pace, interests (enums), optional start date.
- Wire models: `ItineraryDraft`, `DayDraft`, `StopDraft` (with a category enum).
- App models: `Itinerary`, `Day`, `Stop` (with ids; later `lat`/`lng` and weather).
- Tests: valid/invalid cases, malformed extras dropped, limits enforced, and the generated JSON Schema contains every required field.

### P2: Prompt builder (`app/llm/prompts.py`) ✅
- Pure functions `build_generate_prompt(request) -> Prompt` and `build_refine_prompt(itinerary, instruction) -> Prompt`.
- Keep a version tag on every prompt (`PROMPT_VERSION = "v1"`) for logging and evals.
- Tests: each preference appears in the text; "exactly N days" appears only when days are set.

### P3: LLM provider layer (`app/llm/`) ✅ (live smoke test passed; model fallback added after live overload)
- The `LLMProvider` protocol, `GeminiProvider` (google-genai async client, response schema from the wire model, timeout, error mapping, token usage from the response metadata), `FakeProvider`, and `get_provider()` chosen by `LLM_PROVIDER`.
- `scripts/smoke_generate.py` makes **one real call** and validates the result. Phase done only when it passes.

### P4: Generate endpoint ✅
- `POST /api/itineraries/generate`
- Pydantic validates the body and returns 422 automatically; we wrap 422s in a consistent error shape `{error: {code, message}}`.
- No key → 503 `llm_not_configured`.
- `LLMError` → 502 `upstream_error` / 429 `rate_limited` / 504 `upstream_timeout`.
- Invalid output → 502 `invalid_response`, with one automatic retry first, logged.
- Tests use `FakeProvider` via a FastAPI dependency override.

### P5: Frontend API client + request hook ✅
- Generate types from `/openapi.json` (`npm run gen:api`).
- `useTripPlanner` reducer: `idle | loading | streaming | success | error`, plus `isRefining` / `refineError`; the requestId + AbortController race guard; client timeout; error code → message map.
- Fixes from the original: every new request resets `isRefining`; retry keeps the original request object.

### P6: Minimal UI ✅
- A plain form (description + preference inputs), days and stops list, and loading/error/empty states with retry.
- Done when a real trip can be planned in the browser.

### P7: Streaming ✅
- `POST /api/itineraries/stream`: SSE events `chunk {days}`, `done {itinerary}`, `error {code}`.
- The Python brace scanner feeds the `chunk` events.
- Stop the Gemini stream when `request.is_disconnected()`.
- Client reader tolerating `\r\n` and handling the last frame left in the buffer.
- Tests for the scanner and the frame handling. Smoke test for streaming.

### P8: Refinement ✅ (follow-up: refine prompt rewrites more than asked; measure in P12 evals)
- `POST /api/itineraries/refine` `{itinerary, instruction}`. Send the **edited** itinerary the user sees.
- A failed refinement keeps the current plan.
- Optional: refine a single day only (cheaper, faster).

### P9: Database ✅ (Neon ap-southeast-1, so EC2 goes in Singapore; geocode_cache table comes with P10)
- Neon project + `DATABASE_URL`, SQLAlchemy async engine, Alembic.
- Tables:
  - `trips` (id uuid, share_slug, request jsonb, itinerary jsonb, model, prompt_version, created_at)
  - `llm_calls` (id, trip_id, provider, model, prompt_version, tokens_in, tokens_out, latency_ms, status, error_kind, created_at)
  - `geocode_cache` (query, lat, lng, provider, created_at)
- Endpoints: `POST /api/trips` (save), `GET /api/trips/{share_slug}`.
- Tests against a test database or a Neon branch.

### P10: Geocoding + map ✅ (public OSM tiles + Nominatim are fine for a demo; switch to a keyed tile/geocoding provider if traffic grows)
- Server-side geocoding of every stop (cached, rate-limited to 1/s for Nominatim).
- `lat`/`lng` added to the app model.
- Frontend `TripMap` component: markers per day, a route line, and list ↔ map highlighting.

### P11: Weather ✅ (plan -> real forecast -> data-built refine; Gemini function-calling "agent mode" still to do, to compare against)
- Optional start date in preferences. The Open-Meteo client gets forecast or climate data per day; the weather summary goes into the prompt; a badge on each day.
- Then the function-calling "agent mode" as an experiment.

### P12: Hardening, evals, CI ✅
Baseline (gemini-flash-lite-latest, prompt v1, 20 cases): 100% valid on first try, 100% day count and pace,
88.7% of stops geocoded, 8.2 km per day, 0.2 days per trip with a >15 km hop, refine kept 100% of untouched stops.
The eval exposed road trips failing to geocode (Iceland 14%); an unbounded-but-nearby fallback raised it to 69%.
- `slowapi` per-IP limits on LLM endpoints and a daily global cap.
- Request size limits; `max_output_tokens`; logs never contain keys.
- The eval harness script + report.
- GitHub Actions: ruff, pytest, frontend typecheck + tests, and a check that the generated API types are up to date.

### Backend hardening checkpoint — 24 November 2026

The subsequent backend hardening work is implemented and locally verified. See
[`backend/HARDENING.md`](backend/HARDENING.md) for current contracts, verification results,
deployment constraints, recovery instructions, and the required `0003` migration.
The earlier evaluation numbers above are historical; they are not a new evaluation
of the hardened implementation. UI design and actual deployment remain separate work.

> The remaining work is now organised as phases A–G in section 5 below. P13 and P14 are
> kept for reference; their content moved into phases D and E.

### P13: UI design
- Choose the styling system (D10). Tokens, light/dark (follow the OS by default), responsive from 375 px, accessibility (focus ring, labels, `aria-live`, 44 px targets, reduced motion), drag-and-drop stop editing.

### P14: Deploy + README
- EC2 (Ubuntu, t3.small), security group 22 from your IP only plus 80/443, an Elastic IP.
- `vite build` → nginx serves `dist/`; uvicorn under systemd on 127.0.0.1:8000.
- nginx: `proxy_buffering off` on the stream location; HTTPS with certbot.
- README: features, architecture diagram, decisions (from this file), eval results, and an honest history line, e.g. "Built after an earlier collaborative prototype."

---

## 4. Pitfalls checklist (from the original's live bugs)

- [ ] `.env` actually loaded (check `llm_configured` in `/api/health`)
- [ ] Model name only in `.env`
- [ ] Response schema uses only keywords Gemini supports (smoke test)
- [ ] Wire schema = validator (guaranteed by D3)
- [ ] Stream parsing handles `\r\n` and the leftover last frame
- [ ] Every failure path logged server-side (and in `llm_calls`)
- [ ] nginx doesn't buffer the stream
- [ ] LLM call cancelled when the browser disconnects
- [ ] Rate limits on every LLM endpoint before going public
- [ ] Busy flags (`isRefining`) reset on every new request

---

## 5. Roadmap from here (phases A–G)

One phase at a time. Each phase ends with all checks passing, a commit, and a short report.
A phase starts only after the previous one is done, unless noted.

### A. Baseline on the real database
**Goal:** the hardened backend running against Neon, with new evaluation numbers.
- Apply migration `0003` to Neon (`alembic upgrade head`); confirm `/api/ready` is ready.
- Run the live smoke scripts: generate, stream, refine, locate, weather, db.
- Re-run the 20-case evaluation; save it as the post-hardening baseline.
- Use the numbers to pick the default model (main vs fallback order).
**Needs from you:** OK to migrate Neon. **Done when:** all smoke scripts pass and the new report is committed.

### B. GitHub and green CI
**Goal:** the code is on GitHub and CI passes there, before more features land.
- Add the remote, push `main`, fix anything that only fails on Linux/CI (Postgres job included).
- Turn on branch protection for `main` (CI required).
**Needs from you:** a new empty GitHub repo URL. **Done when:** CI is green on GitHub.

### C. Frontend catch-up with the hardened API (still plain UI)
**Goal:** every backend feature is usable in the browser before design work starts.
- Save & share: create the management token and idempotency key in the browser first, store the
  token locally, show the share link; open a shared trip at `/t/<slug>`.
- Manage: revoke link and delete trip (only on the device that saved it).
- Single-day refine (`target_day_id`) and the explicit "change number of days" option.
- Show map statuses (approximate / unresolved / skipped) and "weather unavailable".
- Handle 429 "busy" and readiness errors with clear messages.
**Done when:** each item has a component test and works against the real backend.

### D. UI design (old P13)
**Goal:** an attractive, accessible app; logic in hooks stays untouched.
- Decide with you: styling system, look and feel, layout (proposed: itinerary left, sticky map right).
- Design tokens, light/dark following the OS, responsive from 375 px, focus states, 44 px targets,
  reduced motion; drag-and-drop stop reordering.
**Needs from you:** the three design decisions. **Done when:** existing tests pass and you approve the look.

### E. Deploy to AWS (old P14)
**Goal:** a public HTTPS demo in Singapore (`ap-southeast-1`, same region as Neon).
- AWS budget alert first. EC2 Ubuntu, Elastic IP, security group 22 (your IP) + 80/443.
- Install from `requirements-runtime.lock`, `deploy/` systemd + nginx templates, one worker,
  `ENVIRONMENT=production`, secrets in `/etc/trip-planner.env`, HTTPS with certbot.
- Verify on the server: streaming arrives day by day, cancel works, `/api/ready`, rate limits.
- First backup with `scripts.backup_db`.
**Needs from you:** AWS access (you run the console steps; I prepare every command), a domain or
a free subdomain. **Done when:** the live URL passes the smoke checks.

### F. AI depth (interview material)
**Goal:** measurable AI improvements, each judged by the evaluation harness.
- Prompt v2 aimed at geography (fewer long hops), compared with v1 on the same 20 cases.
- Weather "agent mode" with Gemini function calling, compared with the current data-built loop.
- Optional: a second LLM provider behind the existing interface.
**Done when:** each change has a before/after evaluation report.

### G. Portfolio polish
- README: architecture diagram, decisions, evaluation results, screenshots, live link,
  honest history line ("built after an earlier collaborative prototype").
- A short write-up of the bugs found and fixed with numbers (fallback, geocoding, evals).
