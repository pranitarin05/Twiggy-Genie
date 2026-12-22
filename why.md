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

## Short answers to key questions
- **Why does the confirmation id live in code (not in the prompt)?** Because a random, short-lived token stored in the database and bound to a hash of the cart, prices and address cannot be invented or forged by an LLM or by injected restaurant text; Phase 1 already provides `order_previews.preview_token` and `cart_hash`, and Phase 2 enforces them in `guardrails.py`.
- **How does the agent decide to ask or act?** In Phase 4 the explicit loop in `agent/loop.py` asks exactly one question only when the missing detail would change what gets ordered (for example "make it two" with an empty cart); otherwise it acts and states its assumption. All safety decisions still come from `backend/guardrails.py`.
- **One eval failure and what we changed:** Phase 1 had no eval runs yet; the first failure log will be recorded in Phase 5 with the real command output and fix. A Phase 1 implementation issue we did hit and fix: seeding with per-row `session.merge` exceeded 120 seconds over the hosted database, so `backend/seed.py` now fetches existing IDs and bulk-inserts only missing rows.
