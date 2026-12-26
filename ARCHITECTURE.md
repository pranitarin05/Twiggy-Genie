# Architecture summary

Twiggy Genie is a Python FastAPI commerce backend backed by Postgres (Supabase), with a remote MCP server and a small explicit tool-calling web agent sharing one safety service layer. Full diagrams and step-by-step explanations live in `flow.md`; rationale and assumptions live in `decision.md`; plain-English explanations live in `why.md`.

## Implemented in Phase 1
- `backend/config.py`: loads `.env.txt`, normalises the Postgres URL to `postgresql+psycopg2://`, strips quoting and unsupported `pgbouncer` query options, never logs secrets.
- `backend/db.py` and `backend/models.py`: SQLAlchemy 2.0 engine, session dependency and 11 tables (users, addresses, auth_tokens, eval_token_requests, restaurants, dishes, cart_items, order_previews, orders, order_items, order_events).
- `migrations/`: Alembic initial revision `73298537537a`, run via `py -3.11 -m alembic upgrade head`.
- `backend/seed.py`: idempotent bulk insert of `data/restaurants.json` (120 rows) and `data/dishes.json` (3,000 rows) with exact IDs; empty dish allergen lists mean *unknown*.
- `backend/auth.py` and `backend/main.py`: PBKDF2 password hashing, opaque bearer tokens stored as SHA-256 hashes, `/api/health`, `/api/auth/signup`, `/api/auth/login`, `/api/profile` (GET/PATCH), and `POST /api/eval/token` rate-limited to 10/min/IP with default city-center location.
- `tests/`: 9 pytest cases covering seed integrity, dataset gaps, auth/profile, user isolation and eval token rate limiting.

## Implemented in Phase 2
- `backend/eta.py`: haversine distance at 30 km/h (`prep_minutes + ceil(km / 30 * 60)`) and `Asia/Kolkata` opening-hour checks including overnight ranges.
- `backend/sanitize.py`: sanitises and delimits untrusted restaurant/dish text in `<untrusted_catalog_data>`.
- `backend/guardrails.py`: single safety layer for allergens (profile + chat + unknown-data block), diet (strictest wins), budget (hard limit or warn-and-ask), preview hash/expiry/user binding, >₹2,000 second confirmation and Genie user-confirmation gate.
- `backend/commerce.py` and `backend/main.py`: search/menu filters, cart quantity/removal, preview → confirm → place → track → cancel → simulator REST endpoints; `ToolError` maps to `{code, message, next}`.
- `migrations/versions/e12672cd3909_preview_confirmation_fields.py`: preview columns for channel, hard budget, chat constraints, second confirmation token and user confirmation timestamp.
- `tests/`: 36 pytest cases (one per guardrail plus ETA, lifecycle, isolation and all 8 injected descriptions).

## Implemented in Phase 3
- `backend/mcp_server.py`: `MCPServer` from `mcp` 2.4.0 with exactly 8 typed tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`), Pydantic input/output schemas, no `user_id` argument, user injected via `Resolve(resolve_auth)` from `ctx.headers`.
- `backend/mcp_auth.py`: pure ASGI middleware validating `Authorization: Bearer <token>` on `/mcp` with structured `401` errors.
- `backend/main.py`: mounts `mcp.streamable_http_app()` at `/` (endpoint `/mcp`) and runs `mcp.session_manager.run()` in the FastAPI lifespan.
- `backend/errors.py:ToolError` → `CallToolResult(isError=True, content=[JSON], structuredContent={code, message, next})`.
- `tests/test_mcp.py`: 8 real Streamable HTTP client tests (auth, schemas, guardrails, high value, Genie confirmation, isolation, injections); total suite 44 passed. Verified with MCP Inspector CLI (`tools/list`, `tools/call`).

## Implemented in Phase 4
- `agent/llm.py`: Groq (`groq==1.7.0`, `openai/gpt-oss-120b`) and Gemini (`/v1beta/interactions` REST, `gemini-3.6-flash`) adapters selected by `LLM_PROVIDER`, with exponential retries on 429/5xx. System prompt never contains catalog text.
- `agent/loop.py`: small explicit loop calling the 8 `/mcp` tools with one short-lived `mcp.Client` per call, step limit (12), delimited `<untrusted_catalog_data>` tool results, `CLARIFY:` one-question handling, server-side user "yes" confirmation gate before `place_order`.
- `backend/chat_api.py` + `backend/models.py:ChatEvent`: `POST /api/chat/stream` SSE events persisted for `Last-Event-ID` replay via `GET /api/chat/stream` and `GET /api/chat/history`.
- `backend/main.py`: `CORSMiddleware` for Next.js dev origins; settings in `backend/config.py`.
- `web/`: Next.js 16.5.3 + React 19.3.1 + Tailwind 4.3.5 + TypeScript 5.9.3 UI (Auth, Profile, Browse, Menu, Chat + live cart + preview/confirm, Orders, Tracking), styled from `frontend/` Stitch screens.
- `tests/test_agent.py`: 5 tests (streaming flow, user confirmation, clarifying question, multi-turn edit, injection gate, CORS, provider/retry); total suite 49 passed. `npm run typecheck && npm run build` passes.

## Implemented in Phase 5
- `evals/run_evals.py`: one-command end-to-end runner over all 40 intents (`--start`/`--limit`/`--append` for resumable runs), own uvicorn on port 8769, fresh token per intent, user confirmation + high-value second step, and deterministic `expect` checks against Postgres.
- `agent/plan.py` + `agent/loop.py`: deterministic constraint parsing and MCP-backed safe shortlist with completion fallback for small/open-weight models.
- `evals/summarize.py`, `evals/results/final_summary.json`, `evals/failures.md`: 37/40 task success, 0 guardrail violations on placed orders, 5.88 avg tool calls, 71.75 s avg latency, $0.053923 total cost; 6 real failures documented with fixes.
- Full pytest suite: 49 passed in 1095.42s.

## Implemented in Phase 6 (deploy config)
- `render.yaml`: Render Blueprint for `twiggy-api` (FastAPI + `/mcp`, Alembic + seed on start) and `twiggy-web` (Next.js), with secrets `DATABASE_URL` and `groq_api_key` supplied at deploy time.
- `Dockerfile`, `web/Dockerfile`, `.dockerignore`, `web/.dockerignore`: container builds that exclude `.env.txt`; `web/package.json` start honours `$PORT`.
- `backend/config.py` + `backend/main.py`: `CORS_ORIGINS`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` wired to `CORSMiddleware` and `TransportSecuritySettings` so the deployed `/mcp` accepts its hostname instead of returning 421.
- Live deployed links remain pending the user's Render deployment; local verification is at `http://127.0.0.1:8000` and `http://localhost:3000`.

## Planned next phase
- Phase 7: good-to-have (preference memory, live order SSE in chat) and bonus features behind flags.

## Core principle
**The LLM proposes, code decides.** Every safety rule lives in the backend service layer that both REST and MCP call; no rule depends only on a system prompt.
