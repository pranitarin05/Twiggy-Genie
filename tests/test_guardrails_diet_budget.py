from __future__ import annotations

from backend.guardrails import effective_diet, extract_diet_from_text


def test_diet_rules_for_all_four_profiles(client, make_user):
    veg = make_user(city="Delhi", diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=veg.headers, json={"dish_id": "D0056", "quantity": 1}).json()["code"] == "DIET_BLOCKED"
    assert client.post("/api/cart/items", headers=veg.headers, json={"dish_id": "D0053", "quantity": 1}).status_code == 200

    jain = make_user(city="Bengaluru", diet="jain", budget=5000)
    assert client.post("/api/cart/items", headers=jain.headers, json={"dish_id": "D0001", "quantity": 1}).json()["code"] == "DIET_BLOCKED"
    assert client.post("/api/cart/items", headers=jain.headers, json={"dish_id": "D0003", "quantity": 1}).status_code == 200

    eggetarian = make_user(city="Delhi", diet="eggetarian", budget=5000)
    nonveg_dish = client.post("/api/cart/items", headers=eggetarian.headers, json={"dish_id": "D0002", "quantity": 1})
    assert nonveg_dish.status_code == 400
    egg_dish = client.post("/api/cart/items", headers=eggetarian.headers, json={"dish_id": "D0056", "quantity": 1})
    assert egg_dish.status_code == 200

    nonveg = make_user(city="Bengaluru", diet="nonveg", budget=5000)
    assert client.post("/api/cart/items", headers=nonveg.headers, json={"dish_id": "D0002", "quantity": 1}).status_code == 200


def test_stricter_of_profile_and_chat_diet_wins(client, make_user):
    user = make_user(city="Bengaluru", diet="nonveg", budget=5000)
    blocked = client.post(
        "/api/cart/items",
        headers=user.headers,
        json={"dish_id": "D0002", "quantity": 1, "chat_text": "I am vegetarian"},
    )
    assert blocked.status_code == 400
    assert blocked.json()["code"] == "DIET_BLOCKED"
    assert effective_diet("nonveg", "veg") == "veg"
    assert effective_diet("nonveg", "jain") == "jain"
    assert extract_diet_from_text("something jain and gluten free") == "jain"


def test_hard_budget_in_request_is_enforced(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=5000)
    add = client.post(
        "/api/cart/items",
        headers=user.headers,
        json={"dish_id": "D0001", "quantity": 1, "hard_budget": 300},
    )
    assert add.status_code == 400
    assert add.json()["code"] == "BUDGET_EXCEEDED"

    client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 1})
    preview = client.post("/api/cart/preview", headers=user.headers, json={"hard_budget": 300})
    assert preview.status_code == 400
    assert preview.json()["code"] == "BUDGET_EXCEEDED"


def test_profile_budget_warns_and_asks_before_exceeding(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=400)
    add = client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 2})
    assert add.status_code == 200
    assert add.json()["warnings"] and "exceeds your profile budget" in add.json()["warnings"][0]

    preview = client.post("/api/cart/preview", headers=user.headers, json={})
    assert preview.status_code == 400
    assert preview.json()["code"] == "BUDGET_CONFIRMATION_REQUIRED"

    confirmed = client.post(
        "/api/cart/preview",
        headers=user.headers,
        json={"allow_profile_budget_override": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["total"] == 686
    assert confirmed.json()["warnings"]

    placed = client.post(
        "/api/orders/place",
        headers=user.headers,
        json={"preview_id": confirmed.json()["preview_id"]},
    )
    assert placed.status_code == 200
