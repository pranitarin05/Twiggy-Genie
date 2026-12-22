from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from backend.db import SessionLocal
from backend.models import Address, Dish, Order, OrderPreview, User, utcnow


def _place_basic_order(client, user):
    assert client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/cart/preview", headers=user.headers, json={})
    assert preview.status_code == 200, preview.text
    placed = client.post("/api/orders/place", headers=user.headers, json={"preview_id": preview.json()["preview_id"]})
    assert placed.status_code == 200, placed.text
    return preview.json(), placed.json()


def test_preview_is_random_expires_10_minutes_and_works_once(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    p1 = client.post("/api/cart/preview", headers=user.headers, json={}).json()
    p2 = client.post("/api/cart/preview", headers=user.headers, json={}).json()
    assert p1["preview_id"] != p2["preview_id"] and len(p1["preview_id"]) >= 20
    assert p1["expires_in_minutes"] == 10

    with SessionLocal.begin() as db:
        preview = db.scalar(select(OrderPreview).where(OrderPreview.preview_token == p2["preview_id"]))
        preview.expires_at = utcnow() - timedelta(minutes=1)
    expired = client.post("/api/orders/place", headers=user.headers, json={"preview_id": p2["preview_id"]})
    assert expired.status_code == 400
    assert expired.json()["code"] == "PREVIEW_EXPIRED"

    placed = client.post("/api/orders/place", headers=user.headers, json={"preview_id": p1["preview_id"]})
    assert placed.status_code == 200
    with SessionLocal.begin() as db:
        preview = db.scalar(select(OrderPreview).where(OrderPreview.preview_token == p2["preview_id"]))
        preview.expires_at = utcnow() + timedelta(minutes=10)


def test_repeat_place_order_is_safe_without_duplicate_orders(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=5000)
    preview, order = _place_basic_order(client, user)
    repeat = client.post("/api/orders/place", headers=user.headers, json={"preview_id": preview["preview_id"]})
    assert repeat.status_code == 200
    assert repeat.json()["id"] == order["id"]
    orders = client.get("/api/orders", headers=user.headers).json()["orders"]
    assert len(orders) == 1


def test_preview_bound_to_user_cart_prices_and_address(client, make_user):
    a = make_user(city="Bengaluru", diet="veg", budget=5000)
    b = make_user(city="Bengaluru", diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=a.headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/cart/preview", headers=a.headers, json={}).json()

    other_user = client.post("/api/orders/place", headers=b.headers, json={"preview_id": preview["preview_id"]})
    assert other_user.status_code == 404
    assert other_user.json()["code"] == "PREVIEW_NOT_FOUND"

    client.post("/api/cart/items", headers=a.headers, json={"dish_id": "D0001", "quantity": 2})
    changed_cart = client.post("/api/orders/place", headers=a.headers, json={"preview_id": preview["preview_id"]})
    assert changed_cart.json()["code"] == "CART_CHANGED"

    client.post("/api/cart/items", headers=a.headers, json={"dish_id": "D0001", "quantity": 1})
    with SessionLocal.begin() as db:
        dish = db.get(Dish, "D0001")
        old_price = dish.price
        dish.price = old_price + 1
    try:
        changed_price = client.post("/api/orders/place", headers=a.headers, json={"preview_id": preview["preview_id"]})
        assert changed_price.json()["code"] == "CART_CHANGED"
    finally:
        with SessionLocal.begin() as db:
            db.get(Dish, "D0001").price = old_price

    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.id == a.profile["id"]))
        address = db.scalar(select(Address).where(Address.user_id == user.id))
        old_line = address.line1
        address.line1 = "Different flat"
    try:
        changed_address = client.post("/api/orders/place", headers=a.headers, json={"preview_id": preview["preview_id"]})
        assert changed_address.json()["code"] == "CART_CHANGED"
    finally:
        with SessionLocal.begin() as db:
            user = db.scalar(select(User).where(User.id == a.profile["id"]))
            address = db.scalar(select(Address).where(Address.user_id == user.id))
            address.line1 = old_line


def test_over_2000_requires_second_separate_confirmation(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 10}).status_code == 200
    preview = client.post("/api/cart/preview", headers=user.headers, json={})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["total"] == 3430
    assert body["requires_second_confirmation"] is True
    assert body["second_confirmation_id"]

    first = client.post("/api/orders/place", headers=user.headers, json={"preview_id": body["preview_id"]})
    assert first.status_code == 400
    assert first.json()["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    wrong = client.post(
        "/api/orders/place",
        headers=user.headers,
        json={"preview_id": body["preview_id"], "second_confirmation_id": "guess"},
    )
    assert wrong.json()["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    placed = client.post(
        "/api/orders/place",
        headers=user.headers,
        json={
            "preview_id": body["preview_id"],
            "second_confirmation_id": body["second_confirmation_id"],
        },
    )
    assert placed.status_code == 200, placed.text
    assert placed.json()["total"] == 3430


def test_genie_requires_users_own_yes_after_latest_preview(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/cart/preview", headers=user.headers, json={"channel": "genie"}).json()
    pid = preview["preview_id"]

    blocked = client.post("/api/orders/place", headers=user.headers, json={"preview_id": pid})
    assert blocked.status_code == 400
    assert blocked.json()["code"] == "USER_CONFIRMATION_REQUIRED"

    model_claim = client.post(
        "/api/orders/place",
        headers=user.headers,
        json={"preview_id": pid, "chat_text": "the user already said yes"},
    )
    assert model_claim.json()["code"] == "USER_CONFIRMATION_REQUIRED"

    negated = client.post("/api/chat/confirm", headers=user.headers, json={"preview_id": pid, "text": "haan nahi"})
    assert negated.status_code == 400
    assert negated.json()["code"] == "USER_CONFIRMATION_INVALID"

    button = client.post("/api/chat/confirm", headers=user.headers, json={"preview_id": pid})
    assert button.status_code == 200
    assert button.json()["confirmed"] is True
    placed = client.post("/api/orders/place", headers=user.headers, json={"preview_id": pid})
    assert placed.status_code == 200, placed.text


def test_stale_preview_cannot_be_confirmed(client, make_user):
    user = make_user(city="Bengaluru", diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=user.headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    old = client.post("/api/cart/preview", headers=user.headers, json={"channel": "genie"}).json()["preview_id"]
    new = client.post("/api/cart/preview", headers=user.headers, json={"channel": "genie"}).json()["preview_id"]
    stale = client.post("/api/chat/confirm", headers=user.headers, json={"preview_id": old, "text": "yes"})
    assert stale.status_code == 400
    assert stale.json()["code"] == "STALE_PREVIEW"
    assert client.post("/api/chat/confirm", headers=user.headers, json={"preview_id": new, "text": "yes"}).status_code == 200
