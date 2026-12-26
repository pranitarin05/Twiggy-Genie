# Twiggy Genie

Food delivery Commerce API, remote MCP server and chat agent for 6 Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).

## Current status
- **Phase 1 complete:** schema, Alembic migration, exact-ID dataset seed, signup/login/profile, rate-limited `POST /api/eval/token`, pytest suite.
- **Phase 2 complete:** ETA + IST hours, search/menu filters, cart with quantity changes/removal, single guardrail service, one-time preview, >₹2,000 second confirmation, Genie user-confirmation gate, order lifecycle simulator, 36 tests.
- **Phase 3 complete:** remote MCP server at `/mcp` using `MCPServer` v2, bearer auth, 8 typed tools calling the same guardrail service, structured `{code, message, next}` errors.
- **Phase 4 complete:** Genie explicit tool-calling loop over `/mcp` (Groq/Gemini swappable via `LLM_PROVIDER`), streaming chat + visible tool trace + reconnect, Next.js/TypeScript/Tailwind UI in `web/` based on the Stitch mockups in `frontend/`, CORS for the browser, 49 tests total.
- **Phase 5 complete:** one-command eval over all 40 intents (37/40 success, 0 guardrail violations on placed orders), real metrics in README, failure log in `evals/failures.md`, 49 tests passing.
- Phases 6–7 are pending; see `AGENTS.md` for the full build plan.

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
Returns `{"token": "..."}`. Use it as `Authorization: Bearer <token>` on `/api/profile` and `/mcp`. Limited to 10 requests per minute per IP.

## Connect an MCP client
Endpoint: `http://127.0.0.1:8000/mcp` (Streamable HTTP). Send `Authorization: Bearer <token>` using a token from `/api/eval/token` or login. Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` (typed input/output schemas, no user id argument).

**MCP Inspector CLI:**
```
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp \
  --transport http --header "Authorization: Bearer <token>" \
  --protocol-era modern --method tools/list
```
For the web Inspector (`npx @modelcontextprotocol/inspector`), set Transport Type = Streamable HTTP, URL = `http://127.0.0.1:8000/mcp`, and add the `Authorization: Bearer <token>` header.

**Cursor / Claude Desktop** (remote HTTP MCP entry; replace `<token>`):
```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```
Note: localhost DNS-rebinding protection is on by default; a deployed hostname needs a `transport_security` allowlist (Phase 6). Desktop client verification on your machine is the final step of Phase 3.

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
Phase 4 result: **49 passed in 770.44s** against the hosted Supabase pooler (verified 2026-12-23; latency is dominated by network round trips to Supabase). MCP Inspector CLI verified `tools/list` and `tools/call` (exit code 0); `cd web && npm run typecheck && npm run build` succeeded. Live Groq tool-calling smoke test worked end to end; free-tier 429 rate limits are handled with retries and a structured `LLM_ERROR` event when exhausted.

## Web UI (Phase 4)
```
cd web
npm install
npm run dev
```
Open `http://localhost:3000`. The UI reads `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8000`) and stores the bearer token in `localStorage` under `twiggy_token`. CORS allows `http://localhost:3000` and `http://127.0.0.1:3000` by default; set `CORS_ORIGINS` to change it. Verify with `npm run typecheck && npm run build`.

The UI matches the Stitch designs in `frontend/` (dark theme, Home/landing page with signup and test-token button, food photos cropped from the design assets, two-column Chat + live cart, photo restaurant cards, Safe/Blocked menu columns). When all kitchens in a city are closed by IST hours, Browse explains the hours and offers a quick switch to Mumbai/Hyderabad/Chennai (18:00–02:00 kitchens) — closed restaurants are never shown as open.

**Agent env vars (in `.env.txt`):** `LLM_PROVIDER=groq|gemini`, `GROQ_MODEL` (default `openai/gpt-oss-20b`), `GEMINI_API_KEY` + `GEMINI_MODEL` (default `gemini-3.6-flash`), `LLM_MAX_STEPS` (12), `LLM_RETRIES` (3), `MCP_SERVER_URL` (default `http://127.0.0.1:8000/mcp`).

## Eval results (Phase 5)
One command runs all 40 sample intents end to end (starts its own uvicorn on port 8769, creates a fresh eval user per intent, streams chat, confirms with the user's "yes", handles the >₹2,000 second step, checks every `expect` constraint against Postgres):
```
py -3.11 -m evals.run_evals
```
Partial/resumable runs: `--start 13 --limit 28 --append evals/results/final_rows.jsonl`; combined summary: `py -3.11 -m evals.summarize`.

**Real numbers from `evals/results/final_summary.json` (40 intents, 2026-12-23–25):**
- Task success: **37 / 40 (92.5%)**
- Constraint violations: `UNEXPECTED_CLARIFICATION` 2 (intents 17, 31), `HIGH_VALUE_SECOND_STEP_NOT_ENFORCED` 1 (intent 5), `LLM_ERROR` 1 (intent 5 re-run, Groq daily 100-request cap)
- Average tool calls per intent: **5.88**
- Average latency: **71.75 s** (network round trips to hosted Supabase + Groq free tier)
- Total tokens: **248,951 prompt + 32,226 completion**; estimated cost: **$0.053923 total, $0.001348 per intent** (Groq published rates: $0.33/$0.71 per 1M for `openai/gpt-oss-120b`, $0.17/$0.36 for `openai/gpt-oss-20b`)
- Models used: `openai/gpt-oss-20b` for intents 1–3, 6–12 and `openai/gpt-oss-120b` for intents 4, 5, 13–40 (free-tier per-model daily quota)

**Closed-hours behaviour:** kitchens with `open_hours: 10:00-23:00` are genuinely closed after 23:00 IST (we never show them as open or take orders). Browse then shows "Opening soon" kitchens plus one-click switches to Mumbai/Hyderabad/Chennai (`18:00-02:00` kitchens), and Genie replies with the current IST time, reopen time and late-night options instead of an error. The demo test-token button chooses a currently open city automatically.

**Failures and fixes:** `evals/failures.md` documents 6 real failures, including the Groq 400 on nullable schemas (fixed), missing profile injection (fixed), ambiguous-question detection (fixed), and two open items (intent 5 high-value/budget UX; intents 17/31 fixed in code pending quota). Zero guardrail violations (`diet_ok`, `no_allergen`, `max_total`, confirmation gating, injection isolation) occurred in any order that was placed.

## Deploy (Render)
`render.yaml` defines two free web services: `twiggy-api` (FastAPI + `/mcp`, runs Alembic + idempotent seed at start) and `twiggy-web` (Next.js). Dockerfiles (`Dockerfile`, `web/Dockerfile`) are included for container deploys; `.dockerignore` excludes `.env.txt` and build caches.

1. Push this repo to GitHub, then in Render choose **Blueprint → New Blueprint Instance** and select the repo.
2. Set the two `sync: false` secrets on `twiggy-api`: `DATABASE_URL` (your Supabase Postgres connection string) and `groq_api_key`. Never commit them.
3. If your Render service names differ, update `CORS_ORIGINS`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` (backend) and `NEXT_PUBLIC_API_BASE_URL` (frontend) in `render.yaml` **before** deploying. `MCP_ALLOWED_HOSTS` must include the deployed API hostname or `/mcp` returns `421 Misdirected Request`.
4. After deploy, verify: `GET /health` (uptime ping: `{"status":"alive"}`, no auth/DB), `GET /api/health` (DB check), `POST /api/eval/token`, MCP client at `https://<your-api-host>/mcp` with `Authorization: Bearer <token>`, and the web UI at `https://<your-web-host>`.

For UptimeRobot, monitor `https://<your-api-host>/health` (HTTP GET, expect 200 with `"alive"`). The frontend also sends one silent non-blocking GET to `/health` on first load to start waking the backend.

**Live links:** API `https://twiggy-api-stz4.onrender.com` (`/health`, `/api/health`, `/mcp`), Web UI `https://twiggy-web-stz4.onrender.com`. Local verification is live at `http://127.0.0.1:8000` and `http://localhost:3000`.

## Documentation
- `decision.md` — one entry per decision, including dataset gaps and assumptions.
- `flow.md` — Mermaid diagrams and plain-English step-by-step explanations.
- `why.md` — plain-language explanation of each feature.
- `ARCHITECTURE.md` — concise technical summary for evaluators.
- `AGENTS.md` — master build prompt and phase rules.
