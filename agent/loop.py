from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select

from agent.llm import LlmResponse, LlmSession, _simplify_schema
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
    if name == "get_menu":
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
    compact = _compact_tool_result(name, result)
    return f"<untrusted_catalog_data>{json.dumps(compact, ensure_ascii=False)}</untrusted_catalog_data>"


async def _stream_text(emit, message_id: str, text: str) -> None:
    for start in range(0, len(text), 80):
        await emit("text_delta", {"message_id": message_id, "delta": text[start : start + 80]})


async def _mcp_call(token: str, name: str, arguments: dict[str, Any]):
    """One short-lived MCP client per call; no async context spans an SSE yield."""
    settings = get_settings()
    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx2.Timeout(30.0, read=120.0),
    ) as http_client:
        async with Client(
            streamable_http_client(settings.mcp_server_url, http_client=http_client)
        ) as client:
            return await client.call_tool(name, arguments)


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


async def run_turn(
    user_id: str,
    token: str,
    user_message: str,
    session_id: str,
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

    tool_defs = [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": _simplify_schema(t.input_schema),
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
        yield await emit("tool_call", {"call_id": call_id, "name": name, "arguments": arguments})
        result = await _mcp_call(token, name, arguments)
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
            cart = await _mcp_call(token, "view_cart", {})
            if not cart.is_error:
                yield await emit("cart_update", cart.structured_content)
        if name == "preview_order":
            preview_seen = True
            yield await emit("confirmation_needed", data)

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

    session = llm_factory() if llm_factory else LlmSession()
    pending_feedback: list[dict[str, Any]] = []
    hit_step_limit = False
    for _ in range(limit + 2):
        try:
            llm_input: str | list[dict[str, Any]] = (
                user_message if not pending_feedback else pending_feedback
            )
            response: LlmResponse = await asyncio.to_thread(
                session.respond, llm_input, tool_defs
            )
        except Exception as exc:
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

        if response.text.strip().upper().startswith("CLARIFY:"):
            question = response.text.strip().split(":", 1)[1].strip()
            yield await emit(
                "clarifying_question",
                {"question": question, "reason": "Ambiguity would change what gets ordered"},
            )
            break

        if response.text.strip():
            await _stream_text(emit, message_id, response.text.strip())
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

    yield await emit(
        "done",
        {
            "message_id": message_id,
            "step_count": steps,
            "usage": session.usage,
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )
