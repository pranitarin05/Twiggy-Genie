from __future__ import annotations

from backend.config import get_settings
from backend.constants import CITY_CENTERS


def headers_for(ip: str) -> dict[str, str]:
    return {"X-Forwarded-For": ip}


def test_eval_token_creates_fresh_user_with_city_location(client):
    response = client.post(
        "/api/eval/token",
        headers=headers_for("10.10.1.1"),
        json={
            "diet": "veg",
            "allergens": ["peanut", "peanuts"],
            "city": "Bengaluru",
            "budget": 300,
        },
    )
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"token"}
    token = response.json()["token"]

    profile = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    body = profile.json()
    assert body["diet"] == "veg"
    assert body["allergens"] == ["peanut"]
    assert body["city"] == "Bengaluru"
    assert body["default_budget"] == 300
    assert (body["lat"], body["lng"]) == CITY_CENTERS["Bengaluru"]
    assert body["address_line"] == "Default location in Bengaluru"


def test_eval_tokens_are_distinct_users(client):
    first = client.post(
        "/api/eval/token",
        headers=headers_for("10.10.1.2"),
        json={"diet": "jain", "allergens": [], "city": "Mumbai", "budget": 500},
    ).json()["token"]
    second = client.post(
        "/api/eval/token",
        headers=headers_for("10.10.1.3"),
        json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 500},
    ).json()["token"]
    assert first != second
    p1 = client.get("/api/profile", headers={"Authorization": f"Bearer {first}"}).json()
    p2 = client.get("/api/profile", headers={"Authorization": f"Bearer {second}"}).json()
    assert p1["id"] != p2["id"]
    assert p1["city"] == "Mumbai"
    assert p2["allergens"] == ["shellfish"]


def test_eval_token_rejects_unknown_city(client):
    response = client.post(
        "/api/eval/token",
        headers=headers_for("10.10.1.4"),
        json={"city": "Kolkata"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "UNKNOWN_CITY"


def test_eval_token_rate_limit(client):
    ip = "10.10.9.9"
    limit = get_settings().eval_rate_limit_per_minute
    codes = []
    for _ in range(limit):
        codes.append(
            client.post("/api/eval/token", headers=headers_for(ip), json={"city": "Pune"}).status_code
        )
    assert codes == [200] * limit
    blocked = client.post("/api/eval/token", headers=headers_for(ip), json={"city": "Pune"})
    assert blocked.status_code == 429
    detail = blocked.json()["detail"]
    assert detail["code"] == "RATE_LIMITED"
    assert detail["message"] and detail["next"]
