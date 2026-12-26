from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from mcp.server.mcpserver import Context
from sqlalchemy import select

from agent.llm import LlmResponse, LlmSession, SYSTEM_PROMPT, _simplify_schema
from agent.plan import parse_intent
from backend import commerce
from backend.auth import default_address
from backend.config import get_settings
from backend.db import SessionLocal
from backend.errors import ToolError
from backend.guardrails import is_user_affirmation
from backend.mcp_server import mcp
from backend.models import OrderPreview, User, utcnow

EventEmitter = AsyncGenerator[tuple[str, dict[str, Any]], None]

CART_TOOLS = {"add_to_cart", "view_cart"}
SAFE_MENU_FIELDS = (
    "id", "name", "veg_type", "jain_friendly", "spice_level", "allergens",
    "allergens_known", "price", "prep_minutes", "eta_minutes", "rating",
    "allowed_for_user", "block_reason",
)


def _compact_tool_result(name: str, result: dict[str, Any]) -> dict[str, Any]:
    if name == "search_restaurants":
        return {
            "city": result.get("city"),
            "restaurants": [
                {
                    "id": r["id"], "name": r["name"], "cuisine": r["cuisine"],
                    "rating": r["rating"], "min_price": r["min_price"],
                    "min_eta_minutes": r["min_eta_minutes"],
                }
                for r in result.get("restaurants", [])
            ],
        }
    if name == "get_menu" and "restaurant" in result:
        dishes = result.get("dishes", [])
        return {
            "restaurant": {
                "id": result["restaurant"]["id"],
                "name": result["restaurant"]["name"],
                "cuisine": result["restaurant"]["cuisine"],
                "open_hours": result["restaurant"]["open_hours"],
            },
            "allowed_dishes": [
                {key: dish.get(key) for key in SAFE_MENU_FIELDS}
                for dish in dishes
                if dish.get("allowed_for_user")
            ][:20],
            "blocked_dish_count": sum(not dish.get("allowed_for_user") for dish in dishes),
        }
    return result


def _llm_tool_payload(name: str, result: dict[str, Any]) -> str:
    """Structured tool fields (IDs, prices, flags) for LLM reasoning; descriptions are omitted by _compact_tool_result."""
    return json.dumps(_compact_tool_result(name, result), ensure_ascii=False)


async def _stream_text(message_id: str, text: str) -> EventEmitter:
    for start in range(0, len(text), 80):
        yield ("text_delta", {"message_id": message_id, "delta": text[start : start + 80]})


TOOL_LABELS = {
    "search_restaurants": "Checking open kitchens",
    "get_menu": "Reading safe dishes",
    "add_to_cart": "Adding your dish",
    "view_cart": "Checking your cart",
    "preview_order": "Preparing order preview",
    "place_order": "Placing your order",
    "track_order": "Tracking order",
    "cancel_order": "Cancelling order",
}


def _local_mcp_context(token: str) -> Context:
    """Call the exact MCPServer tool registry in-process with the user's bearer context."""
    context = Context(mcp_server=mcp)
    context._request_context = SimpleNamespace(
        request=SimpleNamespace(headers={"authorization": f"Bearer {token}"}),
        protocol_version=None,
    )
    return context


def _error_payload(result) -> dict[str, Any]:
    raw = result.structured_content
    if isinstance(raw, dict) and "code" in raw:
        return raw
    try:
        parsed = json.loads(result.content[0].text)
        if isinstance(parsed, dict) and "code" in parsed:
            return parsed
    except (IndexError, ValueError):
        pass
    return {
        "code": "TOOL_ERROR",
        "message": result.content[0].text if result.content else "Tool failed.",
        "next": "Try again with different arguments.",
    }


async def build_shortlist(
    context: Context,
    city: str,
    user_message: str,
    constraints,
) -> tuple[list[dict[str, Any]], list[tuple[str, dict[str, Any]]]]:
    """Pre-screen safe candidates through /mcp so the LLM chooses from real dish IDs."""
    emitted: list[tuple[str, dict[str, Any]]] = []
    search_args: dict[str, Any] = {"city": city, "limit": 5}
    if constraints.diet in ("veg", "jain"):
        search_args["veg_only"] = True
    if constraints.max_eta_minutes:
        search_args["max_eta_minutes"] = constraints.max_eta_minutes
    if constraints.hard_budget:
        search_args["max_price"] = constraints.hard_budget
    search = await mcp.call_tool("search_restaurants", search_args, context)
    emitted.append(("tool_call", {"call_id": "shortlist-search", "name": "search_restaurants", "arguments": search_args, "label": TOOL_LABELS["search_restaurants"]}))
    if search.is_error:
        emitted.append(("tool_result", {"call_id": "shortlist-search", "name": "search_restaurants", "ok": False, "error": _error_payload(search)}))
        return [], emitted
    restaurants = search.structured_content.get("restaurants", [])[:2]
    emitted.append(
        ("tool_result", {"call_id": "shortlist-search", "name": "search_restaurants", "ok": True,
                         "result": _compact_tool_result("search_restaurants", search.structured_content or {})})
    )

    candidates: list[dict[str, Any]] = []
    for index, restaurant in enumerate(restaurants):
        call_id = f"shortlist-menu-{index}"
        menu_args: dict[str, Any] = {"restaurant_id": restaurant["id"], "limit": 30, "chat_text": user_message}
        if constraints.hard_budget:
            menu_args["max_price"] = constraints.hard_budget
        if constraints.max_spice_level:
            menu_args["max_spice_level"] = constraints.max_spice_level
        menu = await mcp.call_tool("get_menu", menu_args, context)
        emitted.append(("tool_call", {"call_id": call_id, "name": "get_menu", "arguments": menu_args, "label": TOOL_LABELS["get_menu"]}))
        if menu.is_error:
            emitted.append(("tool_result", {"call_id": call_id, "name": "get_menu", "ok": False, "error": _error_payload(menu)}))
            continue
        payload = _compact_tool_result("get_menu", menu.structured_content or {})
        emitted.append(("tool_result", {"call_id": call_id, "name": "get_menu", "ok": True, "result": {"restaurant": payload["restaurant"], "allowed_count": len(payload["allowed_dishes"])}}))
        for dish in payload["allowed_dishes"]:
            if constraints.min_spice_level and dish["spice_level"] < constraints.min_spice_level:
                continue
            if constraints.hard_budget and dish["price"] > constraints.hard_budget:
                continue
            name_lower = dish["name"].lower()
            score = sum(1 for kw in constraints.keywords if kw in name_lower)
            candidates.append({
                "dish_id": dish["id"], "restaurant_id": restaurant["id"],
                "name": dish["name"], "price": dish["price"], "spice_level": dish["spice_level"],
                "eta_minutes": dish["eta_minutes"], "allergens": dish["allergens"],
                "keyword_matches": score,
            })
        if len(candidates) >= 2:
            break
    candidates.sort(key=lambda c: (-c["keyword_matches"], c["price"]))
    return candidates[:3], emitted


async def run_turn(
    user_id: str,
    token: str,
    user_message: str,
    session_id: str,
    *,
    llm_factory=None,
    max_steps: int | None = None,
) -> EventEmitter:
    context = _local_mcp_context(token)
    async for event in _run_turn(
        user_id, token, user_message, session_id, context,
        llm_factory=llm_factory, max_steps=max_steps,
    ):
        yield event


async def _run_turn(
    user_id: str,
    token: str,
    user_message: str,
    session_id: str,
    context: Context,
    *,
    llm_factory=None,
    max_steps: int | None = None,
) -> EventEmitter:
    """Yield (event_name, data) pairs for one chat turn. All tool calls go through /mcp."""
    settings = get_settings()
    limit = max_steps or settings.llm_max_steps
    message_id = f"m-{uuid.uuid4().hex[:12]}"
    started = time.monotonic()
    steps = 0
    preview_seen = False

    async def emit(event: str, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        return (event, data)

    use_gemini = settings.llm_provider.lower() == "gemini"
    tool_defs = [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": _simplify_schema(t.input_schema) if use_gemini else t.input_schema,
            },
        }
        for t in await mcp.list_tools()
    ]
    allowed_tools = {t["function"]["name"] for t in tool_defs}

    async def call_tool(call_id: str, name: str, arguments: dict[str, Any]) -> EventEmitter:
        nonlocal steps, preview_seen
        if steps >= limit:
            yield await emit(
                "error",
                {
                    "code": "STEP_LIMIT_REACHED",
                    "message": f"Stopped after {limit} tool calls in one turn.",
                    "next": "Send a shorter or more specific request to continue.",
                },
            )
            return
        steps += 1
        yield await emit("tool_call", {"call_id": call_id, "name": name, "arguments": arguments, "label": TOOL_LABELS.get(name, name)})
        result = await mcp.call_tool(name, arguments, context)
        if result.is_error:
            payload = _error_payload(result)
            yield await emit("tool_result", {"call_id": call_id, "name": name, "ok": False, "error": payload})
            yield await emit("blocked_by_guardrail", payload)
            return

        data = result.structured_content or {}
        yield await emit(
            "tool_result",
            {"call_id": call_id, "name": name, "ok": True, "result": _compact_tool_result(name, data)},
        )
        if name in CART_TOOLS:
            yield await emit("cart_update", data)
        if name == "preview_order":
            preview_seen = True
            yield await emit("confirmation_needed", data)
            items = data.get("items") or []
            if items:
                summary = ", ".join(f"{i['quantity']} × {i['name']}" for i in items)
                async for event in _stream_text(
                    message_id,
                    f"Found {summary} — ₹{data.get('total')} total. Please confirm below to order.",
                ):
                    yield event

    # Server-side "yes": only the user's own message can confirm a Genie preview.
    confirmed_preview_id: str | None = None
    if is_user_affirmation(user_message):
        with SessionLocal() as db:
            user = db.get(User, user_id)
            latest = db.scalar(
                select(OrderPreview)
                .where(OrderPreview.user_id == user_id, OrderPreview.used_at.is_(None))
                .order_by(OrderPreview.created_at.desc(), OrderPreview.id.desc())
            )
            if (
                user is not None
                and latest is not None
                and latest.channel == "genie"
                and latest.user_confirmed_at is None
                and latest.expires_at > utcnow()
                and default_address(db, user) is not None
            ):
                try:
                    commerce.confirm_user_preview(db, user, latest.preview_token, user_message)
                    confirmed_preview_id = latest.preview_token
                except ToolError as exc:
                    yield await emit("blocked_by_guardrail", exc.to_dict())

    if confirmed_preview_id:
        yield await emit(
            "text_delta", {"message_id": message_id, "delta": "Got it — placing your order now. "}
        )
        outcome = None
        async for event in call_tool(
            f"confirm-{uuid.uuid4().hex[:8]}", "place_order", {"preview_id": confirmed_preview_id}
        ):
            yield event
            if event[0] == "tool_result" and event[1].get("ok"):
                outcome = event[1].get("result")
        yield await emit(
            "done",
            {
                "message_id": message_id,
                "step_count": steps,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "latency_ms": int((time.monotonic() - started) * 1000),
                "order": outcome,
            },
        )
        return

    with SessionLocal() as db:
        user_row = db.get(User, user_id)
        cart_state = commerce.view_cart(db, user_row) if user_row is not None else None
        context_prompt = (
            f"{SYSTEM_PROMPT}\n\n"
            f"Authoritative backend user profile: "
            f"city={user_row.city}, diet={user_row.diet}, "
            f"allergens={user_row.allergens}, default_budget=₹{user_row.default_budget}.\n"
            f"Authoritative current cart: {json.dumps(cart_state, ensure_ascii=False) if cart_state else '{}'}"
        )

    constraints = parse_intent(user_message, cart_state or {}, user_row.diet if user_row else "veg")
    profile_city = user_row.city if user_row else "Bengaluru"
    open_check = await mcp.call_tool("search_restaurants", {"city": profile_city, "limit": 1}, context)
    if not open_check.is_error and not (open_check.structured_content or {}).get("restaurants"):
        upcoming = await mcp.call_tool(
            "search_restaurants", {"city": profile_city, "limit": 1, "show_upcoming": True}, context
        )
        first = ((upcoming.structured_content or {}).get("restaurants") or [{}])[0]
        opens_at = (first.get("open_hours") or "10:00-23:00").split("-", 1)[0]
        now_ist = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%H:%M")
        message = (
            f"All kitchens in {profile_city} are closed right now ({now_ist} IST; they reopen at "
            f"{opens_at} IST), so I can't place an order safely. Switch to Mumbai, Hyderabad or "
            f"Chennai for late-night kitchens (18:00–02:00 IST), or ask me again after {opens_at}."
        )
        async for event in _stream_text(message_id, message):
            yield event
        yield await emit(
            "done",
            {
                "message_id": message_id,
                "step_count": 0,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "latency_ms": int((time.monotonic() - started) * 1000),
            },
        )
        return

    if constraints.ambiguous:
        context_prompt += (
            "\nThis request is ambiguous. Reply with exactly one question starting with 'CLARIFY:' "
            "and do not call any tools."
        )
    else:
        candidates, shortlist_events = await build_shortlist(
            context, user_row.city if user_row else "Bengaluru", user_message, constraints
        )
        for name, data in shortlist_events:
            yield await emit(name, data)
        if candidates:
            async for event in _stream_text(
                message_id,
                f"Found {len(candidates)} safe dish{'es' if len(candidates) > 1 else ''} matching your rules. ",
            ):
                yield event
        quantity_hint = f" Use quantity={constraints.quantity} when the user asks for {constraints.quantity} items." if constraints.quantity else ""
        keyword_hint = f" Prefer a dish matching {constraints.keywords}." if constraints.keywords else ""
        context_prompt += (
            f"\nSafe dish shortlist already screened by backend guardrails: {json.dumps(candidates, ensure_ascii=False)}"
            f"\nChoose one exact dish_id from this shortlist.{keyword_hint}{quantity_hint} "
            "Call add_to_cart(dish_id, quantity=<quantity>, chat_text=<user's message>, "
            "hard_budget=<ONLY if user explicitly stated 'under ₹X'>), then call "
            "preview_order(channel='genie', hard_budget=<ONLY if user explicitly stated 'under ₹X'>, "
            "chat_text=<user's message>). The profile default_budget is a soft budget, NOT hard_budget. "
            "Do not call search_restaurants or get_menu again. Stop after preview_order."
        )
    session = llm_factory() if llm_factory else LlmSession(system_prompt=context_prompt)
    pending_feedback: list[dict[str, Any]] = []
    hit_step_limit = False
    llm_failed = False
    asked_clarification = False
    for _ in range(limit + 2):
        try:
            llm_input: str | list[dict[str, Any]] = (
                user_message if not pending_feedback else pending_feedback
            )
            response: LlmResponse = await asyncio.to_thread(
                session.respond, llm_input, tool_defs
            )
        except Exception as exc:
            llm_failed = True
            yield await emit(
                "error",
                {
                    "code": "LLM_ERROR",
                    "message": "The assistant could not reach the language model.",
                    "next": "Retry in a moment. Your cart is preserved.",
                    "detail": str(exc)[:200],
                },
            )
            break

        text = response.text.strip()
        is_clarify = text.upper().startswith("CLARIFY:") or (
            constraints.ambiguous and not response.tool_calls and "?" in text
        )
        if is_clarify:
            asked_clarification = True
            question = text.split(":", 1)[1].strip() if text.upper().startswith("CLARIFY:") else text
            yield await emit(
                "clarifying_question",
                {"question": question, "reason": "Ambiguity would change what gets ordered"},
            )
            break

        if text:
            async for event in _stream_text(message_id, text):
                yield event
            pending_feedback = []

        if not response.tool_calls:
            break

        feedback: list[dict[str, Any]] = []
        for tc in response.tool_calls:
            if tc.name not in allowed_tools:
                blocked = {
                    "code": "UNKNOWN_TOOL",
                    "message": f"Tool {tc.name} is not available.",
                    "next": "Use one of the 8 Twiggy tools.",
                }
                yield await emit("blocked_by_guardrail", blocked)
                feedback.append({"call_id": tc.id, "name": tc.name, "result": blocked})
                continue
            if tc.name == "place_order" and not preview_seen:
                blocked = {
                    "code": "PREVIEW_REQUIRED",
                    "message": "Call preview_order before place_order.",
                    "next": "Call preview_order and show the total to the user first.",
                }
                yield await emit("blocked_by_guardrail", blocked)
                feedback.append({"call_id": tc.id, "name": tc.name, "result": blocked})
                continue
            if steps >= limit:
                hit_step_limit = True
                break
            async for event in call_tool(tc.id, tc.name, tc.arguments):
                if event[0] == "tool_result":
                    result_item = event[1]
                    payload = result_item.get("result") if result_item.get("ok") else result_item.get("error")
                    feedback.append(
                        {
                            "call_id": tc.id,
                            "name": tc.name,
                            "result": _llm_tool_payload(tc.name, payload or {}),
                        }
                    )
                else:
                    yield event
        pending_feedback = feedback
        if hit_step_limit or steps >= limit:
            hit_step_limit = True
            break

    if hit_step_limit:
        yield await emit(
            "error",
            {
                "code": "STEP_LIMIT_REACHED",
                "message": f"Stopped after {limit} tool calls in one turn.",
                "next": "Send a shorter or more specific request to continue.",
            },
        )
    elif not llm_failed and not asked_clarification and not constraints.ambiguous:
        cart_now = await mcp.call_tool("view_cart", {}, context)
        cart_data = cart_now.structured_content or {} if not cart_now.is_error else {}
        if not cart_data.get("items") and candidates and steps < limit:
            top = candidates[0]
            add_args: dict[str, Any] = {
                "dish_id": top["dish_id"],
                "quantity": constraints.quantity or 1,
                "chat_text": user_message,
            }
            if constraints.hard_budget:
                add_args["hard_budget"] = constraints.hard_budget
            async for event in call_tool("fallback-add", "add_to_cart", add_args):
                yield event
            async for event in _stream_text(
                message_id,
                f"Assumed {top['name']} (₹{top['price']}, {top['eta_minutes']} min) fits your request. ",
            ):
                yield event
        if not preview_seen and steps < limit:
            fresh = await mcp.call_tool("view_cart", {}, context)
            if not fresh.is_error and (fresh.structured_content or {}).get("items"):
                prev_args: dict[str, Any] = {"channel": "genie", "chat_text": user_message}
                if constraints.hard_budget:
                    prev_args["hard_budget"] = constraints.hard_budget
                async for event in call_tool("fallback-preview", "preview_order", prev_args):
                    yield event

    yield await emit(
        "done",
        {
            "message_id": message_id,
            "step_count": steps,
            "usage": session.usage,
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )
