from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.constants import normalize_allergen_values
from backend.db import SessionLocal
from backend.models import Dish, Restaurant

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_json(name: str) -> list[dict]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def seed_database(db: Session | None = None) -> dict[str, int]:
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    def run(session: Session) -> dict[str, int]:
        existing_restaurants = set(session.scalars(select(Restaurant.id)).all())
        new_restaurants = [
            Restaurant(
                id=row["id"],
                name=row["name"],
                city=row["city"],
                cuisine=row["cuisine"],
                description=row["description"],
                lat=row["lat"],
                lng=row["lng"],
                rating=row["rating"],
                open_hours=row["open_hours"],
                is_open=row["is_open"],
                price_band=row["price_band"],
            )
            for row in restaurants
            if row["id"] not in existing_restaurants
        ]
        session.add_all(new_restaurants)
        session.flush()

        existing_dishes = set(session.scalars(select(Dish.id)).all())
        new_dishes = [
            Dish(
                id=row["id"],
                restaurant_id=row["restaurant_id"],
                name=row["name"],
                veg_type=row["veg_type"],
                jain_friendly=row["jain_friendly"],
                spice_level=row["spice_level"],
                allergens=normalize_allergen_values(row["allergens"] or []),
                price=row["price"],
                prep_minutes=row["prep_minutes"],
                rating=row["rating"],
            )
            for row in dishes
            if row["id"] not in existing_dishes
        ]
        session.add_all(new_dishes)
        return {"restaurants_inserted": len(new_restaurants), "dishes_inserted": len(new_dishes)}

    if db is not None:
        return run(db)
    with SessionLocal.begin() as session:
        return run(session)


if __name__ == "__main__":
    counts = seed_database()
    print(
        f"Seed complete: inserted {counts['restaurants_inserted']} restaurants "
        f"and {counts['dishes_inserted']} dishes."
    )
