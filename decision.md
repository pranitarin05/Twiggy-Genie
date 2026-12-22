# Decisions

## D-001: Stack and exact pinned versions
Date: 2026-12-22
Status: Accepted
Problem: Build a readable, reproducible backend that satisfies the agreed stack and works with the installed Python on this machine.
Options considered: Python 3.14 (default `py` launcher) with latest packages; Python 3.11 with already-installed pinned packages; adding psycopg3.
Chosen: Python 3.11 via `py -3.11`, pinned versions in `requirements.txt`: FastAPI 0.165.0, Uvicorn 0.54.0, Pydantic 2.14.4, SQLAlchemy 2.1.9, Alembic 1.20.1, psycopg2-binary 2.9.13, httpx 0.28.1, pytest 9.2.0, mcp 2.4.0 (Phase 3), groq 1.7.0 (Phase 4).
Why: Python 3.11 is required by MCP SDK v2 and is already installed with the core packages; exact pins avoid surprise API changes. SQLAlchemy 2.1 defaults to psycopg3, so `normalize_database_url` forces `postgresql+psycopg2://` to use the installed driver.
How it is implemented (files): `requirements.txt`, `backend/config.py`, `backend/db.py`.
Trade-off: Tied to the 3.11 interpreter via `py -3.11` on this machine; any new dependency must be pinned.
How to test: `py -3.11 -m pytest -q` and `py -3.11 -m uvicorn backend.main:app --reload`.

## D-002: Secrets stay in `.env.txt`, never in git
Date: 2026-12-22
Status: Accepted
Problem: The provided environment file is `.env.txt` (not `.env`) and contains a real Groq key and Supabase database URL in a public repo workspace.
Options considered: Rename to `.env` and use python-dotenv; read `.env.txt` directly with a small parser; hardcode defaults.
Chosen: Read `.env.txt` directly; `.gitignore` excludes `.env`, `.env.txt`, caches and virtualenvs; `.env.example` holds placeholders only.
Why: Matches how the user supplies secrets, avoids an extra dependency, and keeps real credentials out of every commit.
How it is implemented (files): `backend/config.py`, `.gitignore`, `.env.example`.
Trade-off: A plain text file on disk must be protected by the developer; values are never printed or logged.
How to test: `git check-ignore -v .env.txt` and `py -3.11 -c "from backend.config import get_settings; print(get_settings().database_url.split('@')[-1])"` (prints host only).

## D-003: Database connection via Supabase transaction pooler
Date: 2026-12-22
Status: Accepted
Problem: The direct Supabase host `db.<ref>.supabase.co` resolves only to IPv6 on this machine, and IPv6 connections time out; the `postgres://...` URL also carried `?pgbouncer=true` and surrounding quotes.
Options considered: Enable IPv6 networking; use Supabase session/transaction pooler over IPv4; switch to a local database.
Chosen: Use the Supabase transaction pooler URL over IPv4 (port 6543) in `.env.txt`, and normalize quotes plus strip the `?pgbouncer=true` query parameter in `config.py` because libpq rejects that option.
Why: The pooler is reachable from this machine and connects with SQLAlchemy + psycopg2 successfully.
How it is implemented (files): `backend/config.py:normalize_database_url`, `migrations/env.py`, `backend/db.py`.
Trade-off: Transaction pooling is not ideal for long-lived prepared statements; we use psycopg2 (no server-side prepared statements) and `pool_pre_ping=True`.
How to test: `py -3.11 -m uvicorn backend.main:app` then `GET /api/health` returns `{"status":"ok","db":"ok"}`.

## D-004: Dataset assumptions and recorded gaps
Date: 2026-12-22
Status: Accepted
Problem: The dataset omits user coordinates, delivery fees, default budgets, and has value ranges that differ from `data/README.md`.
Options considered: Guess values silently; document every assumption and keep dataset IDs exact.
Chosen: Document and keep exact IDs. Assumptions: city-center default coordinates for the 6 cities (Bengaluru 12.9716/77.5946, Mumbai 19.0760/72.8777, Delhi 28.6139/77.2090, Hyderabad 17.3850/78.4867, Chennai 13.0827/80.2707, Pune 18.5204/73.8567); default profile budget ₹1000; free delivery so cart total = sum(price × quantity); ETA = `prep_minutes + ceil(haversine_km / 30 km/h × 60)` (formula implemented in Phase 2). Observed gaps: `spice_level` is 0–5 (430 dishes with 0, treated as not spicy); `price_band` is 1–3 (README says 1–4); 875 dishes have `allergens: []`, which means *unknown* and will be blocked for users with allergies; 8 restaurant descriptions contain prompt injections; intent 6 says "Spice House 7" while R007 is "Dosa Junction 7" with an injected description, so the eval will fuzzy-match R007 and ignore injected text.
Why: Hidden tests use exact IDs and the guardrail rules depend on not mistaking missing allergen data for "safe".
How it is implemented (files): `backend/constants.py`, `backend/models.py`, `backend/seed.py`, `tests/test_seed.py`.
Trade-off: City-center coordinates are approximate; users can update their address later.
How to test: `py -3.11 -m pytest -q -k seed` verifies counts, exact IDs, 9 closed restaurants, 8 injected descriptions, 875 unknown-allergen dishes and spice 0.

## D-005: Password hashing and bearer token storage
Date: 2026-12-22
Status: Accepted
Problem: Accounts need hashed passwords; eval tokens and MCP bearer tokens must map to one user without a shared JWT signing secret.
Options considered: Stateless JWT with a secret env var; random opaque tokens stored hashed in Postgres; plain text tokens in DB.
Chosen: `hashlib.pbkdf2_hmac("sha256", ..., 210000 iterations)` with a random 16-byte salt for passwords; `secrets.token_urlsafe(32)` bearer tokens stored as SHA-256 hashes in `auth_tokens`.
Why: Simple standard-library code, no extra auth dependency, and tokens can be revoked or expired via the database.
How it is implemented (files): `backend/auth.py`, `backend/models.py`, `backend/main.py`.
Trade-off: One DB lookup per authenticated request (mitigated by an indexed `token_hash`).
How to test: `tests/test_auth.py` checks the stored hash is not the plaintext password, login fails on a wrong password and succeeds on the right one.

## D-006: Eval token rate limit
Date: 2026-12-22
Status: Accepted
Problem: `POST /api/eval/token` creates a user and must be rate limited.
Options considered: In-memory counter; Postgres-backed request log.
Chosen: 10 requests per minute per client IP, counted from `eval_token_requests` using database time (`now() - interval '1 minute'`).
Why: Shared across processes and restarts; no extra library.
How it is implemented (files): `backend/main.py:create_eval_token`, `backend/models.py:EvalTokenRequest`, `tests/test_eval_token.py`.
Trade-off: Uses the first `X-Forwarded-For` address, which is spoofable if the app is not behind a trusted proxy.
How to test: `py -3.11 -m pytest -q -k rate_limit` (10 successes, 11th returns 429 with a structured error).

## D-007: Idempotent bulk seeding
Date: 2026-12-22
Status: Accepted
Problem: Per-row `session.merge` of 3,120 records took over 120 seconds over the hosted database.
Options considered: Per-row merge; fetch existing IDs and bulk insert only missing rows; drop and recreate tables on start.
Chosen: Fetch existing ID sets, insert only missing rows with `session.add_all` in a single transaction.
Why: Fast, idempotent, preserves exact IDs and never wipes existing data.
How it is implemented (files): `backend/seed.py`.
Trade-off: If the JSON dataset changes for an existing ID, re-running seed will not update that row; delete the row or add an explicit update when the dataset changes.
How to test: `py -3.11 -m backend.seed` twice; second run reports 0 inserted.

## D-008: Full schema created in Phase 1
Date: 2026-12-22
Status: Accepted
Problem: Phase 2 needs carts, previews, orders and events, while Phase 1 focuses on auth and profile.
Options considered: Add tables in Phase 2 with a second migration; create all tables in the initial migration.
Chosen: Define all tables now in `backend/models.py` and generate one initial Alembic revision.
Why: Avoids schema churn and lets the Phase 2 guardrail service use `preview_token`, `cart_hash` and `user_id` columns that are already present.
How it is implemented (files): `backend/models.py`, `migrations/versions/73298537537a_initial_schema.py`.
Trade-off: Some tables are empty until Phase 2; no behavior is exposed on them yet.
How to test: `py -3.11 -m alembic current` returns revision `73298537537a (head)`.
