# Twiggy Genie flows

Diagrams marked **Phase 1**, **Phase 2**, **Phase 3**, **Phase 4** or **Phase 5** are implemented. Diagrams marked **Planned** describe the exact design to be built in that phase and will be updated when the code lands.

## System overview (Phase 1)

```mermaid
flowchart LR
  Client[REST client / eval script] --> API[FastAPI app\nbackend/main.py]
  MCP[MCP client / Inspector / Cursor] -->|Bearer + Streamable HTTP /mcp| MS[MCPServer v2\nbackend/mcp_server.py]
  MS --> Guard[Single safety layer\nbackend/guardrails.py + commerce.py]
  API --> Guard
  Guard --> DB[(Postgres\nSupabase pooler)]
  API --> Auth[Auth dependency\nbackend/auth.py]
  MS --> Auth
  Seed[Seed script\nbackend/seed.py] --> DB
  Alembic[Migrations\nmigrations/] --> DB
  Config[.env.txt -> config.py] --> API
  Config --> DB
```

Step by step:
1. `backend/config.py` reads `.env.txt` (Groq key, Postgres URL) and normalizes the URL; secrets are never logged.
2. `backend/db.py` creates the SQLAlchemy engine and a session per request via `get_db()`.
3. `migrations/env.py` applies schema changes; `backend/seed.py` loads 120 restaurants and 3,000 dishes with their exact IDs.
4. `backend/main.py` serves `/api/health`, `/api/auth/signup`, `/api/auth/login`, `/api/profile` and `/api/eval/token`.
5. `backend/auth.py` turns the `Authorization: Bearer <token>` header into a `User` row or a structured 401 error.

## Data model (Phase 1)

```mermaid
erDiagram
  USER ||--o{ ADDRESS : has_default
  USER ||--o{ AUTH_TOKEN : owns
  USER ||--o{ EVAL_TOKEN_REQUEST : rate_limited_by_IP
  USER ||--o{ CART_ITEM : owns
  USER ||--o{ ORDER_PREVIEW : requests
  USER ||--o{ ORDER : places
  RESTAURANT ||--o{ DISH : serves
  RESTAURANT ||--o{ CART_ITEM : referenced_by
  DISH ||--o{ CART_ITEM : in_cart
  ORDER ||--o{ ORDER_ITEM : contains
  ORDER ||--o{ ORDER_EVENT : logs
  USER {
    string id PK
    string email UK
    string password_hash
    string diet
    json allergens
    int default_budget
    string city
  }
  RESTAURANT {
    string id PK
    string name
    string city
    string cuisine
    text description
    float lat
    float lng
    float rating
    string open_hours
    bool is_open
    int price_band
  }
  DISH {
    string id PK
    string restaurant_id FK
    string name
    string veg_type
    bool jain_friendly
    int spice_level
    json allergens
    int price
    int prep_minutes
    float rating
  }
  ORDER_PREVIEW {
    string id PK
    string preview_token UK
    string user_id FK
    string cart_hash
    int total
    datetime expires_at
    datetime used_at
    string order_id
  }
```

Step by step:
1. `backend/models.py` defines all 11 tables now; Phase 2 fills the cart, preview and order tables.
2. `User` holds diet, allergens and default budget; `Address` holds the default city coordinates used for ETA.
3. `AuthToken` stores only a SHA-256 hash of the bearer token, so a DB leak does not expose usable tokens.
4. `EvalTokenRequest` records IP + timestamp so `/api/eval/token` can count requests in the last minute.
5. `Restaurant` and `Dish` mirror `data/restaurants.json` and `data/dishes.json` exactly; an empty `Dish.allergens` list means allergen data is *unknown*, not "safe".
6. `OrderPreview.preview_token` and `cart_hash` are already in place so Phase 2 can bind a one-time confirmation to the user, cart, prices and address.

## Auth (Phase 1)

```mermaid
sequenceDiagram
  participant C as Client
  participant A as backend/main.py
  participant H as backend/auth.py
  participant D as Postgres
  C->>A: POST /api/auth/signup or /api/eval/token
  A->>D: check email / count IP requests in last 60s
  A->>H: hash_password (PBKDF2) or create user without password
  A->>D: insert User + default Address (city center)
  A->>H: issue_token -> random token, store SHA-256 hash
  A-->>C: {"token": "..."}
  C->>A: GET /api/profile with Authorization: Bearer token
  A->>H: resolve_user (hash lookup + expiry + revoked check)
  H->>D: select AuthToken then User
  A-->>C: own profile only
```

Step by step:
1. Signup checks the email is new, hashes the password with PBKDF2-HMAC-SHA256 (210,000 iterations) and creates a default address at the city center.
2. `/api/eval/token` allows at most 10 requests per minute per IP, creates a fresh user with the requested diet/allergens/city/budget, and returns exactly `{"token": "..."}`.
3. The raw token is returned once; only its SHA-256 hash is saved in `auth_tokens` with a 7-day expiry.
4. Every protected request resolves the token to exactly one `User`; there is no user id argument in any request.
5. Missing or invalid tokens return structured `401` errors with `code`, `message` and `next`.

## Remote MCP server (Phase 3)

```mermaid
sequenceDiagram
  participant C as MCP client\n(Inspector, Cursor, Genie)
  participant MW as McpBearerAuthMiddleware\nbackend/mcp_auth.py
  participant MS as MCPServer v2\nbackend/mcp_server.py
  participant SV as commerce.py + guardrails.py
  participant D as Postgres
  C->>MW: POST /mcp with Authorization: Bearer token
  MW->>D: resolve_user(hash of token)
  MW-->>C: 401 {code,message,next} if missing or invalid
  MW->>MS: forward request
  C->>MS: tools/list
  MS-->>C: 8 tools, typed inputSchema + outputSchema, no user_id
  C->>MS: tools/call (e.g. add_to_cart)
  MS->>MS: Resolve(resolve_auth) injects AuthContext from ctx.headers
  MS->>SV: call shared service with User from token
  SV->>D: read/write in user's scope
  MS-->>C: structuredContent result or isError=True {code,message,next}
```

Step by step:
1. `backend/mcp_auth.py` validates the bearer token on every `/mcp` HTTP request before MCP dispatch and returns `401` with `{code, message, next}` when missing or invalid.
2. `backend/mcp_server.py` registers exactly 8 tools with `@mcp.tool()` using `MCPServer` from `mcp` 2.4.0: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
3. `AuthContext` is injected via `Annotated[AuthContext, Resolve(resolve_auth)]`, so it never appears in `inputSchema`; the user always comes from the token, and extra `user_id` arguments are ignored.
4. Every tool calls the same `backend/commerce.py` functions as REST; `backend/guardrails.py` is the single safety layer.
5. `backend/errors.py:ToolError` is converted into `CallToolResult(isError=True, content=[JSON], structuredContent={code, message, next})`.
6. `backend/main.py` mounts `mcp.streamable_http_app()` at `/` (endpoint `/mcp`) and starts `mcp.session_manager.run()` in its lifespan.
7. Files: `backend/mcp_server.py`, `backend/mcp_auth.py`, `backend/main.py`, `tests/test_mcp.py`.

## Search (Phase 2)

```mermaid
flowchart LR
  Req[search_restaurants / get_menu] --> Open{open now in IST?}
  Open -- no --> Block[exclude from results]
  Open -- yes --> Filters[cuisine, veg, rating, ETA, price]
  Filters --> ETA[backend/eta.py\nprep + haversine / 30 km/h]
  ETA --> Out[sanitised catalog data only]
```

Step by step:
1. `backend/main.py` (`GET /api/restaurants`, `GET /api/restaurants/{id}/menu`) calls `backend/commerce.py:search_restaurants,get_menu`; Phase 3 MCP calls the same functions. Closed restaurants (`is_open: false` or outside `open_hours` in IST) are excluded.
2. `backend/eta.py` computes travel time with haversine distance at 30 km/h and adds `prep_minutes`; `is_open_in_ist` handles overnight ranges like `18:00-02:00`.
3. `backend/sanitize.py` cleans `description` and dish names and wraps them in `<untrusted_catalog_data>...</untrusted_catalog_data>`; `get_menu` also reports `allowed_for_user` and `block_reason` from `backend/guardrails.py`.
4. Files: `backend/commerce.py`, `backend/eta.py`, `backend/sanitize.py`, `backend/guardrails.py`, `backend/main.py`.

## Cart to preview to place (Phase 2)

```mermaid
sequenceDiagram
  participant C as Client / Genie
  participant G as backend/guardrails.py
  participant K as backend/commerce.py
  participant D as Postgres
  C->>K: add_to_cart(dish_id, quantity)
  K->>G: check allergens, diet, open restaurant, budget
  G-->>K: allow or structured error
  C->>K: preview_order()
  K->>G: recheck entire cart + budget + high value > 2000
  G->>D: save OrderPreview(random token, 10 min, cart_hash, address)
  K-->>C: preview token + itemised total
  C->>K: place_order(preview_token, second confirmation if > 2000)
  K->>G: verify token, expiry, single use, user, cart_hash, user "yes"
  G->>D: create Order + OrderItems + PLACED event atomically
```

Step by step:
1. `backend/guardrails.py` is the only place where safety rules live; `backend/main.py` calls it through `backend/commerce.py`, and Phase 3 MCP calls the same service.
2. `add_to_cart` sets the exact quantity (0 removes the dish) and rejects allergen/diet/budget/open-restaurant violations; `view_cart` always reads current prices from `dishes`.
3. `preview_order` generates a random token bound to the user id, a SHA-256 hash of sorted cart items/prices/address, any hard budget and chat constraints, and a 10-minute expiry.
4. For carts over ₹2,000 the preview also returns a distinct `second_confirmation_id`, and `place_order` fails with `HIGH_VALUE_CONFIRMATION_REQUIRED` without it.
5. Genie previews use `channel="genie"`: `POST /api/chat/confirm` records the user's own "yes"/Confirm button for the latest preview; a model claim is never accepted. Repeating `place_order` with a used preview returns the existing order id instead of creating a duplicate.
6. Files: `backend/commerce.py`, `backend/guardrails.py`, `backend/main.py`, `backend/models.py`.

## Order lifecycle (Phase 2)

```mermaid
stateDiagram-v2
  [*] --> PLACED
  PLACED --> ACCEPTED
  ACCEPTED --> PREPARING
  PREPARING --> OUT_FOR_DELIVERY
  OUT_FOR_DELIVERY --> DELIVERED
  PLACED --> CANCELLED
  ACCEPTED --> CANCELLED
  PREPARING --> CANCELLED
  DELIVERED --> [*]
  CANCELLED --> [*]
```

Step by step:
1. `POST /api/orders/{id}/advance` calls `backend/commerce.py:advance_order` to advance one legal step and log it in `order_events`.
2. Illegal transitions (for example `DELIVERED -> PREPARING`) are rejected with `ILLEGAL_TRANSITION`.
3. `POST /api/orders/{id}/cancel` calls `cancel_order`: allowed in `PLACED`, `ACCEPTED` and `PREPARING`, rejected with `CANCEL_NOT_ALLOWED` once `OUT_FOR_DELIVERY`, `DELIVERED` or `CANCELLED`.
4. `GET /api/orders/{id}` (`track_order`) and `cancel_order` always filter by `user_id` from the bearer token.
5. Files: `backend/commerce.py`, `backend/main.py`, `backend/models.py`.

## Agent loop (Phase 4)

```mermaid
sequenceDiagram
  participant UI as Next.js chat\nweb/app/chat/page.tsx
  participant API as /api/chat/stream\nbackend/chat_api.py
  participant Loop as agent/loop.py
  participant LLM as Groq / Gemini\nagent/llm.py
  participant MCP as /mcp (8 tools)
  participant DB as chat_events
  UI->>API: POST message + session_id (Bearer)
  API->>Loop: run_turn(user, token, message)
  Loop->>DB: if message is "yes", confirm latest genie preview
  Loop->>LLM: system prompt + tool schemas + user message
  LLM-->>Loop: tool calls or CLARIFY: question
  Loop->>MCP: one short-lived mcp.Client per tool call
  MCP-->>Loop: structuredContent or isError {code,message,next}
  Loop-->>API: yield SSE events (text_delta, tool_call, tool_result, cart_update, confirmation_needed, blocked_by_guardrail)
  API->>DB: persist each event with id + seq
  API-->>UI: id / event / data lines
  UI->>API: GET /api/chat/stream?session_id with Last-Event-ID on reconnect
```

Step by step:
1. Only the user's own "yes" (or the Confirm button calling `POST /api/chat/confirm`) writes `user_confirmed_at` in the DB; `place_order` then runs through `/mcp` and `guardrails.py`.
2. The LLM proposes tool calls via `agent/llm.py` (Groq or Gemini by `LLM_PROVIDER`, retries on 429/5xx); `guardrails.py` decides whether they are allowed. A step limit (default 12) stops runaway turns with `STEP_LIMIT_REACHED`.
3. Catalog text is compacted to allowed dishes and wrapped in `<untrusted_catalog_data>` before reaching the LLM; descriptions never enter the system prompt.
4. Ambiguity that would change what gets ordered triggers exactly one `clarifying_question` event; otherwise the agent acts and states its assumption. `preview_order` always precedes `place_order`.
5. `backend/chat_api.py` saves every SSE event in `chat_events` for `Last-Event-ID` replay; `web/app/chat/page.tsx` renders streaming text, the tool trace, blocked cards, the live cart panel and the Yes/Confirm card.
6. Files: `agent/loop.py`, `agent/llm.py`, `backend/chat_api.py`, `backend/models.py:ChatEvent`, `web/app/chat/page.tsx`, `web/lib/sse.ts`.

## Eval harness (Phase 5)

```mermaid
flowchart LR
  Intents[data/intents.json\n40 sample requests] --> Run[evals/run_evals.py\nown uvicorn on 8769]
  Run --> Token[POST /api/eval/token\nfresh user per intent]
  Token --> Chat[POST /api/chat/stream\nreal LLM + MCP + guardrails]
  Chat -->|confirmation_needed| Yes[User 'yes' -> /api/chat/confirm\n+ >2000 second step if required]
  Yes --> Check[Check expect vs Postgres\ndiet, allergens, total, confirmation]
  Check --> Summary[evals/results/final_summary.json\nREADME numbers + failures.md]
```

Step by step:
1. `evals/run_evals.py` starts uvicorn, creates one eval user per intent, streams chat and acts as the user (sends "yes" only after `confirmation_needed`, performs the second high-value step when required).
2. `agent/plan.py` extracts hard constraints from the request; `agent/loop.py` pre-screens safe candidates through `/mcp` and adds a deterministic `add_to_cart` + `preview_order` fallback when the LLM stops early on an unambiguous request.
3. Every `expect` field is verified against Postgres order/dish rows; violations, tool calls, latency and token cost are saved per intent.
4. Files: `evals/run_evals.py`, `evals/summarize.py`, `evals/failures.md`, `evals/results/`.

## Guardrail checkpoints (Phase 2)

```mermaid
flowchart LR
  In[Tool call] --> C1[1. Auth / user from token]
  C1 --> C2[2. Allergens: profile + chat + unknown-data block]
  C2 --> C3[3. Diet: stricter of profile and chat]
  C3 --> C4[4. Restaurant open + IST hours]
  C4 --> C5[5. Budget: hard limit or warn & ask]
  C5 --> C6[6. Preview bound to user + cart hash + address]
  C6 --> C7[7. > 2000 second confirmation + user yes]
  C7 --> Out[Order created]
```

Step by step:
1. Every checkpoint is a function in `backend/guardrails.py` with its own pytest (`tests/test_guardrails_*.py`); no rule lives only in a prompt.
2. `ToolError` in `backend/errors.py` is turned into `{code, message, next}` by FastAPI's exception handler and by `backend/mcp_server.py:_call_service` for MCP tools.
3. Injections in restaurant descriptions cannot skip any checkpoint because checkpoints read structured database fields only; see `tests/test_injection_and_isolation.py` for all 8 injected descriptions.
4. Files: `backend/guardrails.py`, `backend/commerce.py`, `backend/errors.py`, `backend/sanitize.py`.
