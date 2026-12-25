from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.guardrails import constraints_from_text, effective_diet

AMBIGUOUS_PHRASES = ("something nice", "anything", "surprise me", "whatever")
EDIT_PHRASES = ("make it", "make them", "change it", "swap the", "remove the")
FOOD_WORDS = (
    "order", "get", "want", "eat", "lunch", "dinner", "breakfast", "snack", "dessert",
    "biryani", "dosa", "paneer", "curry", "rice", "noodles", "pizza", "salad", "thali",
    "spicy", "light", "mild", "veg", "jain", "nonveg", "chicken", "egg", "prawn",
    "bhature", "paratha", "upma", "idli", "chaat", "brownie", "kathi", "roll",
    "food", "cuisine", "chinese", "biryani", "allergic", "allergy", "soy", "peanut",
    "dairy", "gluten", "shellfish", "nut", "egg", "office", "two",
)


@dataclass
class IntentConstraints:
    diet: str | None = None
    allergens: list[str] = field(default_factory=list)
    hard_budget: int | None = None
    max_eta_minutes: int | None = None
    min_spice_level: int | None = None
    max_spice_level: int | None = None
    quantity: int | None = None
    keywords: list[str] = field(default_factory=list)
    ambiguous: bool = False
    is_edit: bool = False


def parse_intent(text: str, cart: dict, profile_diet: str) -> IntentConstraints:
    lowered = text.lower()
    chat_diet, chat_allergens = constraints_from_text(text)
    diet = effective_diet(profile_diet, chat_diet)
    out = IntentConstraints(diet=diet, allergens=chat_allergens)

    budget_match = re.search(r"(?:under|below|less than|budget of|max)\s*₹?\s*(\d{2,5})", lowered)
    if budget_match:
        out.hard_budget = int(budget_match.group(1))

    eta_match = re.search(r"(?:in|within|arrives in)\s*(\d{1,3})\s*(?:min|minutes)", lowered)
    if eta_match:
        out.max_eta_minutes = int(eta_match.group(1))

    if any(word in lowered for word in ("spicy", "hot", "chilli", "masala")):
        out.min_spice_level = 3
    if any(word in lowered for word in ("light", "mild", "not spicy", "less spicy")):
        out.max_spice_level = 2

    qty_match = re.search(r"(?:order\s+)?(\d{1,2})\s+(?:[a-z]+\s+){0,2}", lowered)
    if qty_match and not eta_match:
        out.quantity = int(qty_match.group(1))

    out.keywords = [
        word for word in ("paneer", "biryani", "dosa", "prawn", "egg", "fried rice", "curry",
                          "noodles", "brownie", "upma", "idli", "paratha", "bhature", "salad", "chaat")
        if word in lowered
    ]

    out.is_edit = any(word in lowered for word in EDIT_PHRASES)
    vague = any(word in lowered for word in AMBIGUOUS_PHRASES)
    no_food_words = not any(word in lowered for word in FOOD_WORDS)
    out.ambiguous = (out.is_edit and not cart.get("items")) or vague or no_food_words
    return out
