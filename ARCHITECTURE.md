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

## Planned next phases
- Phase 3: `backend/mcp_server.py` using `MCPServer` from `mcp` 2.4.0 at `/mcp`, Streamable HTTP, bearer auth, 8 typed tools calling `backend/commerce.py` and `backend/guardrails.py` with structured `{code, message, next}` errors.
- Phase 4: `agent/` explicit tool-calling loop (Groq/Gemini swappable via env) and Next.js + TypeScript + Tailwind UI.
- Phase 5: `evals/` one-command run of all 40 intents with real metrics written to `README.md`.
- Phases 6–7: deploy, final docs, then good-to-have and bonus features behind flags.

## Core principle
**The LLM proposes, code decides.** Every safety rule lives in the backend service layer that both REST and MCP call; no rule depends only on a system prompt.
