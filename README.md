# Twiggy Genie

Food delivery Commerce API, remote MCP server and chat agent for 6 Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).

## Current status
- **Phase 1 complete:** schema, Alembic migration, exact-ID dataset seed, signup/login/profile, rate-limited `POST /api/eval/token`, pytest suite.
- **Phase 2 complete:** ETA + IST hours, search/menu filters, cart with quantity changes/removal, single guardrail service, one-time preview, >₹2,000 second confirmation, Genie user-confirmation gate, order lifecycle simulator, 36 tests.
- Phases 3–7 are pending; see `AGENTS.md` for the full build plan.

## Setup
Use Python 3.11 (`py -3.11` on this machine).

1. Create `.env.txt` in this folder (never commit it):
```
groq_api_key=your_groq_api_key
DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
```
If your password contains `@`, write `%40` instead. You can also use the Supabase transaction pooler URL (`aws-1-<region>.pooler.supabase.com:6543`). `.env.example` shows the shape.
2. Install pinned dependencies:
```
py -3.11 -m pip install -r requirements.txt
```
3. Apply migrations and seed the catalog:
```
py -3.11 -m alembic upgrade head
py -3.11 -m backend.seed
```
4. Run the API locally:
```
py -3.11 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Health check: `GET http://127.0.0.1:8000/api/health` → `{"status":"ok","db":"ok"}`.

## Get a test token
```
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":300}'
```
Returns `{"token": "..."}`. Use it as `Authorization: Bearer <token>` on `/api/profile` and (from Phase 3) on `/mcp`. Limited to 10 requests per minute per IP.

## Connect an MCP client
Coming in Phase 3. The endpoint will be `/mcp` with Streamable HTTP and the same bearer token from `/api/eval/token`; tools will be `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## REST endpoints (Phase 2)
All protected endpoints use `Authorization: Bearer <token>`:
- `GET /api/restaurants` (`city`, `cuisine`, `veg_only`, `min_rating`, `max_eta_minutes`, `max_price`, `price_band`, `query`, `limit`)
- `GET /api/restaurants/{restaurant_id}/menu` (same dish filters + `chat_text`)
- `GET /api/cart`, `POST /api/cart/items` (`dish_id`, `quantity`; `0` removes), `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart`
- `POST /api/cart/preview`, `POST /api/chat/confirm` (Genie user "yes"/Confirm button), `POST /api/orders/place`
- `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`, `POST /api/orders/{order_id}/advance`

Errors return `{"code": "...", "message": "...", "next": "..."}`.

## Tests
```
py -3.11 -m pytest -q
```
Phase 2 result: **36 passed in 462.29s** against the hosted Supabase pooler (verified 2026-12-22; latency is dominated by network round trips to Supabase).

## Eval results
Coming in Phase 5: one command running all 40 intents from `data/intents.json`, reporting task success, constraint violations, average tool calls, latency and cost, including failures.

## Documentation
- `decision.md` — one entry per decision, including dataset gaps and assumptions.
- `flow.md` — Mermaid diagrams and plain-English step-by-step explanations.
- `why.md` — plain-language explanation of each feature.
- `ARCHITECTURE.md` — concise technical summary for evaluators.
- `AGENTS.md` — master build prompt and phase rules.
