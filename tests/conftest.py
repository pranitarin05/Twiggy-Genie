from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.db import SessionLocal
from backend.main import app
from backend.models import (
    Address,
    AuthToken,
    CartItem,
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
    for attempt in range(3):
        try:
            command.upgrade(Config("alembic.ini"), "head")
            seed_database()
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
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
        db.execute(delete(OrderItem))
        db.execute(delete(OrderEvent))
        db.execute(delete(Order))
        db.execute(delete(OrderPreview))
        db.execute(delete(CartItem))
        db.execute(delete(AuthToken))
        db.execute(delete(EvalTokenRequest))
        db.execute(delete(Address))
        db.execute(delete(User))
