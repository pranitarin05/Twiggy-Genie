from __future__ import annotations

import hashlib
import json
import re

from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.constants import (
    ALLERGENS,
    ALLERGEN_SYNONYMS,
    DIET_SYNONYMS,
    normalize_allergen_values,
)
from backend.errors import ToolError
from backend.eta import is_open_in_ist
from backend.models import Address, Dish, OrderPreview, Restaurant, User, utcnow

DIET_STRICTNESS = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3}

AFFIRMATIVE_PHRASES = {
    "yes", "yeah", "yep", "yup", "confirm", "confirmed", "ok", "okay",
    "go ahead", "place it", "place the order", "do it", "haan", "haa",
}
NEGATION_WORDS = ("no", "not", "nahi", "nah", "dont", "don't", "cancel", "wait", "stop", "never")


def normalize_diet_value(raw: str | None) -> str | None:
    if not raw:
        return None
    token = raw.strip().lower().replace("-", " ").replace("_", " ")
    token = re.sub(r"\s+", " ", token)
    if token in DIET_STRICTNESS:
        return token
    return DIET_SYNONYMS.get(token)


def effective_diet(profile_diet: str, chat_diet: str | None = None) -> str:
    candidates = [normalize_diet_value(profile_diet)]
    stated = normalize_diet_value(chat_diet)
    if stated:
        candidates.append(stated)
    valid = [c for c in candidates if c is not None]
    if not valid:
        raise ToolError(
            "INVALID_DIET",
            "The diet value is not recognised.",
            "Use one of: veg, jain, eggetarian, nonveg.",
        )
    return min(valid, key=lambda d: DIET_STRICTNESS[d])


def effective_allergens(
    profile_allergens: list[str] | None,
    chat_allergens: list[str] | None = None,
) -> list[str]:
    return normalize_allergen_values(list(profile_allergens or []) + list(chat_allergens or []))


def extract_allergens_from_text(text: str) -> list[str]:
    lowered = text.lower().replace("_", " ")
    matches: list[str] = []
    vocabulary = {a.replace("_", " "): a for a in ALLERGENS}
    vocabulary.update({k.replace("_", " "): v for k, v in ALLERGEN_SYNONYMS.items()})
    for phrase, canonical in vocabulary.items():
        if re.search(r"\b" + re.escape(phrase) + r"\b", lowered):
            matches.append(canonical)
    return normalize_allergen_values(matches)


def extract_diet_from_text(text: str) -> str | None:
    lowered = text.lower().replace("-", " ").replace("_", " ")
    found: list[str] = []
    for phrase, canonical in DIET_SYNONYMS.items():
        if re.search(r"\b" + re.escape(phrase) + r"\b", lowered):
            found.append(canonical)
    for word, canonical in (("jain", "jain"), ("veg", "veg"), ("vegetarian", "veg"),
                            ("eggetarian", "eggetarian"), ("nonveg", "nonveg")):
        if re.search(r"\b" + re.escape(word) + r"\b", lowered):
            found.append(canonical)
    if not found:
        return None
    return min(found, key=lambda d: DIET_STRICTNESS[d])


def constraints_from_text(text: str | None) -> tuple[str | None, list[str]]:
    if not text:
        return None, []
    return extract_diet_from_text(text), extract_allergens_from_text(text)


def diet_allows(diet: str, dish: Dish) -> bool:
    if diet == "jain":
        return dish.veg_type == "veg" and dish.jain_friendly
    if diet == "veg":
        return dish.veg_type == "veg"
    if diet == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    return True


def check_dish(
    db: Session,
    user: User,
    dish: Dish,
    *,
    chat_diet: str | None = None,
    chat_allergens: list[str] | None = None,
    now=None,
) -> None:
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None or not restaurant.is_open or not is_open_in_ist(restaurant, now):
        raise ToolError(
            "RESTAURANT_CLOSED",
            f"{restaurant.name if restaurant else 'This restaurant'} is closed right now.",
            "Choose a restaurant that is open in IST.",
        )

    allergens = effective_allergens(user.allergens, chat_allergens)
    diet = effective_diet(user.diet, chat_diet)

    if allergens:
        if not dish.allergens_known:
            raise ToolError(
                "ALLERGEN_DATA_MISSING",
                f"Allergen data is missing for {dish.name} and you have allergies ({', '.join(allergens)}).",
                "Choose a dish whose allergens are listed.",
            )
        blocked = sorted(set(allergens) & set(dish.allergens))
        if blocked:
            raise ToolError(
                "ALLERGEN_BLOCKED",
                f"{dish.name} contains {', '.join(blocked)}, which you are allergic to.",
                f"Choose a dish without {', '.join(blocked)}.",
            )

    if not diet_allows(diet, dish):
        raise ToolError(
            "DIET_BLOCKED",
            f"{dish.name} is {dish.veg_type}"
            + (" and not Jain-friendly" if diet == "jain" and not dish.jain_friendly else "")
            + f", which is not allowed for your {diet} diet.",
            f"Choose a {diet} dish.",
        )


def dish_block_reason(
    db: Session,
    user: User,
    dish: Dish,
    *,
    chat_diet: str | None = None,
    chat_allergens: list[str] | None = None,
    now=None,
) -> dict[str, str] | None:
    try:
        check_dish(db, user, dish, chat_diet=chat_diet, chat_allergens=chat_allergens, now=now)
    except ToolError as exc:
        return exc.to_dict()
    return None


def compute_cart_hash(
    user_id: str,
    items: list[dict],
    address: Address,
) -> str:
    payload = {
        "user_id": user_id,
        "items": sorted(
            [[item["dish_id"], item["quantity"], item["unit_price"]] for item in items]
        ),
        "address": [address.line1, address.city, address.lat, address.lng],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def check_budget(
    total: int,
    user: User,
    *,
    hard_budget: int | None = None,
    allow_profile_budget_override: bool = False,
) -> list[str]:
    warnings: list[str] = []
    if hard_budget is not None and total > hard_budget:
        raise ToolError(
            "BUDGET_EXCEEDED",
            f"Cart total ₹{total} exceeds your stated limit of ₹{hard_budget}.",
            "Reduce quantities or pick cheaper dishes, or state a higher limit in your request.",
        )
    if total > user.default_budget:
        if not allow_profile_budget_override:
            raise ToolError(
                "BUDGET_CONFIRMATION_REQUIRED",
                f"Cart total ₹{total} exceeds your profile budget of ₹{user.default_budget}.",
                "Warn the user and ask whether to exceed their profile budget. If they agree, "
                "call preview_order again with allow_profile_budget_override=true.",
            )
        warnings.append(
            f"Exceeds your profile budget of ₹{user.default_budget}; you confirmed this override."
        )
    return warnings


def is_user_affirmation(text: str | None) -> bool:
    if text is None:
        return True
    cleaned = text.strip().lower().strip("!., ")
    if not cleaned:
        return False
    words = set(re.findall(r"[a-z']+", cleaned))
    if words & set(NEGATION_WORDS) or "don't" in cleaned or "dont" in cleaned:
        return False
    return cleaned in AFFIRMATIVE_PHRASES


def check_preview_for_place(
    db: Session,
    user: User,
    preview: OrderPreview,
    items: list[dict],
    address: Address,
    *,
    now=None,
) -> None:
    if preview.user_id != user.id:
        raise ToolError(
            "PREVIEW_NOT_FOUND",
            "No matching order preview belongs to you.",
            "Call preview_order with your own cart first.",
            status_code=404,
        )
    if preview.used_at is None and preview.expires_at <= utcnow():
        raise ToolError(
            "PREVIEW_EXPIRED",
            "This order preview has expired (10-minute limit).",
            "Call preview_order again to get a fresh preview.",
        )
    if preview.channel == "genie" and preview.user_confirmed_at is None:
        raise ToolError(
            "USER_CONFIRMATION_REQUIRED",
            "The user has not confirmed this preview yet.",
            "Wait for the user's own 'yes' or Confirm button after this preview; "
            "a model claim that the user agreed does not count.",
        )
    expected = compute_cart_hash(user.id, items, address)
    if preview.cart_hash != expected:
        raise ToolError(
            "CART_CHANGED",
            "Your cart, prices or delivery address changed since the preview.",
            "Call preview_order again to confirm the new total.",
        )
    for item in items:
        dish = db.get(Dish, item["dish_id"])
        check_dish(
            db,
            user,
            dish,
            chat_diet=preview.chat_diet,
            chat_allergens=preview.chat_allergens,
            now=now,
        )
    check_budget(
        preview.total,
        user,
        hard_budget=preview.hard_budget,
        allow_profile_budget_override=preview.allow_profile_budget_override,
    )


def high_value_threshold() -> int:
    return get_settings().high_value_threshold
