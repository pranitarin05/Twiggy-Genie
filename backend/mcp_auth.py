from __future__ import annotations

from fastapi.responses import JSONResponse

from backend.auth import resolve_user
from backend.db import SessionLocal


class McpBearerAuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/mcp"):
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        body = None
        if not authorization.lower().startswith("bearer "):
            body = {
                "code": "AUTH_REQUIRED",
                "message": "A bearer token is required.",
                "next": "Get one from POST /api/eval/token and send Authorization: Bearer <token>.",
            }
        else:
            raw_token = authorization.split(" ", 1)[1].strip()
            with SessionLocal() as db:
                if resolve_user(db, raw_token) is None:
                    body = {
                        "code": "AUTH_INVALID",
                        "message": "The bearer token is invalid or expired.",
                        "next": "Log in again or request a fresh token from POST /api/eval/token.",
                    }
        if body is not None:
            await JSONResponse(status_code=401, content=body)(scope, receive, send)
            return
        await self.app(scope, receive, send)
