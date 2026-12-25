from __future__ import annotations

import os
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import delete

TEST_PORT = 8767
os.environ.setdefault("MCP_SERVER_URL", f"http://127.0.0.1:{TEST_PORT}/mcp")

from backend.db import SessionLocal
from backend.main import app
from backend.models import (
    Address,
    AuthToken,
    CartItem,
    ChatEvent,
    EvalTokenRequest,
    Order,
    OrderEvent,
    OrderItem,
    OrderPreview,
    User,
)
from backend.seed import seed_database

@pytest.fixture(scope="session", autouse=True)
def setup_database():
    import backend.eta

    backend.eta.OPEN_HOURS_NOW_OVERRIDE = datetime(
        2026, 12, 22, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata")
    )
    for attempt in range(3):
        try:
            command.upgrade(Config("alembic.ini"), "head")
            seed_database()
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)


@pytest.fixture(scope="session")
def server(setup_database):
    config = uvicorn.Config(app, host="127.0.0.1", port=TEST_PORT, log_level="warning")
    instance = uvicorn.Server(config)
    thread = threading.Thread(target=instance.run, daemon=True)
    thread.start()
    for _ in range(50):
        if instance.started:
            break
        time.sleep(0.2)
    yield f"http://127.0.0.1:{TEST_PORT}"
    instance.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def client(server):
    with httpx.Client(base_url=server, timeout=60.0) as test_client:
        yield test_client


@dataclass
class UserCtx:
    token: str
    headers: dict[str, str]
    profile: dict


@pytest.fixture
def make_user(client):
    def create(**profile) -> UserCtx:
        defaults = {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 5000}
        defaults.update(profile)
        response = client.post(
            "/api/eval/token",
            headers={"X-Forwarded-For": f"test-{uuid.uuid4().hex}"},
            json=defaults,
        )
        assert response.status_code == 200, response.text
        token = response.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        profile_body = client.get("/api/profile", headers=headers).json()
        return UserCtx(token=token, headers=headers, profile=profile_body)

    return create


@pytest.fixture(autouse=True)
def clean_test_users():
    yield
    with SessionLocal.begin() as db:
        db.execute(delete(ChatEvent))
        db.execute(delete(OrderItem))
        db.execute(delete(OrderEvent))
        db.execute(delete(Order))
        db.execute(delete(OrderPreview))
        db.execute(delete(CartItem))
        db.execute(delete(AuthToken))
        db.execute(delete(EvalTokenRequest))
        db.execute(delete(Address))
        db.execute(delete(User))
