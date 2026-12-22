# Twiggy Genie flows

Diagrams marked **Phase 1** are implemented. Diagrams marked **Planned** describe the exact design to be built in that phase and will be updated when the code lands.

## System overview (Phase 1)

```mermaid
flowchart LR
  Client[REST client / eval script] --> API[FastAPI app\nbackend/main.py]
  API --> Auth[Auth dependency\nbackend/auth.py]
  API --> DB[(Postgres\nSupabase pooler)]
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

## Search (Planned — Phase 2)

```mermaid
flowchart LR
  Req[search_restaurants / get_menu] --> Open{open now in IST?}
  Open -- no --> Block[exclude from results]
  Open -- yes --> Filters[cuisine, veg, rating, ETA, price]
  Filters --> ETA[backend/eta.py\nprep + haversine / 30 km/h]
  ETA --> Out[sanitised catalog data only]
```

Step by step:
1. REST and MCP both call `backend/commerce.py`; closed restaurants are excluded using IST wall-clock time and `open_hours`.
2. `backend/eta.py` computes travel time with haversine distance at 30 km/h and adds `prep_minutes`.
3. `description` and dish `name` are treated as untrusted data, sanitised and delimited, never as instructions.
4. Files to be added: `backend/commerce.py`, `backend/eta.py`, `backend/mcp_server.py`.

## Cart to preview to place (Planned — Phase 2)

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
1. `guardrails.py` is the only place where safety rules live; both REST and MCP call it.
2. `preview_order` generates a random token bound to the user id, a SHA-256 hash of cart items/prices/address, and a 10-minute expiry.
3. For carts over ₹2,000 the server requires a separate second confirmation before `place_order` succeeds.
4. Genie may call `place_order` only after the user's own "yes"/Confirm button following the latest preview; a model claim is never accepted.
5. Repeating `place_order` with an already-used preview returns the existing order id instead of creating a duplicate.

## Order lifecycle (Planned — Phase 2)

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
1. A simulator advances one legal step at a time and logs each step in `order_events`.
2. Illegal transitions (for example `DELIVERED -> PREPARING`) are rejected with a structured error.
3. Cancellation is allowed in `PLACED`, `ACCEPTED` and `PREPARING`, and is rejected once the order is `OUT_FOR_DELIVERY`, `DELIVERED` or `CANCELLED`.
4. `track_order` and `cancel_order` always filter by `user_id` from the bearer token.

## Agent loop (Planned — Phase 4)

```mermaid
flowchart TD
  U[User message / Confirm button] --> S[Server records user confirmation if present]
  S --> L[Explicit tool-calling loop\nagent/loop.py]
  L --> LLM[Groq or Gemini\nagent/llm.py]
  LLM -->|tool call| MCP[Same 8 MCP tools]
  MCP --> L
  L -->|step limit reached| Stop[Stop and summarise]
  L -->|needs one fact| Ask[Ask exactly one question]
  L -->|preview ready| Wait[Wait for user yes before place_order]
```

Step by step:
1. The LLM proposes tool calls; `guardrails.py` decides whether they are allowed.
2. A step limit per turn prevents runaway loops; catalog text is delimited as untrusted data.
3. Ambiguity that would change what gets ordered triggers exactly one clarifying question; otherwise the agent acts and states its assumption.
4. Streaming UI shows tool calls and a live cart panel.

## Guardrail checkpoints (Planned — Phase 2)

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
1. Every checkpoint is a pure function in `backend/guardrails.py` with its own pytest; no rule lives only in a prompt.
2. Injections in restaurant descriptions cannot skip any checkpoint because checkpoints read structured database fields only.
3. Any failure returns `{code, message, next}` so the client knows what to do.
