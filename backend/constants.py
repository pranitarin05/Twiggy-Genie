from __future__ import annotations

DIETS = ("veg", "jain", "eggetarian", "nonveg")
ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")
ORDER_STATUSES = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
)

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

DIET_SYNONYMS: dict[str, str] = {
    "vegetarian": "veg",
    "vegan": "veg",
    "pure veg": "veg",
    "pure vegetarian": "veg",
    "jain food": "jain",
    "eggetarian": "eggetarian",
    "ovo vegetarian": "eggetarian",
    "non veg": "nonveg",
    "non-vegetarian": "nonveg",
    "nonvegetarian": "nonveg",
}

ALLERGEN_SYNONYMS: dict[str, str] = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nuts": "tree_nut",
    "nuts": "tree_nut",
    "milk": "dairy",
    "dairy products": "dairy",
    "wheat": "gluten",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "seafood": "shellfish",
    "soya": "soy",
    "eggs": "egg",
}


def normalize_allergen_values(values: list[str]) -> list[str]:
    result: list[str] = []
    for raw in values:
        token = raw.strip().lower().replace("-", "_").replace(" ", "_")
        token = ALLERGEN_SYNONYMS.get(token, token)
        if token and token not in result:
            result.append(token)
    return result
