# Eval failures and fixes

All entries come from real `py -3.11 -m evals.run_evals` runs on 2026-12-23–25. Raw per-intent results are in `evals/results/`.

## F-001: Groq 400 on nullable tool parameters (verified fixed)
- **Run:** `run_34d0541f.json`, intents 1 and 5.
- **Symptom:** `LLM_ERROR`, `Error code: 400 - Tool call validation failed: parameters for tool search_restaurants did not match schema: ["/city`: expected string, but got null]`.
- **Cause:** `_simplify_schema` flattened `anyOf: [{"type":"string"},{"type":"null"}]` to `{"type":"string"}` for Groq while the model still passed `city: null` (valid under the original MCP schema).
- **Fix:** keep provider-native MCP `input_schema` (with `anyOf`) for Groq; apply `_simplify_schema` only to Gemini declarations and drop `default: null`. Files: `agent/loop.py`, `agent/llm.py`, `tests/test_agent.py`.
- **Verification:** subsequent pilot `run_c3dd4460.json` had zero 400 errors.

## F-002: Agent repeatedly asked for city, diet and budget (verified fixed)
- **Runs:** `run_ff4d5109.json` (intents 2, 3, 5: `UNEXPECTED_CLARIFICATION`), `run_a1ad1f6b.json`.
- **Symptom:** "Which city would you like the lunch delivered to?", "What are your dietary restrictions and budget?" even though `/api/eval/token` had set them.
- **Cause:** the system prompt said the profile came from the backend but never included the profile values, so the model treated them as missing.
- **Fix:** inject authoritative DB profile (city, diet, allergens, default_budget) and current cart into the system prompt at turn start, and add prompt guidance that they are authoritative. Files: `agent/loop.py`, `agent/llm.py`.
- **Verification:** `run_91df1669.json`, `run_4a9c5aa3.json`: intents 2, 3, 4, 6–16, 18–30, 32–40 pass without asking for profile fields.

## F-003: "something nice" answered with a plain question instead of a clarifying event (verified fixed)
- **Run:** aborted full run, intent 4 (`NO_CLARIFYING_QUESTION`).
- **Cause:** the model wrote "What type of cuisine would you prefer?" without the `CLARIFY:` prefix; the loop only recognised `CLARIFY:`.
- **Fix:** when `constraints.ambiguous` is true and the assistant returns a question without tool calls, emit `clarifying_question` with that question. File: `agent/loop.py`.
- **Verification:** re-run `run_73eb35ef.json`, intent 4: **PASS**.

## F-004: Model stopped after search/menu or after add_to_cart (verified fixed)
- **Runs:** `run_f0d8dd4b.json` (intent 1 `NO_PREVIEW`, intent 5), `run_4ffa52b0.json`.
- **Symptom:** 8–12 exploratory tool calls (often `cuisine: "Indian"`, which does not exist in the dataset) or stopping without `preview_order`.
- **Cause:** no dataset facts in the prompt, and small/open-weight models stopping early.
- **Fix:** code-side deterministic shortlist through the same 8 MCP tools (valid cuisines listed, up to 5 restaurants, ranked by request keywords and spice/budget constraints), plus a deterministic fallback that calls `add_to_cart` and `preview_order` via MCP if the LLM stops early on an unambiguous request. Files: `agent/plan.py`, `agent/loop.py`, `agent/llm.py`.
- **Verification:** intent 1 changed from FAIL to PASS (`eval_13_40.log` / aborted full run), average tool calls fell from 6.8 to 5.88 across 40 intents.

## F-005 (open): "order 10 paneer biryanis for the office" (intent 5)
- **Runs:** `run_ea2c4045.json` (`HIGH_VALUE_SECOND_STEP_NOT_ENFORCED`, `LLM_ERROR`).
- **Symptom:** shortlist chose a ₹184 paneer dish, so 10 × ₹184 = ₹1840 stayed below the ₹2,000 second-confirmation threshold; profile budget is ₹400 (`BUDGET_CONFIRMATION_REQUIRED` was correctly raised), and the re-run hit Groq's 100 requests/day cap (`429`).
- **Why not "fixed" by special-casing:** choosing a pricier dish just to cross ₹2,000 would overfit the eval. The backend correctly enforced the profile budget and the ₹2,000 threshold; the honest fix is to expose multiple safe candidates to the user (so a human picks the dish and quantity they want) and add a server-recorded budget-override confirmation. Groq free tier (100 req/day, 8k tok/min) also needs a Developer plan for fully reproducible 40-intent runs.

## F-006 (fixed in code, pending re-run): "chinese food, I am allergic to soy" (intents 17, 31)
- **Run:** `final_rows.jsonl` (`run_4a9c5aa3.json`), intents 17 and 31: `UNEXPECTED_CLARIFICATION` ("Would you like to try a different Chinese restaurant or consider another cuisine?").
- **Cause:** `"chinese"` and `"allergic"` were missing from `FOOD_WORDS` in `agent/plan.py`, so `parse_intent` marked the request ambiguous; with no soy-free veg Chinese dish in the shortlist, the model asked a question instead of refusing or offering an alternative.
- **Fix:** added `"chinese"`, `"allergic"`, `"allergy"`, `"soy"`, `"food"`, `"cuisine"` to `FOOD_WORDS` and added an explicit prompt rule to refuse or offer a safe alternative (never `CLARIFY:`) when the shortlist is empty. Files: `agent/plan.py`, `agent/llm.py`.
- **Status:** re-run blocked by Groq daily 100-request quota (`run_c52f7a34.json`); fix is in code and will be confirmed on the next quota window / Developer plan.

## Rate-limit handling
Groq free tier allows 10 requests/minute and 100 requests/day per model (8,000 tokens/minute). `agent/llm.py:_retry` retries 429/5xx up to 3 times with exponential backoff (6s, 12s, 24s). When the daily cap is exhausted, the agent emits a structured `LLM_ERROR` event rather than inventing a result; those intents are recorded as failures in `evals/results/final_summary.json`.
