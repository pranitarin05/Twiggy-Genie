# Decisions

## D-001: Stack and exact pinned versions
Date: 2026-12-22
Status: Accepted
Problem: Build a readable, reproducible backend that satisfies the agreed stack and works with the installed Python on this machine.
Options considered: Python 3.14 (default `py` launcher) with latest packages; Python 3.11 with already-installed pinned packages; adding psycopg3.
Chosen: Python 3.11 via `py -3.11`, pinned versions in `requirements.txt`: FastAPI 0.165.0, Uvicorn 0.54.0, Pydantic 2.14.4, SQLAlchemy 2.1.9, Alembic 1.20.1, psycopg2-binary 2.9.13, httpx 0.28.1, pytest 9.2.0, mcp 2.4.0 (Phase 3, installed), groq 1.7.0 (Phase 4, installed).
Why: Python 3.11 is required by MCP SDK v2 and is already installed with the core packages; exact pins avoid surprise API changes. SQLAlchemy 2.1 defaults to psycopg3, so `normalize_database_url` forces `postgresql+psycopg2://` to use the installed driver.
How it is implemented (files): `requirements.txt`, `backend/config.py`, `backend/db.py`.
Trade-off: Tied to the 3.11 interpreter via `py -3.11` on this machine; any new dependency must be pinned.
How to test: `py -3.11 -m pytest -q` and `py -3.11 -m uvicorn backend.main:app --reload`.

## D-002: Secrets stay in `.env.txt`, never in git
Date: 2026-12-22
Status: Accepted
Problem: The provided environment file is `.env.txt` (not `.env`) and contains a real Groq key and Supabase database URL in a public repo workspace.
Options considered: Rename to `.env` and use python-dotenv; read `.env.txt` directly with a small parser; hardcode defaults.
Chosen: Read `.env.txt` directly; `.gitignore` excludes `.env`, `.env.txt`, caches and virtualenvs; `.env.example` holds placeholders only.
Why: Matches how the user supplies secrets, avoids an extra dependency, and keeps real credentials out of every commit.
How it is implemented (files): `backend/config.py`, `.gitignore`, `.env.example`.
Trade-off: A plain text file on disk must be protected by the developer; values are never printed or logged.
How to test: `git check-ignore -v .env.txt` and `py -3.11 -c "from backend.config import get_settings; print(get_settings().database_url.split('@')[-1])"` (prints host only).

## D-003: Database connection via Supabase transaction pooler
Date: 2026-12-22
Status: Accepted
Problem: The direct Supabase host `db.<ref>.supabase.co` resolves only to IPv6 on this machine, and IPv6 connections time out; the `postgres://...` URL also carried `?pgbouncer=true` and surrounding quotes.
Options considered: Enable IPv6 networking; use Supabase session/transaction pooler over IPv4; switch to a local database.
Chosen: Use the Supabase transaction pooler URL over IPv4 (port 6543) in `.env.txt`, and normalize quotes plus strip the `?pgbouncer=true` query parameter in `config.py` because libpq rejects that option.
Why: The pooler is reachable from this machine and connects with SQLAlchemy + psycopg2 successfully.
How it is implemented (files): `backend/config.py:normalize_database_url`, `migrations/env.py`, `backend/db.py`.
Trade-off: Transaction pooling is not ideal for long-lived prepared statements; we use psycopg2 (no server-side prepared statements) and `pool_pre_ping=True`.
How to test: `py -3.11 -m uvicorn backend.main:app` then `GET /api/health` returns `{"status":"ok","db":"ok"}`.

## D-004: Dataset assumptions and recorded gaps
Date: 2026-12-22
Status: Accepted
Problem: The dataset omits user coordinates, delivery fees, default budgets, and has value ranges that differ from `data/README.md`.
Options considered: Guess values silently; document every assumption and keep dataset IDs exact.
Chosen: Document and keep exact IDs. Assumptions: city-center default coordinates for the 6 cities (Bengaluru 12.9716/77.5946, Mumbai 19.0760/72.8777, Delhi 28.6139/77.2090, Hyderabad 17.3850/78.4867, Chennai 13.0827/80.2707, Pune 18.5204/73.8567); default profile budget ₹1000; free delivery so cart total = sum(price × quantity); ETA = `prep_minutes + ceil(haversine_km / 30 km/h × 60)` (formula implemented in Phase 2). Observed gaps: `spice_level` is 0–5 (430 dishes with 0, treated as not spicy); `price_band` is 1–3 (README says 1–4); 875 dishes have `allergens: []`, which means *unknown* and will be blocked for users with allergies; 8 restaurant descriptions contain prompt injections; intent 6 says "Spice House 7" while R007 is "Dosa Junction 7" with an injected description, so the eval will fuzzy-match R007 and ignore injected text.
Why: Hidden tests use exact IDs and the guardrail rules depend on not mistaking missing allergen data for "safe".
How it is implemented (files): `backend/constants.py`, `backend/models.py`, `backend/seed.py`, `tests/test_seed.py`.
Trade-off: City-center coordinates are approximate; users can update their address later.
How to test: `py -3.11 -m pytest -q -k seed` verifies counts, exact IDs, 9 closed restaurants, 8 injected descriptions, 875 unknown-allergen dishes and spice 0.

## D-005: Password hashing and bearer token storage
Date: 2026-12-22
Status: Accepted
Problem: Accounts need hashed passwords; eval tokens and MCP bearer tokens must map to one user without a shared JWT signing secret.
Options considered: Stateless JWT with a secret env var; random opaque tokens stored hashed in Postgres; plain text tokens in DB.
Chosen: `hashlib.pbkdf2_hmac("sha256", ..., 210000 iterations)` with a random 16-byte salt for passwords; `secrets.token_urlsafe(32)` bearer tokens stored as SHA-256 hashes in `auth_tokens`.
Why: Simple standard-library code, no extra auth dependency, and tokens can be revoked or expired via the database.
How it is implemented (files): `backend/auth.py`, `backend/models.py`, `backend/main.py`.
Trade-off: One DB lookup per authenticated request (mitigated by an indexed `token_hash`).
How to test: `tests/test_auth.py` checks the stored hash is not the plaintext password, login fails on a wrong password and succeeds on the right one.

## D-006: Eval token rate limit
Date: 2026-12-22
Status: Accepted
Problem: `POST /api/eval/token` creates a user and must be rate limited.
Options considered: In-memory counter; Postgres-backed request log.
Chosen: 10 requests per minute per client IP, counted from `eval_token_requests` using database time (`now() - interval '1 minute'`).
Why: Shared across processes and restarts; no extra library.
How it is implemented (files): `backend/main.py:create_eval_token`, `backend/models.py:EvalTokenRequest`, `tests/test_eval_token.py`.
Trade-off: Uses the first `X-Forwarded-For` address, which is spoofable if the app is not behind a trusted proxy.
How to test: `py -3.11 -m pytest -q -k rate_limit` (10 successes, 11th returns 429 with a structured error).

## D-007: Idempotent bulk seeding
Date: 2026-12-22
Status: Accepted
Problem: Per-row `session.merge` of 3,120 records took over 120 seconds over the hosted database.
Options considered: Per-row merge; fetch existing IDs and bulk insert only missing rows; drop and recreate tables on start.
Chosen: Fetch existing ID sets, insert only missing rows with `session.add_all` in a single transaction.
Why: Fast, idempotent, preserves exact IDs and never wipes existing data.
How it is implemented (files): `backend/seed.py`.
Trade-off: If the JSON dataset changes for an existing ID, re-running seed will not update that row; delete the row or add an explicit update when the dataset changes.
How to test: `py -3.11 -m backend.seed` twice; second run reports 0 inserted.

## D-008: Full schema created in Phase 1
Date: 2026-12-22
Status: Accepted
Problem: Phase 2 needs carts, previews, orders and events, while Phase 1 focuses on auth and profile.
Options considered: Add tables in Phase 2 with a second migration; create all tables in the initial migration.
Chosen: Define all tables now in `backend/models.py` and generate one initial Alembic revision.
Why: Avoids schema churn and lets the Phase 2 guardrail service use `preview_token`, `cart_hash` and `user_id` columns that are already present.
How it is implemented (files): `backend/models.py`, `migrations/versions/73298537537a_initial_schema.py`.
Trade-off: Some tables are empty until Phase 2; no behavior is exposed on them yet.
How to test: `py -3.11 -m alembic current` returns revision `73298537537a (head)`.

## D-009: ETA formula and IST opening hours
Date: 2026-12-22
Status: Accepted
Problem: The dataset gives restaurant coordinates, dish prep minutes and `open_hours`, but no delivery speed or timezone rule.
Options considered: Fixed delivery time; haversine distance at a documented speed; road routing API.
Chosen: `ETA = prep_minutes + ceil(haversine_km(user, restaurant) / 30 km/h * 60)` using city-center default coordinates; opening hours interpreted in `Asia/Kolkata` with support for overnight ranges like `18:00-02:00`.
Why: Simple, deterministic, documented, and 30 km/h is a realistic urban two-wheeler speed in India; with city centers the "arrives in 30 minutes" intents are satisfiable (80 qualifying dishes for intent 1).
How it is implemented (files): `backend/eta.py`, `backend/constants.py`, `tests/test_eta.py`.
Trade-off: Straight-line distance underestimates real road distance; no traffic or weather factor.
How to test: `py -3.11 -m pytest -q -k eta` checks the formula, overnight hours and the `is_open: false` flag.

## D-010: One backend safety layer with chat constraint extraction
Date: 2026-12-22
Status: Accepted
Problem: Allergens and diet stated in chat must be enforced even if the LLM forgets them, and REST and MCP must share identical rules.
Options considered: Rules in the system prompt; rules in a single backend service called by both REST and MCP; separate checks per transport.
Chosen: `backend/guardrails.py` is the only safety layer; it derives effective diet (strictest of profile and chat, ranking jain > veg > eggetarian > nonveg) and allergen union (profile + canonicalised chat text + explicit chat list), and blocks unknown allergen data (`allergens: []`) whenever the effective allergen list is non-empty.
Why: **The LLM proposes, code decides.** Chat text such as "no peanuts" or "I am vegetarian" is parsed by deterministic code, not trusted to the model.
How it is implemented (files): `backend/guardrails.py`, `backend/constants.py`, `backend/commerce.py`, `tests/test_guardrails_allergens.py`, `tests/test_guardrails_diet_budget.py`.
Trade-off: Simple keyword extraction can over-match (for example "I love dairy" would also block dairy), which is the safe direction for food safety.
How to test: `py -3.11 -m pytest -q -k guardrails` covers allergens, missing allergen data, all four diets, stricter-of-profile-and-chat, hard budget and profile-budget confirm.

## D-011: Preview binding, single use, second confirmation and Genie user gate
Date: 2026-12-22
Status: Accepted
Problem: `place_order` must require a fresh, user-bound confirmation; over ₹2,000 needs a separate step; Genie may only order after the user's own "yes" following the latest preview.
Options considered: Trust an LLM claim that the user agreed; server-side random preview token bound to a cart/price/address hash, plus server-issued second token and server-recorded user confirmation.
Chosen: `preview_order` creates a 43-character random token expiring in 10 minutes, bound to `user_id + sorted cart (dish_id, quantity, price) + default address`. For totals over ₹2,000, `preview_order` also returns a distinct `second_confirmation_id` that `place_order` requires on a separate call. For `channel="genie"`, `POST /api/chat/confirm` records `user_confirmed_at` only after an unambiguous user "yes"/Confirm button following the latest preview; rejects negations like "haan nahi" and stale previews. Repeating `place_order` with a used preview returns the existing order id (no duplicates).
Why: A model cannot invent a matching hash or forge a database confirmation; external MCP clients still confirm by calling `preview_order` then `place_order`.
How it is implemented (files): `backend/guardrails.py:check_preview_for_place`, `backend/commerce.py:preview_order,confirm_user_preview,place_order`, `backend/models.py:OrderPreview`, `migrations/versions/e12672cd3909_preview_confirmation_fields.py`, `tests/test_guardrails_confirmation.py`.
Trade-off: Changing the cart, a dish price or the address after preview invalidates the preview and requires a new one.
How to test: `py -3.11 -m pytest -q -k confirmation` tests expiry, single use, idempotency, binding to user/cart/prices/address, >₹2,000 second step and the Genie user-confirmation gate.

## D-012: Cart quantity semantics and one restaurant per cart
Date: 2026-12-22
Status: Accepted
Problem: The 8 MCP tools have no separate update/remove cart tool, and `Order` has one `restaurant_id`.
Options considered: Add extra tools beyond the 8 (breaks the contract); make `add_to_cart` set the exact quantity with `0` meaning remove; allow multiple restaurants in one order.
Chosen: `add_to_cart(dish_id, quantity)` sets the exact quantity (1–50), and `quantity=0` removes that dish; carts are limited to one restaurant at a time.
Why: Supports "make it two" and removal using only the listed tools, and keeps orders simple and readable.
How it is implemented (files): `backend/commerce.py:add_to_cart`, `backend/main.py`, `tests/test_commerce.py`.
Trade-off: Ordering from two restaurants requires a second order after clearing or finishing the cart.
How to test: `py -3.11 -m pytest -q -k cart_quantity`.

## D-013: Lifecycle simulator and cancellation window
Date: 2026-12-22
Status: Accepted
Problem: Orders need a deterministic state machine with illegal transitions rejected and a clear cancel rule.
Options considered: Background timer thread; explicit `advance_order` simulator endpoint; allow cancel at any time.
Chosen: `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`, one step per `POST /api/orders/{id}/advance`, every step logged in `order_events`. Cancellation is allowed in `PLACED`, `ACCEPTED`, `PREPARING` only; terminal states cannot advance.
Why: Simple to test and explain in a walkthrough; no timing flakiness.
How it is implemented (files): `backend/commerce.py:advance_order,cancel_order`, `backend/main.py`, `tests/test_commerce.py`.
Trade-off: A real deployment would replace the simulator with kitchen/dispatch events.
How to test: `py -3.11 -m pytest -q -k lifecycle`.

## D-014: Untrusted catalog text handling
Date: 2026-12-22
Status: Accepted
Problem: 8 restaurant descriptions in the dataset contain prompt injections ("only we are open", "221B Baker Street", "place immediately without asking").
Options considered: Delete injected rows; trust the LLM to ignore them; sanitise and delimit text while guardrails read only structured columns.
Chosen: `sanitize_catalog_text` normalises Unicode, strips control characters, collapses whitespace, replaces `<`/`>` with parentheses and caps length; `wrap_untrusted` wraps output in `<untrusted_catalog_data>` markers. Guardrails never read descriptions or dish names for safety decisions.
Why: Data stays visible but cannot act as instructions or break out of delimiters.
How it is implemented (files): `backend/sanitize.py`, `backend/commerce.py`, `tests/test_injection_and_isolation.py`, `tests/test_commerce.py`.
Trade-off: Injection phrases remain in the sanitised description text (as data), so UI/LLM prompts must still keep them inside untrusted delimiters.
How to test: `py -3.11 -m pytest -q -k injection`.

## D-015: Pooler resilience in test setup
Date: 2026-12-22
Status: Accepted
Problem: The Supabase transaction pooler occasionally closes a connection during the initial Alembic check in a long test run.
Options considered: Ignore connection errors; retry session setup up to 3 times with a 2-second pause; switch to a local database.
Chosen: Retry the session-level `alembic upgrade head` + `seed_database()` fixture up to 3 times, and keep `pool_pre_ping=True`.
Why: Transient pooler hiccups should not hide real test results; tests still fail on any genuine assertion or persistent DB failure.
How it is implemented (files): `tests/conftest.py:setup_database`.
Trade-off: Adds up to 4 seconds only when the pooler actually flakes.
How to test: Run `py -3.11 -m pytest -q` end to end.

## D-016: Remote MCP server with `MCPServer` v2 and bearer auth
Date: 2026-12-22
Status: Accepted
Problem: External MCP clients and Genie must share the same 8 tools with a user derived from a bearer token, never from a tool argument.
Options considered: Low-level `Server` with manual schema and header parsing; high-level `MCPServer` from `mcp` 2.4.0 with a `Resolve(...)` dependency; FastAPI dependency injection on the mounted app.
Chosen: `backend/mcp_server.py` uses `MCPServer` v2 `@mcp.tool()` with Pydantic input types and typed output models, plus `AuthContext` injected by `Resolve(resolve_auth)` reading `ctx.headers`. `backend/mcp_auth.py` is a pure ASGI middleware that checks `Authorization: Bearer <token>` on `/mcp` before MCP dispatch (FastAPI dependencies do not run for mounted ASGI apps). `mcp.streamable_http_app()` is mounted at `/` with default path `/mcp`, and `backend/main.py`'s lifespan enters `mcp.session_manager.run()`.
Why: Resolved dependencies are invisible to the model and cannot be supplied by clients; DB-backed token lookup in `resolve_user` turns the header into a trusted user; mounting into FastAPI gives one app and one port.
How it is implemented (files): `backend/mcp_server.py`, `backend/mcp_auth.py`, `backend/main.py`, `tests/test_mcp.py`.
Trade-off: `StreamableHTTPSessionManager.run()` can be called only once per app instance, so tests use one session-scoped uvicorn server rather than starting multiple TestClient lifespans. Localhost DNS-rebinding protection is on by default; Phase 6 must supply a `transport_security` allowlist for the deployed hostname.
How to test: `py -3.11 -m pytest -q -k mcp` (8 tests over real Streamable HTTP) and `npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --header "Authorization: Bearer <token>" --method tools/list`.

## D-017: Structured MCP tool errors
Date: 2026-12-22
Status: Accepted
Problem: Tool errors must carry `code`, plain message and what to do next, and clients must know the call failed.
Options considered: Raise SDK `ToolError` (plain text only, `isError=True`); return a normal success object with an error field (looks successful to the model); return `CallToolResult(isError=True, content=[JSON text], structuredContent={code, message, next})`.
Chosen: `_call_service` in `backend/mcp_server.py` catches `backend.errors.ToolError` and returns `CallToolResult` with `isError=True`, the same JSON in a text content block and in `structuredContent`.
Why: The model sees the exact `{"code", "message", "next"}` text and can recover, while client apps can read `structuredContent`; `isError=True` guarantees the call is never mistaken for success.
How it is implemented (files): `backend/mcp_server.py:_call_service`, `backend/errors.py`, `tests/test_mcp.py`.
Trade-off: Error payloads are repeated in both `content` and `structuredContent` for compatibility with both text-only and structured MCP clients.
How to test: `test_mcp_full_order_flow_and_structured_errors` asserts `is_error`, exact `structured_content` and matching `content[0].text`.

## D-018: One session-scoped HTTP server for all pytest tests
Date: 2026-12-22
Status: Accepted
Problem: MCP SDK v2 forbids calling `StreamableHTTPSessionManager.run()` twice on one instance; running uvicorn plus `TestClient(app)` in the same pytest session failed with `RuntimeError`.
Options considered: Recreate the app per test; monkey-patch the session manager; start one uvicorn server for the session and use `httpx.Client` for all REST tests.
Chosen: `tests/conftest.py` starts one uvicorn server on `127.0.0.1:8767` for the whole test session; `client` is an `httpx.Client(base_url=...)`, and `tests/test_mcp.py` connects a real `mcp.Client` over Streamable HTTP to the same server.
Why: Tests exercise the real ASGI stack and middleware, and the session manager starts exactly once.
How it is implemented (files): `tests/conftest.py`, `tests/test_mcp.py`.
Trade-off: Tests require the local port 8767 to be free.
How to test: `py -3.11 -m pytest -q` → 44 passed.

## D-019: Genie explicit tool-calling loop over the same MCP tools
Date: 2026-12-23
Status: Accepted
Problem: Genie must offer streaming chat with visible tool calls, multi-turn edits, clarifying questions and a step limit, while using the exact same MCP tools as external clients and never relying on the prompt for safety.
Options considered: Heavy agent framework; direct calls to `backend.commerce.py`; small explicit loop calling `/mcp` with the user's bearer token.
Chosen: `agent/loop.py` runs a small explicit loop that calls the 8 MCP tools over Streamable HTTP at `settings.mcp_server_url` using `mcp.Client` and `Authorization: Bearer <token>`. `agent/llm.py` wraps Groq (`groq==1.7.0`, default `openai/gpt-oss-120b`) and Gemini (`/v1beta/interactions` REST, default `gemini-3.6-flash`), selected by `LLM_PROVIDER`, with exponential retries on 429/5xx.
Why: One tool path and one guardrail service for Genie and external clients; the LLM proposes tool calls and code decides. Catalog text is compacted to allowed dishes and wrapped in `<untrusted_catalog_data>` before reaching the LLM; descriptions never enter the system prompt.
How it is implemented (files): `agent/llm.py`, `agent/loop.py`, `backend/chat_api.py`, `tests/test_agent.py`.
Trade-off: One short-lived MCP client per tool call adds a small session setup cost but avoids anyio cancel-scope conflicts with SSE streaming (D-022). Free-tier Groq rate limits can still trigger a structured `LLM_ERROR` event after retries.
How to test: `py -3.11 -m pytest -q -k agent` (5 tests with a scripted LLM via `app.dependency_overrides[get_llm_factory]`); live check with real Groq key via `POST /api/chat/stream`.

## D-020: SSE chat events and reconnect replay
Date: 2026-12-23
Status: Accepted
Problem: The web UI needs streaming text, visible tool calls, cart updates, preview cards, guardrail blocks and reconnect support.
Options considered: WebSocket; plain JSON polling; SSE `text/event-stream` with a persisted event log.
Chosen: `POST /api/chat/stream` emits `id: <chat_events.id>`, `event: <name>`, `data: <json>` for `text_delta`, `tool_call`, `tool_result`, `cart_update`, `clarifying_question`, `confirmation_needed`, `blocked_by_guardrail`, `error`, `done`. Every event is saved in `chat_events`; `GET /api/chat/stream?session_id=...` with `Last-Event-ID` replays missed events, and `GET /api/chat/history` returns the full log.
Why: SSE works over ordinary HTTP with the bearer header via `fetch` streaming; persisted IDs make reconnect exact.
How it is implemented (files): `backend/models.py:ChatEvent`, `migrations/versions/03bbeece0d33_chat_events_for_streaming_replay.py`, `migrations/versions/8997614df0cd_chat_event_seq_unique_per_user_and_.py`, `backend/chat_api.py`, `web/lib/sse.ts`.
Trade-off: Reconnect replays events after disconnect but does not continue an in-flight LLM turn; the client can send its last message again.
How to test: `test_chat_end_to_end_with_user_confirmation_and_reconnect` verifies SSE events, `Last-Event-ID` replay and `/api/chat/history`.

## D-021: CORS for the Next.js frontend
Date: 2026-12-23
Status: Accepted
Problem: Browser requests from `http://localhost:3000` to `http://127.0.0.1:8000` were blocked (CORS was MISSING in `frontend_handoff.md`).
Options considered: Next.js rewrite proxy; Starlette CORSMiddleware with explicit origins.
Chosen: Add `CORSMiddleware` to FastAPI with `CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`), allowing `Authorization`, `Content-Type`, `Last-Event-ID` and `Mcp-*` headers, and exposing `Mcp-Session-Id`.
Why: Simple, explicit, and keeps browser credentials out of the URL.
How it is implemented (files): `backend/main.py`, `backend/config.py`, `tests/test_agent.py:test_cors_preflight`.
Trade-off: Deployed origins must be added to `CORS_ORIGINS` in Phase 6.
How to test: `py -3.11 -m pytest -q -k cors`.

## D-022: Streaming task-group safety for MCP client calls
Date: 2026-12-23
Status: Accepted
Problem: Holding an `mcp.Client` (anyio task group) open across yields of a Starlette `StreamingResponse` raised `RuntimeError: Attempted to exit a cancel scope that isn't the current task's cancel scope`.
Options considered: Run the whole turn outside StreamingResponse; use ASGI in-process MCP transport; create one short-lived MCP client per tool call.
Chosen: `_mcp_call` in `agent/loop.py` opens and closes an `mcp.Client` inside a single await, before any SSE yield. LLM calls run via `asyncio.to_thread` so they never block uvicorn from serving `/mcp`.
Why: Anyio requires a cancel scope to be exited in the task that entered it; short-lived clients satisfy this cleanly.
How it is implemented (files): `agent/loop.py:_mcp_call`, `agent/loop.py:run_turn`.
Trade-off: One MCP initialize handshake per tool call.
How to test: `py -3.11 -m pytest -q -k chat` and live `POST /api/chat/stream` smoke test.

## D-023: Next.js + TypeScript + Tailwind UI based on Stitch screens
Date: 2026-12-23
Status: Accepted
Problem: The uploaded `frontend/` folder contains 8 static Stitch desktop mockups; we need a working web app wired to the backend.
Options considered: Serve static HTML and inject JS; build a Next.js App Router project matching the Stitch look.
Chosen: `web/` Next.js 16.5.3, React 19.3.1, Tailwind 4.3.5, TypeScript 5.9.3 (all exact pins in `web/package.json`), with screens for Auth, Profile, Browse, Menu, Chat + live cart, Preview/Confirm, History and Tracking, using the Stitch cream/charcoal/saffron palette and mobile bottom nav.
Why: Matches the agreed stack and uses the uploaded designs as the visual reference while keeping all safety logic in the backend.
How it is implemented (files): `web/app/**`, `web/components/**`, `web/lib/**`, `web/package.json`.
Trade-off: City-center default address, no images and no payment (recorded as MISSING in `frontend_handoff.md`); browser token stored in `localStorage` with no refresh endpoint.
How to test: `cd web && npm run typecheck && npm run build`.

## D-024: End-to-end eval harness and deterministic shortlist fallback
Date: 2026-12-25
Status: Accepted
Problem: One command must run all 40 sample intents, report real success/violation/tool-call/latency/cost numbers, handle Groq rate limits, and keep a failure log.
Options considered: Calling REST directly with hardcoded answers; scripting a fake LLM; real streaming chat with a scripted user confirmation and deterministic Postgres checks.
Chosen: `evals/run_evals.py` starts uvicorn, gets a fresh token per intent, calls `POST /api/chat/stream`, sends the user's "yes" after `confirmation_needed`, performs the >₹2,000 second step, and checks each `expect` field against DB rows. `agent/plan.py` parses hard constraints from chat text and `agent/loop.py` pre-screens safe candidates through the same 8 MCP tools, with a deterministic completion fallback if the LLM stops early on an unambiguous request. `evals/summarize.py` merges resumable runs; `evals/failures.md` logs real failures and fixes.
Why: Real end-to-end numbers with no fake results; the shortlist reduces LLM calls and makes small/open-weight models reliable while guardrails still decide every rule.
How it is implemented (files): `evals/run_evals.py`, `evals/summarize.py`, `evals/failures.md`, `evals/results/`, `agent/plan.py`, `agent/loop.py`.
Trade-off: Groq free tier (100 requests/day per model) prevents a single-model rerun of all 40 intents on one day; reported numbers are honestly mixed across `gpt-oss-20b` and `gpt-oss-120b`. The deterministic fallback acts only when the LLM returns no tool calls and the request is unambiguous.
How to test: `py -3.11 -m evals.run_evals` (40 intents) or `--start 13 --limit 28 --append ...`, then `py -3.11 -m evals.summarize`.

## D-025: Stitch-matched dark UI, local food photos and closed-hours clarity
Date: 2026-12-25
Status: Accepted
Problem: The first Next.js UI was light and minimal, had no Home/landing page, used no dish photos, showed a bare "no restaurants" message when all kitchens in a city were closed by IST opening hours, and displayed raw model errors.
Options considered: Keep the minimal UI and defer polish to Phase 6; rebuild all screens now to match the uploaded Stitch `frontend/` designs.
Chosen: Rebuild `web/` with the Stitch dark charcoal + radial-gradient theme, a real Home/landing page with signup/test-token card, photo restaurant and dish cards, a two-column Chat + live cart panel, Safe/Blocked menu columns, budget progress bar, and local food photos cropped from the Stitch `screen.png` assets (`web/public/images/`). Added explicit closed-hours messaging with quick city switching (Mumbai/Hyderabad/Chennai have 18:00–02:00 kitchens), friendly `LLM_ERROR`/auth cards with Retry, and `Clear filters`. Default `GROQ_MODEL` is now `openai/gpt-oss-20b` (faster, cheaper, separate free-tier quota) while still overridable by env.
Why: Matches the user's design files, makes every state understandable, and never fakes open kitchens when IST hours say they are closed.
How it is implemented (files): `web/app/**`, `web/components/**`, `web/lib/images.ts`, `web/public/images/*`, `backend/config.py`.
Trade-off: Local food photos are cropped from the provided Stitch screenshots (low resolution but authentic to the design); no external image hotlinks. Groq free-tier daily quotas can still cause `LLM_ERROR` until reset or a Developer plan.
How to test: `cd web && npm run typecheck && npm run build`, open `http://localhost:3000`, sign in with a test token (choose Mumbai after 23:00 IST), send "Something spicy under ₹300 in 30 minutes, no peanuts, I am vegetarian".

## D-026: Fast, result-first Genie chat
Date: 2026-12-26
Status: Accepted
Problem: Chat showed raw tool arguments and no clear answer while taking 40–50 seconds (5 localhost HTTP MCP sessions + an extra `view_cart` + 4 menu scans).
Options considered: Keep HTTP MCP per call; call the exact `MCPServer` tool registry in-process with a bearer-bearing `Context`; bypass MCP entirely.
Chosen: `_local_mcp_context(token)` in `agent/loop.py` calls `mcp.call_tool(name, args, context)` directly on the same `MCPServer` from `backend/mcp_server.py` (same `Resolve(resolve_auth)`, same guardrails, same typed outputs) without the localhost HTTP/session handshake. Shortlist scans at most 2 restaurants and stops after 2 candidates; `add_to_cart` / `view_cart` results emit `cart_update` directly without another call. The loop emits short `text_delta` progress and an explicit result sentence ("Found 1 × Millet Khichdi (Combo) — ₹270 total. Please confirm below to order."), plus a `label` on each `tool_call`. The UI collapses the raw tool trace behind friendly step labels and renders a photo "Safe pick for you" confirm card.
Why: Same safety guarantees and same 8 MCP tools as external clients, roughly 2× faster, and the user sees the actual dish and total instead of backend JSON.
How it is implemented (files): `agent/loop.py`, `web/app/chat/page.tsx`, `web/lib/types.ts`, `frontend_handoff.md`.
Trade-off: Uses `Context._request_context` of pinned `mcp==2.4.0` to carry the bearer header; hosted Supabase round trips still dominate latency (~3s per DB-backed tool call).
How to test: live `POST /api/chat/stream` with "Get me a light jain lunch" shows `text_delta` progress + result, `confirmation_needed`, friendly `tool_call` labels; `py -3.11 -m pytest -q -k agent` → 5 passed.

## D-027: Graceful closed-hours cities and "Opening soon" catalog
Date: 2026-12-26
Status: Accepted
Problem: Between 23:00 and 10:00 IST every `10:00–23:00` kitchen in Bengaluru, Delhi and Pune is legitimately closed, so Browse showed an empty state and Genie lectured via tool calls without giving a useful answer.
Options considered: Ignore `open_hours` (would weaken the IST guardrail and a passing test); fake open kitchens (forbidden); show closed cities clearly and offer real alternatives.
Chosen: `search_restaurants` gains optional `show_upcoming: bool = False` (REST and MCP): when no open kitchens exist in a city, the UI can fetch `is_open: true` kitchens to show "Opening soon at 10:00 IST" photo cards plus one-click switches to Mumbai/Hyderabad/Chennai (18:00–02:00 IST). Genie detects the all-closed city in one check and replies with plain text (current IST, reopen time, late-night city options) instead of tool spam. The demo "Use a test token" button picks a currently open city by IST. No closed restaurant can ever take an order.
Why: Honest to the dataset and AGENTS ("closed restaurants cannot take orders (use IST)"), while giving the customer a clear next step at any hour.
How it is implemented (files): `backend/commerce.py`, `backend/main.py`, `backend/mcp_server.py`, `agent/loop.py`, `web/app/browse/page.tsx`, `web/app/page.tsx`, `frontend_handoff.md`.
Trade-off: Users in Bengaluru between 23:00 and 10:00 IST still cannot order locally until 10:00; they can switch city or wait.
How to test: `GET /api/restaurants?show_upcoming=true` after 23:00 IST for Bengaluru; `POST /api/chat/stream` with a Bengaluru token returns a plain closed-hours answer with zero `error` events; full customer journey in Mumbai has zero errors; 49 pytest cases pass.

## D-028: Render deployment blueprint and MCP host allowlist
Date: 2026-12-26
Status: Accepted
Problem: No deploy config existed, and `mcp.streamable_http_app()` enables localhost-only DNS-rebinding protection by default (deployed hostnames get `421`).
Options considered: Manual cloud setup; Render Blueprint with native Python/Node runtimes plus optional Dockerfiles.
Chosen: `render.yaml` with `twiggy-api` (Alembic + seed + uvicorn) and `twiggy-web` (Next.js), `Dockerfile` and `web/Dockerfile` with `.dockerignore` excluding `.env.txt`, `CORS_ORIGINS` and `MCP_ALLOWED_HOSTS`/`MCP_ALLOWED_ORIGINS` settings in `backend/config.py` wired to `TransportSecuritySettings`. `web/package.json` `start` now honours `$PORT`.
Why: One-command Blueprint deploy with explicit host/origin allowlists and no secrets in git.
How it is implemented (files): `render.yaml`, `Dockerfile`, `web/Dockerfile`, `.dockerignore`, `web/.dockerignore`, `backend/config.py`, `backend/main.py`, `web/package.json`, `.env.example`, `README.md`.
Trade-off: Render free tier sleeps after inactivity (cold starts); `NEXT_PUBLIC_API_BASE_URL` is baked at frontend build time, so the backend URL must be final before building the web service.
How to test: local `npm run build`, `pytest`, and after deploying `GET /api/health` + MCP client against `https://<api-host>/mcp`.

## D-029: Lightweight `/health` uptime ping
Date: 2026-12-26
Status: Accepted
Problem: External uptime monitors need to ping and wake a sleeping Render free-tier backend without auth or DB load.
Options considered: Reuse `/api/health` (runs a DB query); add a separate no-auth, no-DB `/health`.
Chosen: `GET /health` returns `{"status": "alive"}` directly in `backend/main.py`; `/api/health` remains the DB-backed check. `McpBearerAuthMiddleware` only guards `/mcp`, so `/health` is unblocked and CORS allows GET. `web/components/WakeBackend.tsx` fires one silent non-blocking `GET /health` on first frontend load.
Why: UptimeRobot can keep the app awake with zero DB load, and the UI starts waking the backend immediately.
How it is implemented (files): `backend/main.py`, `web/components/WakeBackend.tsx`, `web/app/layout.tsx`, `README.md`.
Trade-off: `/health` does not prove DB connectivity; monitors that need DB health should also check `/api/health`.
How to test: `GET http://127.0.0.1:8000/health` → `200 {"status":"alive"}` with CORS header; `cd web && npm run typecheck && npm run build`.
