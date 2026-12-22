from __future__ import annotations

from sqlalchemy import select

from backend.db import SessionLocal
from backend.models import User


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_login_and_profile(client):
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": "Test.User@Example.com",
            "password": "strong-password-1",
            "name": "Asha",
            "diet": "jain",
            "allergens": ["peanut", "Peanuts"],
            "city": "Pune",
            "budget": 450,
            "address_line": "12 Lane Road",
        },
    )
    assert signup.status_code == 200, signup.text
    body = signup.json()
    assert body["user"]["email"] == "test.user@example.com"
    assert body["user"]["diet"] == "jain"
    assert body["user"]["allergens"] == ["peanut"]
    assert body["user"]["default_budget"] == 450
    assert body["user"]["address_line"] == "12 Lane Road"
    assert body["user"]["lat"] == 18.5204
    assert body["user"]["lng"] == 73.8567

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "test.user@example.com"))
        assert user.password_hash != "strong-password-1"
        assert user.password_hash.startswith("pbkdf2_sha256$")

    dup = client.post(
        "/api/auth/signup",
        json={"email": "test.user@example.com", "password": "strong-password-1"},
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "EMAIL_EXISTS"

    wrong = client.post(
        "/api/auth/login",
        json={"email": "test.user@example.com", "password": "wrong-password"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["detail"]["code"] == "INVALID_CREDENTIALS"

    login = client.post(
        "/api/auth/login",
        json={"email": "test.user@example.com", "password": "strong-password-1"},
    )
    assert login.status_code == 200
    assert login.json()["token"] != body["token"]

    patch = client.patch(
        "/api/profile",
        headers=auth(body["token"]),
        json={"diet": "eggetarian", "allergens": ["dairy"], "city": "Mumbai", "default_budget": 600},
    )
    assert patch.status_code == 200, patch.text
    profile = patch.json()
    assert profile["diet"] == "eggetarian"
    assert profile["allergens"] == ["dairy"]
    assert profile["default_budget"] == 600
    assert profile["city"] == "Mumbai"
    assert profile["lat"] == 19.0760
    assert profile["lng"] == 72.8777


def test_auth_required_and_invalid(client):
    missing = client.get("/api/profile")
    assert missing.status_code == 401
    assert missing.json()["detail"]["code"] == "AUTH_REQUIRED"

    invalid = client.get("/api/profile", headers=auth("not-a-real-token"))
    assert invalid.status_code == 401
    assert invalid.json()["detail"]["code"] == "AUTH_INVALID"


def test_user_profiles_are_isolated(client):
    a = client.post(
        "/api/auth/signup",
        json={"email": "user-a@example.com", "password": "password-aaa", "city": "Delhi"},
    ).json()
    b = client.post(
        "/api/auth/signup",
        json={"email": "user-b@example.com", "password": "password-bbb", "city": "Chennai"},
    ).json()
    assert a["user"]["id"] != b["user"]["id"]
    assert client.get("/api/profile", headers=auth(a["token"])).json()["city"] == "Delhi"
    assert client.get("/api/profile", headers=auth(b["token"])).json()["city"] == "Chennai"
