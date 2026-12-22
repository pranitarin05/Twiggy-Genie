from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.db import SessionLocal
from backend.main import app
from backend.models import AuthToken, EvalTokenRequest, User
from backend.seed import seed_database

ROOT = "alembic.ini"


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    command.upgrade(Config(ROOT), "head")
    seed_database()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_test_users():
    yield
    with SessionLocal.begin() as db:
        db.execute(delete(AuthToken))
        db.execute(delete(EvalTokenRequest))
        db.execute(delete(User))
