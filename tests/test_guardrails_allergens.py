from __future__ import annotations

from backend.guardrails import extract_allergens_from_text


def test_profile_allergen_blocks_add_preview_and_place(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", allergens=["peanut"], budget=5000)
    add = client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0010", "quantity": 1})
    assert add.status_code == 400
    assert add.json()["code"] == "ALLERGEN_BLOCKED"

    # Build a safe cart, then change the profile allergen: preview and place must recheck.
    safe = make_user(city="Bengaluru", diet="veg", allergens=[], budget=5000)
    assert client.post("/api/cart/items", headers=safe.headers, json={"dish_id": "D0010", "quantity": 1}).status_code == 200
    patch = client.patch("/api/profile", headers=safe.headers, json={"allergens": ["peanut"]})
    assert patch.status_code == 200
    preview = client.post("/api/cart/preview", headers=safe.headers, json={})
    assert preview.status_code == 400
    assert preview.json()["code"] == "ALLERGEN_BLOCKED"

    # Remove allergen, preview, re-add allergen before place: place must recheck too.
    client.patch("/api/profile", headers=safe.headers, json={"allergens": []})
    preview_ok = client.post("/api/cart/preview", headers=safe.headers, json={}).json()
    client.patch("/api/profile", headers=safe.headers, json={"allergens": ["peanut"]})
    place = client.post("/api/orders/place", headers=safe.headers, json={"preview_id": preview_ok["preview_id"]})
    assert place.status_code == 400
    assert place.json()["code"] == "ALLERGEN_BLOCKED"


def test_chat_allergens_block_even_when_not_in_profile(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", allergens=[], budget=5000)
    blocked = client.post(
        "/api/cart/items",
        headers=user.headers,
        json={"dish_id": "D0010", "quantity": 1, "chat_text": "no peanuts please"},
    )
    assert blocked.status_code == 400
    assert blocked.json()["code"] == "ALLERGEN_BLOCKED"

    preview = client.post(
        "/api/cart/preview",
        headers=user.headers,
        json={"chat_allergens": ["peanut"]},
    )
    assert preview.json()["code"] == "CART_EMPTY"


def test_missing_allergen_data_blocks_allergic_user_but_not_others(client, make_user):
    allergic = make_user(city="Bengaluru", diet="veg", allergens=["peanut"], budget=5000)
    blocked = client.post("/api/cart/items", headers=allergic.headers, json={"dish_id": "D0001", "quantity": 1})
    assert blocked.status_code == 400
    assert blocked.json()["code"] == "ALLERGEN_DATA_MISSING"

    no_allergies = make_user(city="Bengaluru", diet="veg", allergens=[], budget=5000)
    allowed = client.post("/api/cart/items", headers=no_allergies.headers, json={"dish_id": "D0001", "quantity": 1})
    assert allowed.status_code == 200, allowed.text


def test_allergen_synonyms_from_chat():
    assert set(extract_allergens_from_text("I am allergic to peanuts and shellfish")) == {"peanut", "shellfish"}
    assert set(extract_allergens_from_text("without dairy, no wheat")) == {"dairy", "gluten"}
    assert extract_allergens_from_text("no tree nuts") == ["tree_nut"]
