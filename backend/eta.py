from __future__ import annotations

import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

from backend.config import get_settings
from backend.models import Dish, Restaurant

IST = ZoneInfo("Asia/Kolkata")
OPEN_HOURS_NOW_OVERRIDE: datetime | None = None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def travel_minutes(
    from_lat: float,
    from_lng: float,
    to_lat: float,
    to_lng: float,
    speed_kmh: float | None = None,
) -> int:
    speed = speed_kmh if speed_kmh is not None else get_settings().eta_speed_kmh
    distance = haversine_km(from_lat, from_lng, to_lat, to_lng)
    return math.ceil(distance / speed * 60)


def dish_eta_minutes(dish: Dish, restaurant: Restaurant, lat: float, lng: float) -> int:
    return dish.prep_minutes + travel_minutes(restaurant.lat, restaurant.lng, lat, lng)


def is_open_in_ist(restaurant: Restaurant, now: datetime | None = None) -> bool:
    if not restaurant.is_open:
        return False
    now_ist = (now or OPEN_HOURS_NOW_OVERRIDE or datetime.now(IST)).astimezone(IST)
    current = now_ist.time().replace(tzinfo=None)
    try:
        open_text, close_text = restaurant.open_hours.split("-", 1)
        start = time.fromisoformat(open_text.strip())
        end = time.fromisoformat(close_text.strip())
    except ValueError:
        return False
    if start <= end:
        return start <= current < end
    return current >= start or current < end
