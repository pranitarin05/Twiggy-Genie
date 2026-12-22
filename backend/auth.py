from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import AuthToken, User, utcnow

PBKDF2_ITERATIONS = 210_000
TOKEN_LIFETIME_DAYS = 7


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_token(db: Session, user: User, lifetime_days: int = TOKEN_LIFETIME_DAYS) -> str:
    raw_token = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=utcnow() + timedelta(days=lifetime_days),
        )
    )
    return raw_token


def resolve_user(db: Session, raw_token: str) -> User | None:
    token = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(raw_token),
            AuthToken.revoked.is_(False),
            AuthToken.expires_at > utcnow(),
        )
    )
    if token is None:
        return None
    return db.get(User, token.user_id)


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTH_REQUIRED",
                "message": "A bearer token is required.",
                "next": "Sign up, log in, or call POST /api/eval/token and send Authorization: Bearer <token>.",
            },
        )
    raw_token = authorization.split(" ", 1)[1].strip()
    user = resolve_user(db, raw_token)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTH_INVALID",
                "message": "The bearer token is invalid or expired.",
                "next": "Log in again or request a fresh token from POST /api/eval/token.",
            },
        )
    return user


def require_city(city: str) -> tuple[float, float]:
    from backend.constants import CITY_CENTERS

    if city not in CITY_CENTERS:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "UNKNOWN_CITY",
                "message": f"Twiggy delivers in {', '.join(sorted(CITY_CENTERS))}.",
                "next": "Choose one of the supported cities.",
            },
        )
    return CITY_CENTERS[city]


def default_address(db: Session, user: User):
    from backend.models import Address

    return db.scalar(
        select(Address)
        .where(Address.user_id == user.id, Address.is_default.is_(True))
        .order_by(Address.id)
    )
