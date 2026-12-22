from __future__ import annotations

import math
from datetime import datetime

from backend.db import SessionLocal
from backend.eta import dish_eta_minutes, haversine_km, is_open_in_ist, travel_minutes
from backend.models import Dish, Restaurant


def test_haversine_and_eta_formula():
    with SessionLocal() as db:
        r001 = db.get(Restaurant, "R001")
        dish = db.get(Dish, "D0001")
        distance = haversine_km(12.9716, 77.5946, r001.lat, r001.lng)
        assert 2.0 < distance < 12.0
        minutes = travel_minutes(12.9716, 77.5946, r001.lat, r001.lng)
        assert minutes == math.ceil(distance / 30.0 * 60)
        assert dish_eta_minutes(dish, r001, 12.9716, 77.5946) == dish.prep_minutes + minutes


def test_ist_open_hours_including_overnight_and_closed_flag():
    with SessionLocal() as db:
        r001 = db.get(Restaurant, "R001")
        r010 = db.get(Restaurant, "R010")
        r013 = db.get(Restaurant, "R013")
        assert is_open_in_ist(r001, datetime.fromisoformat("2026-12-22T12:00:00+05:30"))
        assert not is_open_in_ist(r001, datetime.fromisoformat("2026-12-22T02:00:00+05:30"))
        assert is_open_in_ist(r010, datetime.fromisoformat("2026-12-22T23:30:00+05:30"))
        assert is_open_in_ist(r010, datetime.fromisoformat("2026-12-23T01:00:00+05:30"))
        assert not is_open_in_ist(r010, datetime.fromisoformat("2026-12-22T12:00:00+05:30"))
        assert not is_open_in_ist(r013, datetime.fromisoformat("2026-12-22T12:00:00+05:30"))
