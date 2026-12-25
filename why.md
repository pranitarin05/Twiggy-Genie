# Twiggy Genie in plain English

## Phase 1 features

### Seeded catalog with exact dataset IDs
What it does: Loads 120 restaurants and 3,000 dishes from `data/*.json` into Postgres, keeping IDs like R001 and D0001 unchanged.
Why we are adding it: Every hidden test and tool call refers to these IDs; the catalog also carries the tricky cases (closed shops, missing allergen data, injected descriptions).
Which requirement or points it covers: Commerce dataset, prompt-injection tests, allergen-missing rule, ETA source coordinates.
How it works in 3 lines: `backend/seed.py` reads the JSON files, checks which IDs already exist, and bulk-inserts the missing rows once. Allergen labels are lowercased and normalised; an empty allergen list is stored as unknown.
What would go wrong without it: Tools would return made-up restaurants or prices, and hidden tests using R001/D0001 would fail.

### Accounts, profile and hashed passwords
What it does: Lets a person sign up, log in, and read or update their address, diet, allergens and default budget.
Why we are adding it: Every cart and order belongs to one user, and the safety rules need a trusted profile that the model cannot edit.
Which requirement or points it covers: Auth and profile (diet: veg, jain, eggetarian, nonveg; allergens; default budget; address).
How it works in 3 lines: Passwords are turned into salted PBKDF2 hashes and never stored as readable text. Login issues a random bearer token whose SHA-256 hash is saved in the database. Profile endpoints read only the user behind that token.
What would go wrong without it: Anyone could act as someone else, or the LLM could change a user's allergies to bypass a block.

### Eval token endpoint
What it does: `POST /api/eval/token` creates a fresh test user with the requested diet, allergens, city and budget, and returns a bearer token usable by the MCP server.
Why we are adding it: Automated evaluators need a cheap, isolated user per sample intent without going through signup.
Which requirement or points it covers: Hidden eval contract and rate limiting.
How it works in 3 lines: It checks the caller's IP against a 10-per-minute database counter, creates a unique user with a default address at the city center, and stores a hashed token. It returns exactly `{"token": "..."}`.
What would go wrong without it: Evals could not get per-user tokens, or an unrestricted endpoint could be abused to flood the database.

### Config and secret hygiene
What it does: Reads `.env.txt` for the database URL and Groq key without printing them, and keeps the file out of git.
Why we are adding it: The repository is public and a real key plus database URL are already on disk.
Which requirement or points it covers: No secrets in git; `.env.example` kept current.
How it works in 3 lines: `backend/config.py` reads simple `KEY=value` lines, strips quotes and an unsupported query flag, and exposes typed settings. `.gitignore` excludes `.env.txt`; `.env.example` has placeholders only.
What would go wrong without it: Pushing the repo would leak the Groq key and database password immediately.

## Phase 2 features

### Search, menu and delivery ETA
What it does: Lists open restaurants and dishes with filters for cuisine, veg, price, rating and ETA, and shows why a dish is blocked for you.
Why we are adding it: Users need to find food that arrives on time and fits their diet and allergies before anything enters the cart.
Which requirement or points it covers: Commerce filters, ETA formula, IST opening hours, prompt-injection hygiene.
How it works in 3 lines: `backend/eta.py` adds prep minutes to haversine travel time at 30 km/h and checks `open_hours` in IST (including overnight ranges). `backend/commerce.py` filters open restaurants and dishes and asks `backend/guardrails.py` for per-dish `block_reason`. Descriptions and names are sanitised and wrapped in `<untrusted_catalog_data>` tags by `backend/sanitize.py`.
What would go wrong without it: Closed or too-slow restaurants would take orders, injected descriptions would be read as instructions, and users could not tell why a dish is unavailable.

### Cart, preview, place and order lifecycle
What it does: Lets a user set item quantities, remove items with quantity 0, preview an itemised total, place an order only with a valid preview, track it and cancel it before dispatch.
Why we are adding it: Every order needs an exact, user-approved total that cannot be changed after approval.
Which requirement or points it covers: Cart updates/removal within the listed tools, one-time preview, lifecycle PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED, cancellation rule, no duplicate orders.
How it works in 3 lines: `backend/commerce.py` sets exact quantities and reads prices from the database, never the client. `preview_order` stores a random 10-minute token bound to a hash of the user, cart, prices and address; `place_order` rechecks that hash and returns the existing order on repeat calls. `advance_order` moves one legal step at a time and logs each step in `order_events`.
What would go wrong without it: A cart could be edited after approval, the same click could place two orders, or an order could jump straight to DELIVERED.

### Guardrails in one backend service
What it does: Blocks unsafe dishes at add, preview and place using allergens (profile + chat + missing-data rule), diet (stricter of profile and chat wins), budget (hard limit or warn-and-ask), high-value second confirmation and the Genie user "yes" gate.
Why we are adding it: Safety cannot depend on a system prompt or on the LLM remembering a constraint in a long conversation.
Which requirement or points it covers: All guardrail requirements, isolation between users, prompt-injection resistance.
How it works in 3 lines: `backend/guardrails.py` extracts allergens and diet from chat text with deterministic code, checks structured dish columns, and raises `ToolError` with `code`, `message` and `next`. `POST /api/chat/confirm` records the user's own "yes" or Confirm button for the latest preview; negations like "haan nahi" are rejected. Every query filters by the user from the bearer token.
What would go wrong without it: An allergy or "veg" request could be ignored, a ₹2,000+ order could be placed without a second check, or one user could cancel another user's order.

## Phase 3 features

### Remote MCP server at `/mcp`
What it does: Lets any MCP-capable assistant (MCP Inspector, Cursor, Claude Desktop, Genie) use the same 8 Twiggy tools over Streamable HTTP with a bearer token.
Why we are adding it: The contract requires Genie and external clients to call the exact same tools, so there is only one set of rules to defend.
Which requirement or points it covers: `/mcp` endpoint, 8 exact tool names with typed input/output schemas, no user id in any tool, structured tool errors.
How it works in 3 lines: `backend/mcp_server.py` uses `MCPServer` from `mcp` 2.4.0 and injects the user with a `Resolve(...)` dependency that is invisible to the model. `backend/mcp_auth.py` checks the bearer token before MCP dispatch. Every tool calls `backend/commerce.py` and returns typed Pydantic results.
What would go wrong without it: External MCP clients could not order safely, or each client would have its own copy of the guardrails that could drift out of sync.

### Structured tool errors for MCP
What it does: Sends back `{"code", "message", "next"}` with `isError=True` whenever a tool blocks or fails.
Why we are adding it: The assistant needs a plain explanation and a concrete next step, and the UI needs to know the call failed rather than treating an error string as a valid result.
Which requirement or points it covers: Structured tool errors, prompt-injection resistance, user isolation.
How it works in 3 lines: `_call_service` catches `backend/errors.py:ToolError` and builds a `CallToolResult` with the same JSON in both `content` text and `structuredContent`. Allergen, diet, budget and confirmation checks stay in `backend/guardrails.py`.
What would go wrong without it: A model could misread a plain error string as success, or a client could not tell a guardrail block from a normal tool result.

## Phase 4 features

### Genie chat with visible tool calls
What it does: Lets you order in plain English, see every tool Genie calls, watch the cart update live, and confirm with a Yes button.
Why we are adding it: It is the main way users interact with Twiggy, and it must follow the same safety rules as any external MCP client.
Which requirement or points it covers: Streaming chat, visible tool calls, multi-turn edits, one clarifying question when needed, always preview before ordering, step limit, swappable LLM provider.
How it works in 3 lines: `agent/loop.py` runs a small explicit loop that calls the 8 `/mcp` tools with the user's bearer token; `agent/llm.py` talks to Groq or Gemini depending on `LLM_PROVIDER` and retries rate limits. Only the user's own "yes" or Confirm button writes the confirmation in the database before `place_order`.
What would go wrong without it: Users would have to browse manually, or an LLM could place an order from a system prompt claim that the user agreed.

### Streaming events and reconnect
What it does: Sends text, tool calls, cart updates, previews and guardrail blocks as a live stream, and replays missed events on reconnect.
Why we are adding it: Ordering takes several backend calls; showing progress live keeps the user informed and makes blocks understandable.
Which requirement or points it covers: Streaming chat, guardrail feedback, Last-Event-ID reconnect.
How it works in 3 lines: `backend/chat_api.py` streams `text/event-stream` events and saves each in `chat_events`; `GET /api/chat/stream` replays events after `Last-Event-ID`. `web/lib/sse.ts` reads the stream with the bearer header.
What would go wrong without it: The chat would freeze silently during tool calls and lose its state if the connection dropped.

### Web UI and CORS
What it does: Provides working sign up/log in, profile, browse, menu, chat + live cart, preview/confirm, order history and tracking screens in a mobile-first design based on the uploaded Stitch screens.
Why we are adding it: The Stitch folder contains static mockups; users need a real app connected to the backend.
Which requirement or points it covers: Next.js + TypeScript + Tailwind, CORS for browser requests, frontend only displays and sends.
How it works in 3 lines: `web/` uses Next.js 16.5.3, React 19.3.1 and Tailwind 4.3.5 with pinned versions and calls `/api/*` using the bearer token in `localStorage`. `backend/main.py` allows the dev browser origins via `CORSMiddleware`.
What would go wrong without it: The browser would block cross-origin API calls and the mockups would have no data.

## Phase 5 features

### One-command evals with real numbers
What it does: Runs all 40 sample intents end to end and reports task success, constraint violations, average tool calls, latency and cost, plus a failure log.
Why we are adding it: We must prove the system handles the sample requests correctly and safely, including the hard ones, with real numbers rather than guesses.
Which requirement or points it covers: M6 evals, rate-limit retries, failure log.
How it works in 3 lines: `evals/run_evals.py` creates a fresh user per intent, streams Genie chat and confirms like a user, then checks every `expect` rule against Postgres. `evals/summarize.py` merges partial runs and `evals/failures.md` records real failures and fixes.
What would go wrong without it: We could not tell whether constraint failures came from the agent, the guardrails or the prompt.

## Short answers to key questions
- **Why does the confirmation id live in code (not in the prompt)?** Because `preview_order` creates a random token stored in `order_previews` and bound to a SHA-256 hash of the user, cart items, prices and address, expiring in 10 minutes. A model or injected restaurant text cannot invent that token or forge the hash, and `place_order` checks it in `backend/guardrails.py:check_preview_for_place` before creating an order.
- **How does the agent decide to ask or act?** In Phase 4 the explicit loop in `agent/loop.py` asks exactly one question only when the missing detail would change what gets ordered (for example "make it two" with an empty cart); otherwise it acts and states its assumption. All safety decisions still come from `backend/guardrails.py`.
- **One eval failure and what we changed:** In the first real eval run (`run_34d0541f.json`), intents 1 and 5 failed with a Groq 400: `_simplify_schema` had removed `anyOf` nullable types for Groq while the model still sent `city: null`. We kept the provider-native MCP schema for Groq and applied simplification only to Gemini (`agent/loop.py`, `agent/llm.py`); the 400 disappeared in the next run. A second real failure was over-clarification (asking for city/diet/budget that were already in the DB profile), fixed by injecting the authoritative profile into the system prompt. Full details in `evals/failures.md`.
