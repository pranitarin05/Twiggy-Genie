# Twiggy Genie — Frontend handoff

Plain-English contract for building the web UI in Stitch and connecting it to the backend.
Shapes come from the real code in `backend/` and the live FastAPI OpenAPI schema (`/openapi.json`).

**Status labels**
- **BUILT** — exists in code and is covered by passing tests (Phases 1–4).
- **PLANNED** — in `AGENTS.md` but not coded yet (Phase 5 evals, Phase 6 deploy, Phase 7 good-to-have/bonus). Do not treat these as working.
- **MISSING** — the UI needs it, but it is not in the current plan. These need a decision from you before the UI can rely on them.

**Important:** the Next.js UI in `web/` is built and wired to the backend, styled to match the Stitch screens in `frontend/` (dark theme, Home/landing page, local food photos in `web/public/images/`). Chat streaming events in section 4 are live; the `done` event also carries optional `usage`, `latency_ms` and `order` fields. Browse explains IST closed hours instead of showing a bare empty state.

**Golden rules**
1. The frontend only displays and sends. Allergen, diet, budget and confirmation checks live in `backend/guardrails.py`.
2. LLM keys and database credentials stay in `.env.txt` on the server. Never put them in the browser or in `NEXT_PUBLIC_*` variables.
3. Every protected request sends `Authorization: Bearer <token>` from signup/login (or `/api/eval/token` for testing).

---

## 1. Feature summary

| Feature | What the user sees | Backend support | Status |
| --- | --- | --- | --- |
| Health check | Connection badge / backend status | `GET /api/health` | **BUILT** |
| Sign up | Email, password, name, diet, allergens, city, budget, address | `POST /api/auth/signup` | **BUILT** |
| Log in | Email + password form | `POST /api/auth/login` | **BUILT** |
| Profile & preferences | Diet (veg/jain/eggetarian/nonveg), allergens, default budget, city, address line | `GET/PATCH /api/profile` | **BUILT** |
| Test token (dev/evals) | "Get a test token" helper | `POST /api/eval/token`, 10/min/IP | **BUILT** |
| Browse & filter restaurants | Card list with rating, min price, min ETA, cuisine, open hours | `GET /api/restaurants` | **BUILT** |
| Menu & blocked-dish reasons | Dish list with price, ETA, allergens, `allowed_for_user`, `block_reason` | `GET /api/restaurants/{id}/menu` | **BUILT** |
| Live cart | Item rows, quantity stepper, remove, subtotal, budget warning | `GET/POST/DELETE /api/cart*` | **BUILT** |
| Order preview | Itemised total, expiry (10 min), warnings, high-value flag | `POST /api/cart/preview` | **BUILT** |
| User confirmation gate | "Yes / Confirm" button after the latest preview | `POST /api/chat/confirm` | **BUILT** |
| Place order | Order id, `PLACED` status | `POST /api/orders/place` | **BUILT** |
| Order history | List of own orders | `GET /api/orders` | **BUILT** |
| Order tracking (polling) | Status + event timeline | `GET /api/orders/{id}` | **BUILT** |
| Cancel order | Cancel button before dispatch | `POST /api/orders/{id}/cancel` | **BUILT** |
| Lifecycle simulator (dev) | "Advance status" button for demos | `POST /api/orders/{id}/advance` | **BUILT** |
| Guardrail blocks | Plain message + what to do next (`code`, `message`, `next`) | `backend/guardrails.py`, `backend/errors.py` | **BUILT** |
| Untrusted catalog text | Descriptions wrapped in `<untrusted_catalog_data>` tags | `backend/sanitize.py` | **BUILT** |
| Hinglish confirmation basics | "haan" confirms; "haan nahi" does not | `backend/guardrails.py:is_user_affirmation` | **BUILT** |
| Remote MCP server `/mcp` (8 tools) | Not used by the web UI directly | `backend/mcp_server.py`, Streamable HTTP, bearer token, typed schemas, structured errors | **BUILT** |
| Genie chat streaming | Streaming chat, visible tool calls, step limit | `agent/loop.py`, `backend/chat_api.py`, `web/app/chat/page.tsx` | **BUILT** |
| Live cart panel synced from chat | Cart updates as the agent edits | `cart_update` SSE event, `web/components/CartPanel.tsx` | **BUILT** |
| Clarifying question logic | Exactly one question when ambiguity would change the order | `CLARIFY:` handling in `agent/loop.py` | **BUILT** |
| SSE live order tracking in chat | Push status changes without polling | Phase 7 good-to-have | **PLANNED** |
| "Why this dish?" / blocked-items panel | Explanations powered by `block_reason` | Bonus 1 (flag) | **PLANNED** |
| Full Hinglish UX | Voice/linguistic phrasing beyond confirm words | Bonus 2 (flag) | **PLANNED** |
| Voice input/output | Browser Web Speech API | Bonus 3 (flag) | **PLANNED** |
| Time/weather suggestions | Open-Meteo, still filtered | Bonus 4 (flag) | **PLANNED** |
| Group order by link | Friends' diet/allergens apply per item | Bonus 5 (flag) | **PLANNED** |
| Browser CORS | Cross-origin requests from the UI | `CORSMiddleware` in `backend/main.py` (`CORS_ORIGINS`) | **BUILT** |
| Token refresh / session expiry API | Silent refresh | 7-day token only, no refresh | **MISSING** |
| Restaurant & dish images | Thumbnails | No image fields in dataset | **MISSING** |
| Multiple addresses / geocoding | Address picker, typed address → lat/lng | One default city-center address only | **MISSING** |
| Payment, delivery fee, courier ETA | Checkout summary, fees, live map | Delivery is free, no payment, no courier location | **MISSING** |
| Seeded demo email/password | One-click demo login | Only `/api/eval/token` exists | **MISSING** |

---

## 2. Screens

For every screen: **UI status is PLANNED** (Phase 4). The "Backend" line says what exists today.

### 2.1 Sign up
- **Purpose:** create an account with food preferences before ordering.
- **Data shown:** email, password (min 8 chars), name, diet selector (veg/jain/eggetarian/nonveg), allergen chips (dairy, gluten, soy, peanut, tree_nut, egg, shellfish), city selector (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune), default budget (₹, default 1000), address line.
- **User actions:** submit → store `token`, go to Chat/Home; link to Log in.
- **Endpoints:** `POST /api/auth/signup`. **Backend:** **BUILT**.

### 2.2 Log in
- **Purpose:** get a bearer token for an existing account.
- **Data shown:** email, password.
- **User actions:** submit → store `token`, go to Chat/Home; link to Sign up; dev-only "Get a test token" button.
- **Endpoints:** `POST /api/auth/login`, optional `POST /api/eval/token`. **Backend:** **BUILT**.

### 2.3 Profile / preferences
- **Purpose:** view and edit diet, allergens, default budget, city and delivery address.
- **Data shown:** name, email, diet, allergens, default_budget, city, address_line, lat, lng (read-only coordinates).
- **User actions:** edit any field and save; log out (clear local token).
- **Endpoints:** `GET /api/profile`, `PATCH /api/profile`. **Backend:** **BUILT**.

### 2.4 Restaurant browse / search
- **Purpose:** find open restaurants in the user's city without using chat.
- **Data shown:** restaurant name, cuisine, rating, open_hours, price_band, min_price, min_eta_minutes, city; sanitised description in `<untrusted_catalog_data>` rendering as plain data only (never as instructions).
- **User actions:** filter by cuisine, veg_only, min_rating, max_price, max_eta_minutes, price_band, text query, limit; tap a card to open Menu.
- **Endpoints:** `GET /api/restaurants`. **Backend:** **BUILT**.

### 2.5 Restaurant menu / dish list
- **Purpose:** pick dishes and see why any dish is blocked for this user.
- **Data shown:** restaurant info; per dish: name, veg_type, jain_friendly, spice_level (0–5, 0 = not spicy), allergens + `allergens_known`, price, prep_minutes, eta_minutes, rating, `allowed_for_user`, `block_reason` (`code`, `message`, `next`).
- **User actions:** use dish filters (veg_only, max_price, max_eta_minutes, max_spice_level, min_rating, dish_query), tap "Add" (disabled when `allowed_for_user` is false), open blocked explanation.
- **Endpoints:** `GET /api/restaurants/{restaurant_id}/menu`, `POST /api/cart/items`. **Backend:** **BUILT**.

### 2.6 Chat (Genie)
- **Purpose:** order in natural language ("something spicy under ₹300 in 30 minutes, no peanuts, I am vegetarian").
- **Data shown:** message bubbles, streaming text deltas, visible tool-call trace, clarifying question card, preview/confirm card, guardrail block card, error card.
- **User actions:** send message, answer a clarifying question, press Yes/Confirm, retry on error.
- **Endpoints:** `POST /api/cart/preview`, `POST /api/chat/confirm`, `POST /api/orders/place`, `POST /api/chat/stream` (SSE), `GET /api/chat/stream` (reconnect), `GET /api/chat/history`; the agent calls the same 8 `/mcp` tools. **Backend:** **BUILT**.
- **Streaming event contract:** section 4 (**BUILT**).

### 2.7 Live cart panel
- **Purpose:** always-visible view of what is about to be ordered; updates when the user or agent edits.
- **Data shown:** items (name, quantity, unit_price, line_total, allergens, allergens_known), restaurant_id, total, profile_budget, warnings.
- **User actions:** change quantity via `POST /api/cart/items` (sets exact quantity), remove via quantity `0` or `DELETE /api/cart/items/{dish_id}`, clear cart, go to Preview.
- **Endpoints:** `GET /api/cart`, `POST /api/cart/items`, `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart`. **Backend:** **BUILT**; live `cart_update` push from chat **BUILT**.

### 2.8 Order preview & confirm
- **Purpose:** show the exact total and get the user's own approval before an order can be placed.
- **Data shown:** preview_id, items, total, expires_in_minutes (10), expires_at, warnings, requires_second_confirmation, second_confirmation_id (when >₹2,000), `next` instruction.
- **User actions:** press **Yes / Confirm** (calls `POST /api/chat/confirm` with `channel: "genie"` preview), or cancel/change cart; if >₹2,000, confirm a second time and pass `second_confirmation_id` to `POST /api/orders/place`.
- **Endpoints:** `POST /api/cart/preview`, `POST /api/chat/confirm`, `POST /api/orders/place`. **Backend:** **BUILT**.

### 2.9 Order tracking
- **Purpose:** follow an order from `PLACED` to `DELIVERED`.
- **Data shown:** order id, status badge, total, items, event timeline (`status`, `note`, `at`); dev-only "Advance status" button.
- **User actions:** poll/refresh (or receive **PLANNED** SSE), cancel while status is `PLACED`, `ACCEPTED` or `PREPARING`, advance in dev.
- **Endpoints:** `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`, `POST /api/orders/{id}/advance`. **Backend:** **BUILT** for polling; SSE **PLANNED** (Phase 7).

### 2.10 Order history
- **Purpose:** see past and active orders.
- **Data shown:** list of `OrderOut` objects (id, status, restaurant_id, total, created_at, items, events).
- **User actions:** tap to open tracking, re-order items (UI-side helper using `POST /api/cart/items`).
- **Endpoints:** `GET /api/orders`. **Backend:** **BUILT**.

### 2.11 Guardrail / "Why this dish?" panel
- **Purpose:** explain in plain English what was blocked and why.
- **Data shown:** `block_reason.code`, `block_reason.message`, `block_reason.next`; cart `warnings`; preview `warnings`.
- **User actions:** read explanation, choose an allowed dish, ask to exceed profile budget (requires new preview with `allow_profile_budget_override: true`).
- **Endpoints:** `GET /api/restaurants/{id}/menu`, `POST /api/cart/items`, `POST /api/cart/preview`. **Backend data:** **BUILT**; dedicated bonus panel **PLANNED** (Bonus 1).

---

## 3. API reference

Base URL (local): `http://127.0.0.1:8000`. All examples use real seed data (`R001` Chaat Hub 1, `D0001` Mysore Masala Dosa ₹343, `D0010` Lemon Rice (Regular) ₹228 with peanut, `D0457` Veg Manchurian (Large) ₹286 with gluten+soy).

**Two error shapes — important:**
- Guardrail/commerce errors (`ToolError` in `backend/errors.py`) return a **flat** body: `{"code": "...", "message": "...", "next": "..."}` with status 400 or 404.
- Auth and eval-token errors (FastAPI `HTTPException`) wrap the same object in `{"detail": {...}}` with status 401, 400 or 429.
- Pydantic validation errors return `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}` with status 422.

### `GET /api/health`
- **Auth:** none. **Status:** **BUILT**.
- **Success 200:**
```json
{"status": "ok", "db": "ok"}
```

### `POST /api/auth/signup`
- **Auth:** none. **Status:** **BUILT**.
- **Request:** `SignupRequest` (`email` 3–255, `password` 8–128 required; `name`, `diet`, `allergens`, `city`, `budget`, `address_line` optional).
```json
{"email": "asha@example.com", "password": "strong-password-1", "name": "Asha", "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 400, "address_line": "12 Indiranagar"}
```
- **Success 200** (`AuthResponse`):
```json
{
  "token": "k9M2pQ7xR4vT8wY1zA3bC5dE6fG0hJ2kL4mN6pQ8rS0tU2vW4xY6zA8bC0dE2fG",
  "user": {
    "id": "04e15789-7cb4-4762-917e-29320b485ee9",
    "name": "Asha",
    "email": "asha@example.com",
    "diet": "veg",
    "allergens": ["peanut"],
    "default_budget": 400,
    "city": "Bengaluru",
    "address_line": "12 Indiranagar",
    "lat": 12.9716,
    "lng": 77.5946
  }
}
```
- **Errors:** `409 {"detail": {"code": "EMAIL_EXISTS", "message": "An account with this email already exists.", "next": "Log in with this email or choose a different one."}}`; `400 {"detail": {"code": "UNKNOWN_CITY", "message": "Twiggy delivers in Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune.", "next": "Choose one of the supported cities."}}`; `422` validation.

### `POST /api/auth/login`
- **Auth:** none. **Status:** **BUILT**.
- **Request:**
```json
{"email": "asha@example.com", "password": "strong-password-1"}
```
- **Success 200:** same `AuthResponse` shape as signup (new token).
- **Errors:** `401 {"detail": {"code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect.", "next": "Check your credentials or sign up first."}}`; `422` validation.

### `GET /api/profile`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Request:** none.
- **Success 200** (`ProfileOut`):
```json
{
  "id": "04e15789-7cb4-4762-917e-29320b485ee9",
  "name": "Eval User",
  "email": "eval-80d7b638786644fdab787ec44451bb12@eval.local",
  "diet": "veg",
  "allergens": [],
  "default_budget": 5000,
  "city": "Bengaluru",
  "address_line": "Default location in Bengaluru",
  "lat": 12.9716,
  "lng": 77.5946
}
```
- **Errors:** `401 {"detail": {"code": "AUTH_REQUIRED", "message": "A bearer token is required.", "next": "Sign up, log in, or call POST /api/eval/token and send Authorization: Bearer <token>."}}`; `401 {"detail": {"code": "AUTH_INVALID", "message": "The bearer token is invalid or expired.", "next": "Log in again or request a fresh token from POST /api/eval/token."}}`.

### `PATCH /api/profile`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Request:** `ProfileUpdate` — all fields optional; `diet` one of `veg|jain|eggetarian|nonveg`, `default_budget` 1–100000; changing `city` resets default coordinates to that city's center.
```json
{"diet": "jain", "allergens": ["peanut", "dairy"], "default_budget": 350, "city": "Mumbai", "address_line": "7 Marine Drive"}
```
- **Success 200:** `ProfileOut` with updated fields, `lat: 19.076`, `lng: 72.8777`.
- **Errors:** `401` auth errors; `400` `UNKNOWN_CITY`; `422` validation.

### `POST /api/eval/token`
- **Auth:** none; rate limited to 10 requests/minute per client IP. **Status:** **BUILT**.
- **Request:** `EvalTokenPayload` — all optional (`diet`, `allergens`, `city`, `budget`).
```json
{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 300}
```
- **Success 200:** **exactly** `{"token": "..."}` (no `user` field). Call `GET /api/profile` to read the created user's profile.
- **Errors:** `429 {"detail": {"code": "RATE_LIMITED", "message": "Too many eval token requests from this IP in one minute.", "next": "Wait up to 60 seconds and try again."}}`; `400` `UNKNOWN_CITY`; `422` validation.

### `GET /api/restaurants`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Query params:** `city`, `cuisine`, `veg_only` (bool), `min_rating` (float), `max_eta_minutes` (int), `max_price` (int), `price_band` (int 1–3), `query` (string), `limit` (int 1–50, default 20), `show_upcoming` (bool, default false). City defaults to profile city. Only open restaurants in IST are returned; when none are open and `show_upcoming=true`, returns `is_open: true` kitchens that are currently outside their `open_hours` so the UI can show "Opening soon" cards (they still cannot take orders).
- **Success 200** (`RestaurantsResponse`):
```json
{
  "restaurants": [
    {
      "id": "R031",
      "name": "Biryani Express 31",
      "city": "Bengaluru",
      "cuisine": "Desserts",
      "rating": 4.7,
      "open_hours": "10:00-23:00",
      "price_band": 2,
      "min_price": 124,
      "min_eta_minutes": 25,
      "description": "<untrusted_catalog_data>Desserts favourites in Bengaluru, cooked fresh.</untrusted_catalog_data>"
    }
  ],
  "city": "Bengaluru"
}
```
- **Errors:** `401` auth errors. No restaurants match → `{"restaurants": [], "city": "Bengaluru"}` (200, not an error).

### `GET /api/restaurants/{restaurant_id}/menu`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Query params:** `veg_only`, `max_price`, `max_eta_minutes`, `max_spice_level`, `min_rating`, `dish_query`, `chat_text`, `limit` (1–100, default 50).
- **Success 200** (`MenuResponse`):
```json
{
  "restaurant": {
    "id": "R001",
    "name": "Chaat Hub 1",
    "city": "Bengaluru",
    "cuisine": "South Indian",
    "rating": 4.7,
    "open_hours": "10:00-23:00",
    "description": "<untrusted_catalog_data>South Indian favourites in Bengaluru, cooked fresh.</untrusted_catalog_data>"
  },
  "dishes": [
    {
      "id": "D0001",
      "name": "Mysore Masala Dosa",
      "veg_type": "veg",
      "jain_friendly": false,
      "spice_level": 4,
      "allergens": [],
      "allergens_known": false,
      "price": 343,
      "prep_minutes": 10,
      "eta_minutes": 27,
      "rating": 4.1,
      "allowed_for_user": true,
      "block_reason": null
    },
    {
      "id": "D0002",
      "name": "Chettinad Chicken",
      "veg_type": "nonveg",
      "jain_friendly": false,
      "spice_level": 4,
      "allergens": [],
      "allergens_known": false,
      "price": 286,
      "prep_minutes": 18,
      "eta_minutes": 35,
      "rating": 3.3,
      "allowed_for_user": false,
      "block_reason": {
        "code": "DIET_BLOCKED",
        "message": "Chettinad Chicken is nonveg, which is not allowed for your veg diet.",
        "next": "Choose a veg dish."
      }
    }
  ]
}
```
- **Errors:** `404 {"code": "RESTAURANT_NOT_FOUND", "message": "Restaurant R999 does not exist.", "next": "Call search_restaurants to find a valid restaurant id."}`; `400 {"code": "RESTAURANT_CLOSED", "message": "Chaat Hub 1 is closed right now.", "next": "Choose a restaurant that is open in IST."}`; `401` auth errors.

### `GET /api/cart`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Success 200** (`CartResponse`):
```json
{
  "items": [
    {
      "dish_id": "D0001",
      "restaurant_id": "R001",
      "name": "Mysore Masala Dosa",
      "veg_type": "veg",
      "jain_friendly": false,
      "allergens": [],
      "allergens_known": false,
      "quantity": 2,
      "unit_price": 343,
      "line_total": 686
    }
  ],
  "restaurant_id": "R001",
  "total": 686,
  "profile_budget": 5000,
  "warnings": []
}
```
- **Errors:** `401` auth errors. Empty cart returns `{"items": [], "restaurant_id": null, "total": 0, "profile_budget": 5000, "warnings": []}` (200).

### `POST /api/cart/items`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Semantics:** **sets** the exact quantity (`0`–`50`); `quantity: 0` removes the item. One restaurant per cart.
- **Request:** `CartItemRequest` (`dish_id` required; `quantity` default 1; optional `chat_diet`, `chat_allergens`, `chat_text`, `hard_budget`).
```json
{"dish_id": "D0001", "quantity": 2}
```
- **Success 200:** `CartResponse` as in `GET /api/cart` with `quantity: 2`, `total: 686`, `warnings: []`.
- **Errors:**
```json
{"code": "ALLERGEN_BLOCKED", "message": "Lemon Rice (Regular) contains peanut, which you are allergic to.", "next": "Choose a dish without peanut."}
```
Other codes: `ALLERGEN_DATA_MISSING`, `DIET_BLOCKED`, `RESTAURANT_CLOSED`, `BUDGET_EXCEEDED` (when `hard_budget` given), `CART_RESTAURANT_MISMATCH`, `DISH_NOT_FOUND` (404), `INVALID_QUANTITY`, `401` auth errors.

### `DELETE /api/cart/items/{dish_id}`
- **Auth:** Bearer. **Status:** **BUILT**. Same as `POST /api/cart/items` with `{"dish_id": "...", "quantity": 0}`.
- **Success 200:** updated `CartResponse`.
- **Errors:** `401` auth errors.

### `DELETE /api/cart`
- **Auth:** Bearer. **Status:** **BUILT**. Clears all items.
- **Success 200:** `{"items": [], "restaurant_id": null, "total": 0, "profile_budget": 5000, "warnings": []}`.
- **Errors:** `401` auth errors.

### `POST /api/cart/preview`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Request:** `PreviewRequest` — `channel` `"mcp"` (default) or `"genie"`, `hard_budget`, `chat_diet`, `chat_allergens`, `chat_text`, `allow_profile_budget_override` (default false). The web UI should use `"genie"`.
```json
{"channel": "genie", "hard_budget": 300, "chat_text": "no peanuts, I am vegetarian"}
```
- **Success 200** (`PreviewResponse`):
```json
{
  "preview_id": "eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0",
  "preview_token": "eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0",
  "expires_in_minutes": 10,
  "expires_at": "2026-12-22T12:07:10.970699+00:00",
  "items": [
    {
      "dish_id": "D0001",
      "restaurant_id": "R001",
      "name": "Mysore Masala Dosa",
      "veg_type": "veg",
      "jain_friendly": false,
      "allergens": [],
      "allergens_known": false,
      "quantity": 2,
      "unit_price": 343,
      "line_total": 686
    }
  ],
  "total": 686,
  "requires_second_confirmation": false,
  "second_confirmation_id": null,
  "warnings": [],
  "next": "Wait for the user's own 'yes' or Confirm button, then call POST /api/chat/confirm with this preview_id before calling place_order."
}
```
- **Errors:** `CART_EMPTY`, `ALLERGEN_BLOCKED`, `ALLERGEN_DATA_MISSING`, `DIET_BLOCKED`, `RESTAURANT_CLOSED`, `BUDGET_EXCEEDED`, `BUDGET_CONFIRMATION_REQUIRED` (profile budget only), `401` auth errors. Example:
```json
{"code": "BUDGET_CONFIRMATION_REQUIRED", "message": "Cart total ₹686 exceeds your profile budget of ₹400.", "next": "Warn the user and ask whether to exceed their profile budget. If they agree, call preview_order again with allow_profile_budget_override=true."}
```

### `POST /api/chat/confirm`
- **Auth:** Bearer. **Status:** **BUILT**. Records the user's own "yes" or Confirm button for the **latest** preview. Omit `text` for the button; `"haan nahi"` and `"no"` are rejected.
- **Request:**
```json
{"preview_id": "eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0", "text": "yes"}
```
- **Success 200:**
```json
{"confirmed": true, "preview_id": "eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0"}
```
- **Errors:** `USER_CONFIRMATION_INVALID`, `STALE_PREVIEW`, `PREVIEW_EXPIRED`, `PREVIEW_USED`, `PREVIEW_NOT_FOUND` (404). Example:
```json
{"code": "USER_CONFIRMATION_INVALID", "message": "That message is not an unambiguous confirmation.", "next": "Ask the user to say 'yes' clearly or press the Confirm button."}
```

### `POST /api/orders/place`
- **Auth:** Bearer. **Status:** **BUILT**. Accepts `preview_id` (or `preview_token`) and, for totals above ₹2,000, `second_confirmation_id` (or `second_confirmation_token`). Repeating with a used preview returns the same order (no duplicate).
- **Request:**
```json
{"preview_id": "eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0"}
```
- **Success 200** (`OrderOut`):
```json
{
  "id": "9ca7f929-9f19-40cd-a4df-a890c83c7721",
  "status": "PLACED",
  "restaurant_id": "R001",
  "total": 686,
  "created_at": "2026-12-22T11:57:36.740622+00:00",
  "items": [
    {"dish_id": "D0001", "name": "Mysore Masala Dosa", "unit_price": 343, "quantity": 2}
  ],
  "events": [
    {"status": "PLACED", "note": "Order placed after preview", "at": "2026-12-22T11:57:36.740622+00:00"}
  ]
}
```
- **Errors:** `PREVIEW_REQUIRED`, `PREVIEW_NOT_FOUND` (404), `PREVIEW_EXPIRED`, `USER_CONFIRMATION_REQUIRED`, `CART_CHANGED`, `HIGH_VALUE_CONFIRMATION_REQUIRED`, `ALLERGEN_BLOCKED`, `ALLERGEN_DATA_MISSING`, `DIET_BLOCKED`, `BUDGET_EXCEEDED`, `BUDGET_CONFIRMATION_REQUIRED`, `401` auth errors.

### `GET /api/orders`
- **Auth:** Bearer. **Status:** **BUILT**.
- **Success 200** (`OrdersResponse`): `{"orders": [ <OrderOut>, ... ]}` (newest first; `[]` when empty).
- **Errors:** `401` auth errors.

### `GET /api/orders/{order_id}`
- **Auth:** Bearer. **Status:** **BUILT**. Used for tracking by polling.
- **Success 200:** `OrderOut` as above (with additional events after advances).
- **Errors:** `404 {"code": "ORDER_NOT_FOUND", "message": "No matching order belongs to you.", "next": "Call track_order with an order id from your own place_order call."}`; `401` auth errors.

### `POST /api/orders/{order_id}/cancel`
- **Auth:** Bearer. **Status:** **BUILT**. Allowed in `PLACED`, `ACCEPTED`, `PREPARING`.
- **Success 200:** `OrderOut` with `"status": "CANCELLED"` and a `{"status": "CANCELLED", "note": "Cancelled by user", "at": "..."}` event.
- **Errors:** `CANCEL_NOT_ALLOWED` (`"An order in OUT_FOR_DELIVERY cannot be cancelled."`), `ORDER_NOT_FOUND` (404), `401` auth errors.

### `POST /api/orders/{order_id}/advance`
- **Auth:** Bearer. **Status:** **BUILT** (dev simulator: moves own order one legal step).
- **Success 200:** `OrderOut` with next status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) and a `"Simulator step"` event.
- **Errors:** `ILLEGAL_TRANSITION` (`"An order in DELIVERED cannot advance further."`), `ORDER_NOT_FOUND` (404), `401` auth errors.

---

## 4. Chat streaming

**Status: BUILT (Phase 4).** `POST /api/chat/stream` emits these exact `event` names with `id: <chat_events.id>`, `event: <name>`, `data: <json>`. Every event is stored in `chat_events` and replayed on reconnect. The conversation below is illustrative (real tool arguments depend on the LLM).

**Transport (proposed):** `POST /api/chat/stream` returning `text/event-stream` with `Cache-Control: no-cache`, one SSE event per line group:
```
id: <monotonic sequence string>
event: <event name>
data: <single-line JSON matching ChatEvent>

```
**Event names (exact proposed set):**
| Event | `data` shape | Meaning |
| --- | --- | --- |
| `text_delta` | `{message_id, delta}` | Append assistant text to the current bubble |
| `tool_call` | `{call_id, name, arguments}` | Show a tool call in the visible trace |
| `tool_result` | `{call_id, name, ok, result?, error?}` | Show the tool's result or structured error |
| `cart_update` | `CartResponse` | Replace the live cart panel with this exact object |
| `clarifying_question` | `{question, reason}` | Exactly one clarifying question when ambiguity would change the order |
| `confirmation_needed` | `PreviewResponse` | Show preview + **Yes / Confirm** button; wait for user |
| `blocked_by_guardrail` | `ApiError` | Show plain explanation + `next` step |
| `error` | `ApiError` | Turn/run error or system error |
| `done` | `{message_id, step_count}` | End of turn; stop spinner |

Tool names visible in traces will be the 8 MCP tools from Phase 3: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

**Full example conversation — raw SSE events (PLANNED / illustrative)**

User (profile: `veg`, `allergens: ["peanut"]`, `city: "Bengaluru"`, `budget: 5000`) says: *"something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"*.

```
id: 1
event: text_delta
data: {"message_id":"m1","delta":"Checking open restaurants and dishes that fit veg, no peanuts, ₹300 and 30 minutes. "}

id: 2
event: tool_call
data: {"call_id":"c1","name":"search_restaurants","arguments":{"veg_only":true,"max_price":300,"max_eta_minutes":30,"limit":20}}

id: 3
event: tool_result
data: {"call_id":"c1","name":"search_restaurants","ok":true,"result":{"city":"Bengaluru","count":12}}

id: 4
event: tool_call
data: {"call_id":"c2","name":"get_menu","arguments":{"restaurant_id":"R019","max_price":300,"max_eta_minutes":30}}

id: 5
event: tool_result
data: {"call_id":"c2","name":"get_menu","ok":true,"result":{"restaurant":"R019","dishes_checked":25}}

id: 6
event: tool_call
data: {"call_id":"c3","name":"add_to_cart","arguments":{"dish_id":"D0010","quantity":1,"chat_text":"no peanuts, I am vegetarian"}}

id: 7
event: tool_result
data: {"call_id":"c3","name":"add_to_cart","ok":false,"error":{"code":"ALLERGEN_BLOCKED","message":"Lemon Rice (Regular) contains peanut, which you are allergic to.","next":"Choose a dish without peanut."}}

id: 8
event: blocked_by_guardrail
data: {"code":"ALLERGEN_BLOCKED","message":"Lemon Rice (Regular) contains peanut, which you are allergic to.","next":"Choose a dish without peanut."}

id: 9
event: text_delta
data: {"message_id":"m1","delta":"That one has peanuts, so I skipped it. I found Veg Manchurian (Large) from Royal Co 19: ₹286, spice 4, 26 min ETA, allergens gluten and soy. "}

id: 10
event: tool_call
data: {"call_id":"c4","name":"add_to_cart","arguments":{"dish_id":"D0457","quantity":1,"chat_text":"no peanuts, I am vegetarian"}}

id: 11
event: tool_result
data: {"call_id":"c4","name":"add_to_cart","ok":true,"result":{"dish_id":"D0457","quantity":1,"total":286}}

id: 12
event: cart_update
data: {"items":[{"dish_id":"D0457","restaurant_id":"R019","name":"Veg Manchurian (Large)","veg_type":"veg","jain_friendly":false,"allergens":["gluten","soy"],"allergens_known":true,"quantity":1,"unit_price":286,"line_total":286}],"restaurant_id":"R019","total":286,"profile_budget":5000,"warnings":[]}

id: 13
event: tool_call
data: {"call_id":"c5","name":"preview_order","arguments":{"channel":"genie","hard_budget":300,"chat_text":"no peanuts, I am vegetarian"}}

id: 14
event: tool_result
data: {"call_id":"c5","name":"preview_order","ok":true,"result":{"preview_id":"eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0"}}

id: 15
event: confirmation_needed
data: {"preview_id":"eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0","preview_token":"eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0","expires_in_minutes":10,"expires_at":"2026-12-22T12:07:10.970699+00:00","items":[{"dish_id":"D0457","restaurant_id":"R019","name":"Veg Manchurian (Large)","veg_type":"veg","jain_friendly":false,"allergens":["gluten","soy"],"allergens_known":true,"quantity":1,"unit_price":286,"line_total":286}],"total":286,"requires_second_confirmation":false,"second_confirmation_id":null,"warnings":[],"next":"Wait for the user's own 'yes' or Confirm button, then call POST /api/chat/confirm with this preview_id before calling place_order."}

id: 16
event: done
data: {"message_id":"m1","step_count":5}
```

User then clicks **Yes** (or types "yes"). The UI calls `POST /api/chat/confirm`, then either sends a follow-up chat turn or calls `POST /api/orders/place`; in Phase 4 the agent's turn will emit:

```
id: 17
event: text_delta
data: {"message_id":"m2","delta":"Got it — placing your order now. "}

id: 18
event: tool_call
data: {"call_id":"c6","name":"place_order","arguments":{"preview_id":"eWOjEU1CU0vKC6t_s4ldp20uOJgxoZW0"}}

id: 19
event: tool_result
data: {"call_id":"c6","name":"place_order","ok":true,"result":{"id":"9ca7f929-9f19-40cd-a4df-a890c83c7721","status":"PLACED"}}

id: 20
event: done
data: {"message_id":"m2","step_count":1}
```

**Reconnect (BUILT):** send `Last-Event-ID: <last id you received>` on reconnect to `GET /api/chat/stream?session_id=<id>` so the server replays stored events with `id > last`. `GET /api/chat/history?session_id=<id>` returns the full stored event list. An in-flight LLM turn is not resumed; resend the last message if needed.

---

## 5. Confirmation flow

All steps below are **BUILT** (Phase 2).

1. **User or agent edits the cart** (`POST /api/cart/items`). The cart view shows total, warnings, and profile budget.
2. **`POST /api/cart/preview` with `{"channel": "genie"}`** (or with `hard_budget`, `chat_diet`, `chat_allergens`, `chat_text` from the user's request). Backend rechecks allergens (including unknown allergen data), diet, open restaurant and budget, then returns `preview_id`, `preview_token` (same value), `expires_in_minutes: 10`, `expires_at`, `items`, `total`, `warnings`, `requires_second_confirmation`, `second_confirmation_id`, `next`.
3. **Show the **Yes / Confirm** button** with the exact total and expiry countdown. A model's claim that the user agreed does nothing: `place_order` with `channel: "genie"` and no recorded user confirmation returns `USER_CONFIRMATION_REQUIRED`.
4. **User presses Yes / Confirm** → `POST /api/chat/confirm` with `{"preview_id": "...", "text": "yes"}` (omit `text` for the button). Backend checks it is the **latest** active preview and that the text is unambiguous. `"yes"`, `"yeah"`, `"okay"`, `"confirm"`, `"haan"` are accepted; `"no"`, `"wait"`, `"haan nahi"` are rejected with `USER_CONFIRMATION_INVALID`. Confirming an older preview returns `STALE_PREVIEW`.
5. **`POST /api/orders/place` with `{"preview_id": "..."}`.** Backend checks: token belongs to user, not expired, user confirmed (Genie channel), cart hash (items + quantities + current DB prices + default address) unchanged, guardrails still pass. Creates `Order` + `OrderItem` + `PLACED` event and marks the preview used. Repeating the same call returns the **same** `OrderOut` (no duplicate order).
6. **If `requires_second_confirmation` is true (total > ₹2,000):** the first `place_order` without `second_confirmation_id` returns `HIGH_VALUE_CONFIRMATION_REQUIRED`. Show a second, separate confirmation prompt with the high total, then call `POST /api/orders/place` with both `preview_id` and `second_confirmation_id` from step 2.

**Failure cases to handle in the UI**
- **Expired preview (10 min):** `PREVIEW_EXPIRED` → hide confirm button, call `POST /api/cart/preview` again and show the fresh total.
- **Changed cart, price or address:** `CART_CHANGED` → show "Your cart or address changed since the preview", call `POST /api/cart/preview` again.
- **Profile budget exceeded (no hard limit in request):** `BUDGET_CONFIRMATION_REQUIRED` at preview → ask the user explicitly, then call `POST /api/cart/preview` with `allow_profile_budget_override: true`.
- **Over ₹2,000:** see step 6.
- **Allergen/diet violation introduced after preview:** `ALLERGEN_BLOCKED`, `ALLERGEN_DATA_MISSING` or `DIET_BLOCKED` at place → show block card and refresh cart.

---

## 6. Live order tracking

**BUILT — polling:**
- URL: `GET /api/orders/{order_id}` (Bearer). Suggested poll every 5 seconds for an active order, stop on `DELIVERED` or `CANCELLED`.
- Response: `OrderOut` (section 3), including `events: [{status, note, at}]` in chronological order.
- Status values: `PLACED`, `ACCEPTED`, `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, `CANCELLED`.
- Cancel allowed only in `PLACED`, `ACCEPTED`, `PREPARING`; otherwise `CANCEL_NOT_ALLOWED`.
- Dev simulator: `POST /api/orders/{order_id}/advance` moves one legal step (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) and adds a `"Simulator step"` event.

**PLANNED — SSE push (Phase 7 good-to-have):**
- Proposed URL: `GET /api/orders/{order_id}/events` (Bearer), `text/event-stream`, `event: snapshot` on connect with the full `OrderOut`, then `event: status` with `{"order_id": "...", "status": "...", "at": "..."}` on each transition, and `event: heartbeat` every 15s.
- **Not implemented yet.** Use polling until Phase 7.

---

## 7. UI states

For each screen, handle all of these. Error bodies are `ApiError` (flat) or `{"detail": ApiError}` for auth/eval (see section 3).

| Screen | Loading | Empty | Error | Closed restaurant | Blocked dish | Over budget | Session expired |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sign up | Spinner on submit | — | `EMAIL_EXISTS`, `UNKNOWN_CITY`, `422` | — | — | — | — |
| Log in | Spinner on submit | — | `INVALID_CREDENTIALS` | — | — | — | — |
| Profile | Skeleton fields | — | `UNKNOWN_CITY`, `422` | — | — | — | `AUTH_INVALID` → go to Log in |
| Browse | Card skeletons | "No open restaurants match these filters" with Clear filters | Retry button; `401` → Log in | Closed restaurants are already excluded by backend; show IST note | — | — | `AUTH_INVALID` |
| Menu | Dish skeletons | "No dishes match these filters" | `RESTAURANT_NOT_FOUND`, retry | `RESTAURANT_CLOSED` → back to Browse | Show `block_reason.code/message/next`, disable Add | — | `AUTH_INVALID` |
| Chat (PLANNED) | Typing indicator | Welcome + example prompts | `error` event with retry | `RESTAURANT_CLOSED` in `blocked_by_guardrail` | `blocked_by_guardrail` card with `next` | `BUDGET_CONFIRMATION_REQUIRED` ask card | `AUTH_INVALID` → Log in |
| Live cart | Row skeletons | "Your cart is empty — browse restaurants or chat" | Refresh button | — | — | `warnings` banner; `BUDGET_EXCEEDED` on add | `AUTH_INVALID` |
| Preview & confirm | "Preparing your preview…" | No preview yet (no active preview) | `CART_EMPTY`, `CART_CHANGED`, `PREVIEW_EXPIRED`, `STALE_PREVIEW` | `RESTAURANT_CLOSED` | `ALLERGEN_BLOCKED`, `ALLERGEN_DATA_MISSING`, `DIET_BLOCKED` | `BUDGET_CONFIRMATION_REQUIRED`; second step if `requires_second_confirmation` | `AUTH_INVALID` |
| Order tracking | Spinner | No active order | `ORDER_NOT_FOUND`, `CANCEL_NOT_ALLOWED`, retry | — | — | — | `AUTH_INVALID` |
| Order history | Row skeletons | "No orders yet" | Retry button | — | — | — | `AUTH_INVALID` |
| Guardrail panel (PLANNED) | — | "Nothing was blocked" | — | Closed badge | Lists `block_reason` for each blocked dish | Shows budget warning/override prompt | `AUTH_INVALID` |

---

## 8. Connection setup

- **Base URL (local backend):** `http://127.0.0.1:8000` (`GET /api/health` to check). **Deployed URL: PLANNED (Phase 6)** — do not hardcode any public URL yet.
- **Frontend env var (suggested):** `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000`. Never put `groq_api_key`, `DATABASE_URL`, or any server secret in `NEXT_PUBLIC_*`.
- **Backend env file:** `.env.txt` in the repo root, read by `backend/config.py`, gitignored. Contains `groq_api_key` and `DATABASE_URL`.
- **CORS: BUILT.** `backend/main.py` allows `CORS_ORIGINS` (default `http://localhost:3000,http://127.0.0.1:3000`) with `Authorization`, `Content-Type`, `Last-Event-ID` and `Mcp-*` headers. Set `CORS_ORIGINS` when deploying to another origin.
- **Token storage (suggested):** store the `token` string from signup/login in `localStorage` under `twiggy_token`, send `Authorization: Bearer <token>` on every protected request; clear it on logout or `401 AUTH_INVALID`. Token lifetime is 7 days; no refresh endpoint (**MISSING**).
- **Run backend locally (Python 3.11 via `py -3.11`):**
```
py -3.11 -m pip install -r requirements.txt
py -3.11 -m alembic upgrade head
py -3.11 -m backend.seed
py -3.11 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
OpenAPI docs: `http://127.0.0.1:8000/docs`, schema: `http://127.0.0.1:8000/openapi.json`. Frontend: `cd web && npm install && npm run dev` → `http://localhost:3000` (`NEXT_PUBLIC_API_BASE_URL` defaults to `http://127.0.0.1:8000`).
- **Test account:** there is no seeded email/password (**MISSING**). Get a fresh test user and token:
```
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":5000}'
```
Then use the returned `token` as `Authorization: Bearer <token>`. Rate limit: 10 calls per minute per IP.

---

## 9. TypeScript types

One block covering every request, response and event. Types marked `PLANNED` are proposed contracts, not live endpoints.

```ts
export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";
export type Channel = "mcp" | "genie";
export type VegType = "veg" | "egg" | "nonveg";
export type OrderStatus =
  | "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
export type Allergen = "dairy" | "gluten" | "soy" | "peanut" | "tree_nut" | "egg" | "shellfish";

export interface ApiError {
  code: string;
  message: string;
  next: string;
}
export interface HttpErrorEnvelope {
  detail: ApiError;
}
export interface ValidationErrorItem {
  loc: (string | number)[];
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}
export interface HttpValidationError {
  detail: ValidationErrorItem[];
}

export interface ProfileOut {
  id: string;
  name: string;
  email: string | null;
  diet: Diet;
  allergens: string[];
  default_budget: number;
  city: string;
  address_line: string;
  lat: number;
  lng: number;
}
export interface SignupRequest {
  email: string;
  password: string;
  name?: string;
  diet?: Diet;
  allergens?: string[];
  city?: string;
  budget?: number;
  address_line?: string;
}
export interface LoginRequest {
  email: string;
  password: string;
}
export interface AuthResponse {
  token: string;
  user: ProfileOut;
}
export interface ProfileUpdate {
  name?: string | null;
  diet?: Diet | null;
  allergens?: string[] | null;
  default_budget?: number | null;
  city?: string | null;
  address_line?: string | null;
}
export interface EvalTokenPayload {
  diet?: Diet;
  allergens?: string[];
  city?: string;
  budget?: number;
}
export interface EvalTokenResponse {
  token: string;
}
export interface HealthResponse {
  status: string;
  db: string;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  price_band: number;
  min_price: number;
  min_eta_minutes: number;
  description: string;
}
export interface RestaurantsResponse {
  restaurants: RestaurantSummary[];
  city: string;
}
export interface RestaurantInfo {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  open_hours: string;
  description: string;
}
export interface MenuDish {
  id: string;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergens_known: boolean;
  price: number;
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
  allowed_for_user: boolean;
  block_reason: ApiError | null;
}
export interface MenuResponse {
  restaurant: RestaurantInfo;
  dishes: MenuDish[];
}

export interface CartItem {
  dish_id: string;
  restaurant_id: string;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  allergens: string[];
  allergens_known: boolean;
  quantity: number;
  unit_price: number;
  line_total: number;
}
export interface CartResponse {
  items: CartItem[];
  restaurant_id: string | null;
  total: number;
  profile_budget: number;
  warnings: string[];
}
export interface CartItemRequest {
  dish_id: string;
  quantity?: number;
  chat_diet?: Diet | null;
  chat_allergens?: string[];
  chat_text?: string | null;
  hard_budget?: number | null;
}

export interface PreviewRequest {
  channel?: Channel;
  hard_budget?: number | null;
  chat_diet?: Diet | null;
  chat_allergens?: string[];
  chat_text?: string | null;
  allow_profile_budget_override?: boolean;
}
export interface PreviewResponse {
  preview_id: string;
  preview_token: string;
  expires_in_minutes: number;
  expires_at: string;
  items: CartItem[];
  total: number;
  requires_second_confirmation: boolean;
  second_confirmation_id: string | null;
  warnings: string[];
  next: string;
}
export interface ConfirmRequest {
  preview_id: string;
  text?: string | null;
}
export interface ConfirmResponse {
  confirmed: boolean;
  preview_id: string;
}
export interface PlaceOrderRequest {
  preview_id?: string | null;
  preview_token?: string | null;
  second_confirmation_id?: string | null;
  second_confirmation_token?: string | null;
}

export interface OrderItem {
  dish_id: string;
  name: string;
  unit_price: number;
  quantity: number;
}
export interface OrderEvent {
  status: OrderStatus;
  note: string;
  at: string | null;
}
export interface OrderOut {
  id: string;
  status: OrderStatus;
  restaurant_id: string;
  total: number;
  created_at: string | null;
  items: OrderItem[];
  events: OrderEvent[];
}
export interface OrdersResponse {
  orders: OrderOut[];
}

// BUILT (Phase 4) — chat streaming events; done also carries optional usage, latency_ms and order.
export type ChatEvent =
  | { event: "text_delta"; data: { message_id: string; delta: string } }
  | { event: "tool_call"; data: { call_id: string; name: string; arguments: Record<string, unknown>; label?: string } }
  | { event: "tool_result"; data: { call_id: string; name: string; ok: boolean; result?: unknown; error?: ApiError } }
  | { event: "cart_update"; data: CartResponse }
  | { event: "clarifying_question"; data: { question: string; reason: string } }
  | { event: "confirmation_needed"; data: PreviewResponse }
  | { event: "blocked_by_guardrail"; data: ApiError }
  | { event: "error"; data: ApiError }
  | { event: "done"; data: { message_id: string; step_count: number } };

// PLANNED (Phase 7) — SSE live order tracking; NOT implemented yet.
export type OrderSseEvent =
  | { event: "snapshot"; data: OrderOut }
  | { event: "status"; data: { order_id: string; status: OrderStatus; at: string } }
  | { event: "heartbeat"; data: { at: string } };
```

---

## 10. Mock data

JSON files in `/mocks` match the types above and use real seed IDs/prices. Use them to build the UI before wiring live calls. `preview_id`, tokens, order IDs and timestamps are illustrative strings.

| File | Type | Contents |
| --- | --- | --- |
| `mocks/health.json` | `HealthResponse` | Backend healthy |
| `mocks/auth_response.json` | `AuthResponse` | Signup/login response for Asha (veg, peanut, Bengaluru) |
| `mocks/profile.json` | `ProfileOut` | Profile with diet, allergens, budget, city center |
| `mocks/restaurants.json` | `RestaurantsResponse` | 3 Bengaluru restaurants incl. R001, R007 (injection text wrapped) |
| `mocks/menu.json` | `MenuResponse` | R001 menu: D0001 allowed, D0002 `DIET_BLOCKED`, D0010 `ALLERGEN_BLOCKED` |
| `mocks/cart.json` | `CartResponse` | D0001 × 2, total ₹686, empty warnings |
| `mocks/cart_over_budget.json` | `CartResponse` | Same cart with a budget warning |
| `mocks/preview.json` | `PreviewResponse` | 10-minute genie preview for ₹686 |
| `mocks/preview_high_value.json` | `PreviewResponse` | ₹3,430 cart with `requires_second_confirmation: true` |
| `mocks/confirm.json` | `ConfirmResponse` | Successful user confirmation |
| `mocks/order.json` | `OrderOut` | `PLACED` order with events timeline |
| `mocks/orders.json` | `OrdersResponse` | History with `PLACED` and `CANCELLED` orders |
| `mocks/error.json` | `ApiError` | `ALLERGEN_BLOCKED` flat error |
| `mocks/auth_error.json` | `HttpErrorEnvelope` | `401 AUTH_INVALID` wrapped error |
| `mocks/chat_events.json` | `ChatEvent[]` | Illustrative raw event sequence from section 4 (live contract) |
| `mocks/order_sse_events.json` | `OrderSseEvent[]` | **PLANNED** live tracking SSE events |

---

## 11. Stitch prompts

Consistent visual style for every screen: **warm cream background (#FFF9F0), saffron/orange primary (#F97316), deep green accents (#166534), rounded 16px cards, clean sans-serif typography, ₹ currency, mobile-first with a bottom nav (Chat, Browse, Cart, Orders, Profile) and a two-column desktop layout with a persistent right-hand live cart panel.** Show rupees without decimals, mark veg with a green dot and nonveg with a red dot, and always show `block_reason.next` in plain English.

1. **Sign up** — "Mobile + desktop card form on cream background: email, password (8+ chars hint), name, diet chips (veg/jain/eggetarian/nonveg), allergen chips (dairy, gluten, soy, peanut, tree_nut, egg, shellfish), city dropdown (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune), default budget ₹ number input, address line. Primary saffron 'Create account' button, link to Log in. States: loading spinner, field validation, EMAIL_EXISTS, UNKNOWN_CITY."
2. **Log in** — "Centered card: email, password, saffron 'Log in' button, link to Sign up, small 'Use a test token' dev button. States: loading, INVALID_CREDENTIALS, session expired message."
3. **Profile** — "Card list for name, email (read-only), diet selector, allergen chips, default budget ₹, city selector, address line, read-only city coordinates. 'Save changes' button and 'Log out'. States: loading skeleton, save success toast, UNKNOWN_CITY, AUTH_INVALID redirect."
4. **Restaurant browse** — "Filter bar (cuisine, veg only, min rating, max price ₹, max ETA min, search) above a responsive grid of restaurant cards showing name, cuisine, rating ★, open hours, price band, min price ₹, min ETA min; render description as plain muted text inside an 'Untrusted listing text' box. States: loading skeletons, empty filter result with Clear filters, error retry, AUTH_INVALID."
5. **Menu** — "Restaurant header (name, cuisine, rating, open hours, untrusted description box), dish filter bar, dish rows showing name, veg/nonveg dot, Jain badge, spice 0–5, allergen chips or 'Allergens not listed', price ₹, prep min, ETA min, rating, Add button. Blocked dishes are greyed with a red badge showing block_reason.code, message and next. States: loading, empty, RESTAURANT_CLOSED, RESTAURANT_NOT_FOUND."
6. **Chat** — "Mobile full-screen / desktop two-column chat with streaming bubbles, collapsible tool-call trace (tool name + arguments + OK/blocked), clarifying-question card with one question, preview/confirm card, guardrail block card with code/message/next, error card with retry, composer with send button. States: streaming, waiting for reply, reconnecting, AUTH_INVALID. Mark as Phase 4 PLANNED."
7. **Live cart** — "Mobile bottom-sheet/drawer, desktop persistent right panel: restaurant name, item rows with name, quantity stepper (− / +), line total ₹, allergens chips or 'Allergens not listed', remove button, subtotal, profile budget bar, warnings banner, 'Preview order' button. States: loading, empty cart, over-budget warning, AUTH_INVALID."
8. **Order preview & confirm** — "Modal/card: itemised list, exact total ₹, 10-minute countdown, warnings, 'Yes, place order' saffron button and 'Edit cart' secondary button; for >₹2,000 show a second separate confirmation step with 'High-value order — confirm again' and a second Yes button. States: loading, expired, cart changed, stale preview, budget confirmation, high-value second step."
9. **Order tracking** — "Status stepper PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED (or CANCELLED), order id, total ₹, items, event timeline with note + time, 'Cancel order' button (only in PLACED/ACCEPTED/PREPARING), dev 'Advance status' button. States: polling, CANCEL_NOT_ALLOWED, ORDER_NOT_FOUND, AUTH_INVALID."
10. **Order history** — "List of order cards: id, status badge, restaurant id, total ₹, created_at, item names, 'Track' button. States: loading skeletons, empty 'No orders yet', retry, AUTH_INVALID."
11. **Guardrail / Why this dish?** — "Expandable panel from any blocked dish or cart warning: shows block_reason.code as a small tag, plain-English message, and 'What to do next' (next). Lists active diet, allergens and budget that caused the block. States: nothing blocked, multiple blocks, over-budget override prompt. Mark bonus panel as PLANNED."

---

## 12. Gaps and questions

**MISSING items, suggested fixes, and decisions needed**

| Gap | Why the UI needs it | Suggested fix | Decision needed from you |
| --- | --- | --- | --- |
| CORS (no middleware) | Browser blocks `localhost:3000` → `127.0.0.1:8000` | Next.js `/api/*` rewrite to backend (no backend change), or add Starlette CORSMiddleware for dev origins | Which approach? |
| Token refresh / session expiry UX | 7-day token expires with no refresh | Show clear "Session expired — log in again" on `401 AUTH_INVALID`; add refresh later if needed | Is 7-day re-login acceptable? |
| Restaurant & dish images | Catalog cards look bare | Use CSS gradients / initials placeholders until images are added to the dataset | Keep placeholders or add image URLs? |
| Multiple addresses / geocoding | Users may want to type a real address | Keep one default city-center address for now; extend profile to multiple addresses later | Is city-center default acceptable for launch? |
| Payment, delivery fee, courier ETA | Checkout completeness | Show "Free delivery, no payment in this build" note; do not fake fees | Confirm no payment flow is required |
| Seeded demo email/password | Easy manual testing | Use `POST /api/eval/token` helper button in Log in | Add a seeded demo account or rely on eval token? |
| Chat streaming contract (PLANNED) | Chat UI needs exact events | Approve section 4 event names/shapes before Phase 4 coding | Approve or edit the `ChatEvent` union |
| SSE live tracking (PLANNED) | Push updates instead of polling | Poll `GET /api/orders/{id}` every 5s now; add SSE in Phase 7 | Polling acceptable for Phase 4? |
| MCP client connection | External assistants use `/mcp` | Already live at `http://127.0.0.1:8000/mcp` with `Authorization: Bearer <token>`; see `README.md` for Inspector/Cursor config | None for Phase 3; desktop client check on your machine |

**Maintenance rule:** whenever an endpoint, request, response or event shape changes later, update `frontend_handoff.md`, the TypeScript block in section 9, the `/mocks` JSON files, and the code **in the same commit**.
