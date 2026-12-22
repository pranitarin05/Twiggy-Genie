# Twiggy Genie: master build prompt

## Your role
You are a senior full stack engineer building Twiggy Genie with me. I must defend every part of it in a walkthrough, so prefer simple, readable code over clever code. Explain things in plain English.

## Goal
Twiggy is a food delivery app in 6 cities. Users order from any MCP-capable assistant or from Twiggy's own chat. A request like "something spicy under ₹300 in 30 minutes, no peanuts, I'm vegetarian" must be handled correctly and safely every time.

Build three pieces: a Commerce API, a remote MCP server, and the Genie web agent. Genie must use the same MCP tools as external clients.

## Working rules
1. First read the dataset inside and data in `/data`. Never guess field names, allergen labels or intent formats. Report gaps or surprises before designing the schema.
2. Then show me a plan and wait for approval.
3. Build one phase at a time. After each: run tests, update the docs, commit, tell me how to verify it, and stop.
4. Never fake results, mock a required feature silently, or weaken a test to make it pass.
5. Check current official docs before using a library API. Pin exact versions.
6. No secrets in git. Keep `.env.example` current. The repo is public.

## Stack
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic
- Database: Postgres (Neon or Supabase)
- MCP: official Python SDK v2 (`MCPServer`), Streamable HTTP at `/mcp`
- Frontend: Next.js, TypeScript, Tailwind
- Agent: a small explicit tool-calling loop (no heavy framework), LLM provider swappable by env var (Gemini or Groq)
- Tests: pytest
If you want to change any of these, explain why and ask first.

## Core principle
**The LLM proposes, code decides.** Every safety rule lives in one backend service layer that both REST and MCP call. No rule may depend only on the system prompt.

## Contracts (hidden tests use these, do not change them)
- `POST /api/eval/token` with `{"diet":"veg|jain|eggetarian|nonveg","allergens":[...],"city":"...","budget":500}` creates a fresh user and returns `{"token":"..."}`, usable as the MCP bearer token. Give the user a default location in that city. Rate limit it.
- MCP endpoint `/mcp`, bearer token per user.
- Tools, with exactly these names and typed input and output schemas: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- No tool accepts a user id. The user always comes from the token.
- Tool errors are structured: `code`, plain message, what to do next.

## Requirements
**Auth and profile:** sign up, log in, hashed passwords, address, diet (all four values above), allergens, default budget. Every cart and order belongs to one user.

**Commerce:** filters for cuisine, veg, price, rating, delivery ETA. ETA = prep time + travel time from distance (document the formula and speed). Lifecycle PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED, driven by a simulator, with illegal transitions rejected. Closed restaurants cannot take orders (use IST). Define when cancel is allowed. Update or add to the cart must support quantity changes and removal within the listed tools.

**Guardrails (in code, with a test for each):**
- Allergens: block at add, preview and place. Include allergens from the profile and ones said in chat. If allergen data is missing and the user has allergies, block.
- Diet: veg excludes egg and meat. Jain requires veg and Jain-friendly. Eggetarian allows egg, no meat. The stricter of profile and chat wins.
- Budget: a limit stated in the request is a hard limit. If only the profile budget applies, warn and ask before exceeding it.
- Confirmation: `preview_order` returns a random id that expires (10 min), works once, and is bound to the user and a hash of the cart, prices and address. `place_order` fails without a valid one. Make repeat calls safe (no duplicate orders).
- Over ₹2,000: require a second, separate confirmation step enforced by the server.
- Genie: the backend allows `place_order` only after the user's own "yes" (or Confirm button) that follows the latest preview. The model's claim that the user agreed does not count.
- Prompt injection: restaurant and dish text is untrusted data. Never place it in system instructions. Delimit and sanitise it, and write tests with the injected descriptions in the dataset. No text can bypass the checks above.
- Isolation: test that user A cannot see, change or cancel user B's cart or order.

**Genie agent:** streaming chat, visible tool calls, live cart panel. Handles multi-turn edits ("make it two", "swap the paneer for something less spicy"). Asks exactly one clarifying question when ambiguity would change what gets ordered; otherwise acts and states its assumption. Always previews before ordering. Has a step limit per turn.

**Evals:** one command runs all sample intents (minimum 25) end to end and reports task success, constraint violations, average tool calls, latency and cost. Handle LLM rate limits with retries. Write real numbers to the README, including failures. Keep a log of at least one failure and the fix.

**Good to have:** streaming with a readable tool trace; preference memory from past orders; live order tracking in chat via SSE.

## Phases
1. Schema, seed script, auth and profile, eval token
2. Commerce API, ETA, lifecycle, guardrail service and tests
3. MCP server; verify with MCP Inspector, then Cursor or Claude Desktop
4. Genie agent and web UI
5. Evals, then fix failures
6. Deploy, README, ARCHITECTURE.md
7. Good-to-have, then bonus, only when phases 1-6 pass

## Bonus (in this order, each behind a flag, none may weaken a guardrail)
1. "Why this dish?" card and a panel showing what the guardrails blocked and why
2. Hinglish, including confirmation words such as "haan" (negations like "haan nahi" must not confirm)
3. Voice input and output with the browser Web Speech API, with text fallback
4. Time of day and weather suggestions (Open-Meteo), still passing all filters
5. Group order by shared link: each friend's diet and allergens apply to their items, the host confirms
Before starting each one, tell me the effort and risk and ask whether to proceed.

## Documentation (update in the same phase as the code)
**decision.md**: one entry per decision.
`## D-001: title` / Date / Status / Problem / Options considered / Chosen / Why / How it is implemented (files) / Trade-off / How to test
Record assumptions about unclear requirements here too.

**flow.md**: architecture with Mermaid diagrams: system overview, data model, auth, search, cart to preview to place, order lifecycle, agent loop, guardrail checkpoints. Under each diagram, explain it step by step in simple words and name the files.

**why.md**: plain language a non-developer understands. For each feature: What it does / Why we are adding it / Which requirement or points it covers / How it works in 3 lines / What would go wrong without it. Include short answers to: why the confirmation id lives in code, how the agent decides to ask or act, one eval failure and what we changed.

**README.md**: setup, live links, how to get a test token, how to connect an MCP client, eval results.
**ARCHITECTURE.md**: required by the evaluators; a concise technical summary that links to flow.md.

## Done means
The deployed app and `/mcp` work from a real MCP client, all guardrail tests pass, evals reproduce with one command, and docs match the code.

Start now with working rule 1.
