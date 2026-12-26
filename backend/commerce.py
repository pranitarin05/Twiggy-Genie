from __future__ import annotations

import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import default_address
from backend.config import get_settings
from backend.errors import ToolError
from backend.eta import dish_eta_minutes, is_open_in_ist
from backend.guardrails import (
    check_budget,
    check_dish,
    check_preview_for_place,
    compute_cart_hash,
    constraints_from_text,
    dish_block_reason,
    high_value_threshold,
    is_user_affirmation,
)
from backend.models import (
    Address,
    CartItem,
    Dish,
    Order,
    OrderEvent,
    OrderItem,
    OrderPreview,
    Restaurant,
    User,
    utcnow,
)
from backend.sanitize import sanitize_catalog_text, wrap_untrusted

NEXT_TRANSITIONS = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED", "PREPARING"}


def _address(db: Session, user: User) -> Address:
    address = default_address(db, user)
    if address is None:
        raise ToolError(
            "ADDRESS_MISSING",
            "You do not have a delivery address yet.",
            "Set a default address on your profile first.",
        )
    return address


def _cart_rows(db: Session, user: User) -> list[dict]:
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    rows: list[dict] = []
    for item in items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            continue
        rows.append(
            {
                "dish_id": dish.id,
                "restaurant_id": dish.restaurant_id,
                "name": sanitize_catalog_text(dish.name),
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": list(dish.allergens),
                "allergens_known": dish.allergens_known,
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": dish.price * item.quantity,
            }
        )
    return sorted(rows, key=lambda row: row["dish_id"])


def _cart_view(db: Session, user: User, warnings: list[str] | None = None) -> dict:
    rows = _cart_rows(db, user)
    return {
        "items": rows,
        "restaurant_id": rows[0]["restaurant_id"] if rows else None,
        "total": sum(row["line_total"] for row in rows),
        "profile_budget": user.default_budget,
        "warnings": warnings or [],
    }


def _order_out(db: Session, order: Order) -> dict:
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    events = db.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)
    ).all()
    return {
        "id": order.id,
        "status": order.status,
        "restaurant_id": order.restaurant_id,
        "total": order.total,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": sanitize_catalog_text(item.name),
                "unit_price": item.unit_price,
                "quantity": item.quantity,
            }
            for item in items
        ],
        "events": [
            {
                "status": event.status,
                "note": event.note,
                "at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ],
    }


def _merge_chat_constraints(
    chat_text: str | None,
    chat_diet: str | None,
    chat_allergens: list[str] | None,
) -> tuple[str | None, list[str] | None]:
    text_diet, text_allergens = constraints_from_text(chat_text)
    diet = chat_diet or text_diet
    allergens = list(chat_allergens or []) + list(text_allergens)
    return diet, allergens or None


def search_restaurants(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    max_price: int | None = None,
    price_band: int | None = None,
    query: str | None = None,
    limit: int = 20,
    show_upcoming: bool = False,
) -> dict:
    target_city = city or user.city
    address = _address(db, user)
    stmt = select(Restaurant).where(Restaurant.city == target_city, Restaurant.is_open.is_(True))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(cuisine))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if query:
        pattern = f"%{query}%"
        stmt = stmt.where(Restaurant.name.ilike(pattern) | Restaurant.cuisine.ilike(pattern))
    restaurants = db.scalars(stmt).all()
    open_restaurants = [r for r in restaurants if is_open_in_ist(r)]
    if not open_restaurants:
        if not show_upcoming:
            return {"restaurants": [], "city": target_city}
        open_restaurants = restaurants

    dishes = db.scalars(
        select(Dish).where(Dish.restaurant_id.in_([r.id for r in open_restaurants]))
    ).all()
    by_restaurant: dict[str, list[Dish]] = {}
    for dish in dishes:
        by_restaurant.setdefault(dish.restaurant_id, []).append(dish)

    results = []
    for restaurant in open_restaurants:
        menu = by_restaurant.get(restaurant.id, [])
        if veg_only and not any(dish.veg_type == "veg" for dish in menu):
            continue
        if not menu:
            continue
        prices = [dish.price for dish in menu]
        etas = [dish_eta_minutes(dish, restaurant, address.lat, address.lng) for dish in menu]
        if max_price is not None and min(prices) > max_price:
            continue
        if max_eta_minutes is not None and min(etas) > max_eta_minutes:
            continue
        results.append(
            {
                "id": restaurant.id,
                "name": sanitize_catalog_text(restaurant.name),
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": restaurant.rating,
                "open_hours": restaurant.open_hours,
                "price_band": restaurant.price_band,
                "min_price": min(prices),
                "min_eta_minutes": min(etas),
                "description": wrap_untrusted(restaurant.description),
            }
        )
    results.sort(key=lambda row: (-row["rating"], row["min_eta_minutes"], row["id"]))
    return {"restaurants": results[: max(1, min(limit, 50))], "city": target_city}


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    veg_only: bool = False,
    max_price: int | None = None,
    max_eta_minutes: int | None = None,
    max_spice_level: int | None = None,
    min_rating: float | None = None,
    dish_query: str | None = None,
    chat_diet: str | None = None,
    chat_allergens: list[str] | None = None,
    chat_text: str | None = None,
    limit: int = 50,
) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise ToolError(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant {restaurant_id} does not exist.",
            "Call search_restaurants to find a valid restaurant id.",
            status_code=404,
        )
    if not is_open_in_ist(restaurant):
        raise ToolError(
            "RESTAURANT_CLOSED",
            f"{sanitize_catalog_text(restaurant.name)} is closed right now.",
            "Choose a restaurant that is open in IST.",
        )
    address = _address(db, user)
    chat_diet, chat_allergens = _merge_chat_constraints(chat_text, chat_diet, chat_allergens)
    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    if veg_only:
        stmt = stmt.where(Dish.veg_type == "veg")
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if max_spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice_level)
    if min_rating is not None:
        stmt = stmt.where(Dish.rating >= min_rating)
    if dish_query:
        stmt = stmt.where(Dish.name.ilike(f"%{dish_query}%"))
    dishes = db.scalars(stmt).all()

    out = []
    for dish in dishes:
        eta = dish_eta_minutes(dish, restaurant, address.lat, address.lng)
        if max_eta_minutes is not None and eta > max_eta_minutes:
            continue
        block = dish_block_reason(
            db, user, dish, chat_diet=chat_diet, chat_allergens=chat_allergens
        )
        out.append(
            {
                "id": dish.id,
                "name": sanitize_catalog_text(dish.name),
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens),
                "allergens_known": dish.allergens_known,
                "price": dish.price,
                "prep_minutes": dish.prep_minutes,
                "eta_minutes": eta,
                "rating": dish.rating,
                "allowed_for_user": block is None,
                "block_reason": block,
            }
        )
    out.sort(key=lambda row: row["id"])
    return {
        "restaurant": {
            "id": restaurant.id,
            "name": sanitize_catalog_text(restaurant.name),
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "description": wrap_untrusted(restaurant.description),
        },
        "dishes": out[: max(1, min(limit, 100))],
    }


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    *,
    chat_diet: str | None = None,
    chat_allergens: list[str] | None = None,
    chat_text: str | None = None,
    hard_budget: int | None = None,
) -> dict:
    if quantity < 0 or quantity > 50:
        raise ToolError(
            "INVALID_QUANTITY",
            "Quantity must be between 0 and 50.",
            "Use a positive quantity to add or change an item, or 0 to remove it.",
        )
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise ToolError(
            "DISH_NOT_FOUND",
            f"Dish {dish_id} does not exist.",
            "Call get_menu to find a valid dish id.",
            status_code=404,
        )
    existing = db.scalar(
        select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id)
    )
    if quantity == 0:
        if existing is not None:
            db.delete(existing)
            db.commit()
        return _cart_view(db, user)

    chat_diet, chat_allergens = _merge_chat_constraints(chat_text, chat_diet, chat_allergens)
    check_dish(db, user, dish, chat_diet=chat_diet, chat_allergens=chat_allergens)

    other = db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id, CartItem.restaurant_id != dish.restaurant_id
        )
    )
    if other is not None:
        raise ToolError(
            "CART_RESTAURANT_MISMATCH",
            "Your cart already contains items from another restaurant.",
            "Remove or set those quantities to 0 before adding from a different restaurant.",
        )

    rows = [row for row in _cart_rows(db, user) if row["dish_id"] != dish_id]
    total = sum(row["line_total"] for row in rows) + dish.price * quantity
    warnings: list[str] = []
    if hard_budget is not None:
        warnings = check_budget(total, user, hard_budget=hard_budget)
    elif total > user.default_budget:
        warnings.append(
            f"Warning: cart total ₹{total} exceeds your profile budget of ₹{user.default_budget}. "
            "Confirm before previewing or ordering above your budget."
        )

    if existing is None:
        db.add(
            CartItem(
                user_id=user.id,
                restaurant_id=dish.restaurant_id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
            )
        )
    else:
        existing.quantity = quantity
        existing.unit_price = dish.price
    db.commit()
    view = _cart_view(db, user, warnings)
    return view


def view_cart(db: Session, user: User) -> dict:
    return _cart_view(db, user)


def clear_cart(db: Session, user: User) -> dict:
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    for item in items:
        db.delete(item)
    db.commit()
    return _cart_view(db, user)


def preview_order(
    db: Session,
    user: User,
    *,
    channel: str = "mcp",
    hard_budget: int | None = None,
    chat_diet: str | None = None,
    chat_allergens: list[str] | None = None,
    chat_text: str | None = None,
    allow_profile_budget_override: bool = False,
) -> dict:
    chat_diet, chat_allergens = _merge_chat_constraints(chat_text, chat_diet, chat_allergens)
    items = _cart_rows(db, user)
    if not items:
        raise ToolError(
            "CART_EMPTY",
            "Your cart is empty.",
            "Call add_to_cart with a dish that passes your diet and allergen rules first.",
        )
    for item in items:
        dish = db.get(Dish, item["dish_id"])
        check_dish(db, user, dish, chat_diet=chat_diet, chat_allergens=chat_allergens)
    total = sum(item["line_total"] for item in items)
    warnings = check_budget(
        total,
        user,
        hard_budget=hard_budget,
        allow_profile_budget_override=allow_profile_budget_override,
    )
    address = _address(db, user)
    cart_hash = compute_cart_hash(user.id, items, address)
    preview_token = secrets.token_urlsafe(24)
    high_value = total > high_value_threshold()
    second_token = secrets.token_urlsafe(24) if high_value else None
    ttl = get_settings().preview_ttl_minutes

    db.add(
        OrderPreview(
            preview_token=preview_token,
            user_id=user.id,
            address_id=address.id,
            cart_hash=cart_hash,
            total=total,
            channel=channel,
            hard_budget=hard_budget,
            chat_diet=chat_diet,
            chat_allergens=chat_allergens,
            allow_profile_budget_override=allow_profile_budget_override,
            requires_second_confirmation=high_value,
            second_confirmation_token=second_token,
            expires_at=utcnow() + timedelta(minutes=ttl),
        )
    )
    db.commit()
    next_step = (
        "Wait for the user's own 'yes' or Confirm button, then call POST /api/chat/confirm "
        "with this preview_id before calling place_order."
        if channel == "genie"
        else "Show the total to the user and call place_order with this preview_id."
    )
    if high_value:
        next_step += (
            " Because the total exceeds ₹2,000, place_order also requires the separate "
            "second_confirmation_id returned here after a second confirmation."
        )
    return {
        "preview_id": preview_token,
        "preview_token": preview_token,
        "expires_in_minutes": ttl,
        "expires_at": (utcnow() + timedelta(minutes=ttl)).isoformat(),
        "items": items,
        "total": total,
        "requires_second_confirmation": high_value,
        "second_confirmation_id": second_token,
        "warnings": warnings,
        "next": next_step,
    }


def confirm_user_preview(db: Session, user: User, preview_id: str, text: str | None = None) -> dict:
    preview = db.scalar(
        select(OrderPreview).where(
            OrderPreview.preview_token == preview_id, OrderPreview.user_id == user.id
        )
    )
    if preview is None:
        raise ToolError(
            "PREVIEW_NOT_FOUND",
            "No matching order preview belongs to you.",
            "Call preview_order first.",
            status_code=404,
        )
    if preview.used_at is not None:
        raise ToolError(
            "PREVIEW_USED",
            "This preview has already been used to place an order.",
            "Call preview_order again for a new confirmation.",
        )
    if preview.expires_at <= utcnow():
        raise ToolError(
            "PREVIEW_EXPIRED",
            "This preview has expired.",
            "Call preview_order again.",
        )
    latest = db.scalar(
        select(OrderPreview)
        .where(OrderPreview.user_id == user.id, OrderPreview.used_at.is_(None))
        .order_by(OrderPreview.created_at.desc(), OrderPreview.id.desc())
    )
    if latest is not None and latest.id != preview.id:
        raise ToolError(
            "STALE_PREVIEW",
            "A newer preview exists; confirming an older preview is not allowed.",
            "Confirm the latest preview_id returned by preview_order.",
        )
    if not is_user_affirmation(text):
        raise ToolError(
            "USER_CONFIRMATION_INVALID",
            "That message is not an unambiguous confirmation.",
            "Ask the user to say 'yes' clearly or press the Confirm button.",
        )
    preview.user_confirmed_at = utcnow()
    db.commit()
    return {"confirmed": True, "preview_id": preview.preview_token}


def place_order(
    db: Session,
    user: User,
    *,
    preview_id: str | None = None,
    preview_token: str | None = None,
    second_confirmation_id: str | None = None,
    second_confirmation_token: str | None = None,
) -> dict:
    token = preview_id or preview_token
    if not token:
        raise ToolError(
            "PREVIEW_REQUIRED",
            "A preview_id from preview_order is required to place an order.",
            "Call preview_order first, then pass its preview_id here.",
        )
    preview = db.scalar(select(OrderPreview).where(OrderPreview.preview_token == token))
    if preview is None or preview.user_id != user.id:
        raise ToolError(
            "PREVIEW_NOT_FOUND",
            "No matching order preview belongs to you.",
            "Call preview_order with your own cart first.",
            status_code=404,
        )
    if preview.used_at is not None and preview.order_id:
        return _order_out(db, db.get(Order, preview.order_id))

    items = _cart_rows(db, user)
    address = _address(db, user)
    check_preview_for_place(db, user, preview, items, address)

    if preview.requires_second_confirmation:
        supplied = second_confirmation_id or second_confirmation_token
        expected = preview.second_confirmation_token or ""
        if not supplied or not secrets.compare_digest(supplied, expected):
            raise ToolError(
                "HIGH_VALUE_CONFIRMATION_REQUIRED",
                f"Total ₹{preview.total} exceeds ₹{high_value_threshold()}; a second, separate confirmation is required.",
                "Ask the user to confirm the high total, then call place_order again with "
                "second_confirmation_id from preview_order.",
            )

    order = Order(
        user_id=user.id,
        restaurant_id=items[0]["restaurant_id"],
        address_id=address.id,
        preview_token=token,
        status="PLACED",
        total=preview.total,
    )
    db.add(order)
    db.flush()
    for item in items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                name=item["name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
            )
        )
    db.add(OrderEvent(order_id=order.id, status="PLACED", note="Order placed after preview"))
    preview.used_at = utcnow()
    preview.order_id = order.id
    db.commit()
    return _order_out(db, order)


def get_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise ToolError(
            "ORDER_NOT_FOUND",
            "No matching order belongs to you.",
            "Call track_order with an order id from your own place_order call.",
            status_code=404,
        )
    return _order_out(db, order)


def track_order(db: Session, user: User, order_id: str) -> dict:
    return get_order(db, user, order_id)


def cancel_order(db: Session, user: User, order_id: str) -> dict:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise ToolError(
            "ORDER_NOT_FOUND",
            "No matching order belongs to you.",
            "Check your own order ids with GET /api/orders.",
            status_code=404,
        )
    if order.status not in CANCELLABLE_STATUSES:
        raise ToolError(
            "CANCEL_NOT_ALLOWED",
            f"An order in {order.status} cannot be cancelled.",
            "Cancellation is allowed only before the order goes out for delivery (PLACED, ACCEPTED, PREPARING).",
        )
    order.status = "CANCELLED"
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", note="Cancelled by user"))
    db.commit()
    return _order_out(db, order)


def advance_order(db: Session, order_id: str, user: User | None = None) -> dict:
    order = db.get(Order, order_id)
    if order is None or (user is not None and order.user_id != user.id):
        raise ToolError(
            "ORDER_NOT_FOUND",
            "No matching order belongs to you.",
            "Check your own order ids with GET /api/orders.",
            status_code=404,
        )
    next_status = NEXT_TRANSITIONS.get(order.status)
    if next_status is None:
        raise ToolError(
            "ILLEGAL_TRANSITION",
            f"An order in {order.status} cannot advance further.",
            "Terminal states (DELIVERED, CANCELLED) cannot change status.",
        )
    order.status = next_status
    db.add(OrderEvent(order_id=order.id, status=next_status, note="Simulator step"))
    db.commit()
    return _order_out(db, order)
