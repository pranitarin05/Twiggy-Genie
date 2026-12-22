from __future__ import annotations

import uuid

from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.auth import (
    default_address,
    get_current_user,
    hash_password,
    issue_token,
    require_city,
    verify_password,
)
from backend.config import get_settings
from backend.constants import normalize_allergen_values
from backend.db import get_db
from backend.models import Address, EvalTokenRequest, User, utcnow
from backend.schemas import (
    AuthResponse,
    EvalTokenPayload,
    LoginRequest,
    ProfileOut,
    ProfileUpdate,
    SignupRequest,
)

app = FastAPI(title="Twiggy Genie Commerce API", version="0.1.0")


def profile_out(user: User, db: Session) -> ProfileOut:
    address = default_address(db, user)
    return ProfileOut(
        id=user.id,
        name=user.name,
        email=user.email,
        diet=user.diet,
        allergens=list(user.allergens),
        default_budget=user.default_budget,
        city=user.city,
        address_line=address.line1 if address else "",
        lat=address.lat if address else 0.0,
        lng=address.lng if address else 0.0,
    )


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("select 1"))
    return {"status": "ok", "db": "ok"}


@app.post("/api/auth/signup", response_model=AuthResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "EMAIL_EXISTS",
                "message": "An account with this email already exists.",
                "next": "Log in with this email or choose a different one.",
            },
        )
    lat, lng = require_city(payload.city)
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        diet=payload.diet,
        allergens=normalize_allergen_values(payload.allergens),
        default_budget=payload.budget,
        city=payload.city,
    )
    db.add(user)
    db.flush()
    db.add(
        Address(
            user_id=user.id,
            line1=payload.address_line.strip(),
            city=payload.city,
            lat=lat,
            lng=lng,
            is_default=True,
        )
    )
    token = issue_token(db, user)
    db.commit()
    return {"token": token, "user": profile_out(user, db)}


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Email or password is incorrect.",
                "next": "Check your credentials or sign up first.",
            },
        )
    token = issue_token(db, user)
    db.commit()
    return {"token": token, "user": profile_out(user, db)}


@app.get("/api/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ProfileOut:
    return profile_out(user, db)


@app.patch("/api/profile", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.diet is not None:
        user.diet = payload.diet
    if payload.allergens is not None:
        user.allergens = normalize_allergen_values(payload.allergens)
    if payload.default_budget is not None:
        user.default_budget = payload.default_budget
    if payload.city is not None:
        lat, lng = require_city(payload.city)
        user.city = payload.city
        address = default_address(db, user)
        if address is not None:
            address.city = payload.city
            address.lat = lat
            address.lng = lng
    if payload.address_line is not None:
        address = default_address(db, user)
        if address is not None:
            address.line1 = payload.address_line.strip()
    db.commit()
    return profile_out(user, db)


@app.post("/api/eval/token")
def create_eval_token(
    payload: EvalTokenPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    ip = client_ip(request)
    cutoff = text("now() - interval '1 minute'")
    recent = db.scalar(
        select(func.count(EvalTokenRequest.id)).where(
            EvalTokenRequest.ip == ip, EvalTokenRequest.created_at >= cutoff
        )
    )
    if recent >= settings.eval_rate_limit_per_minute:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "RATE_LIMITED",
                "message": "Too many eval token requests from this IP in one minute.",
                "next": "Wait up to 60 seconds and try again.",
            },
        )

    lat, lng = require_city(payload.city)
    db.add(EvalTokenRequest(ip=ip))

    user = User(
        email=f"eval-{uuid.uuid4().hex}@eval.local",
        password_hash=None,
        name="Eval User",
        diet=payload.diet,
        allergens=normalize_allergen_values(payload.allergens),
        default_budget=payload.budget,
        city=payload.city,
    )
    db.add(user)
    db.flush()
    db.add(
        Address(
            user_id=user.id,
            line1=f"Default location in {payload.city}",
            city=payload.city,
            lat=lat,
            lng=lng,
            is_default=True,
        )
    )
    token = issue_token(db, user)
    db.commit()
    return {"token": token}
