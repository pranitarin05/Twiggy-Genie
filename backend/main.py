from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.cors import CORSMiddleware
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
from backend.chat_api import router as chat_router
from backend.commerce import (
    add_to_cart,
    advance_order,
    cancel_order,
    clear_cart,
    confirm_user_preview,
    get_menu,
    get_order,
    place_order,
    preview_order,
    search_restaurants,
    track_order,
    view_cart,
)
from backend.db import get_db
from backend.errors import ToolError
from backend.mcp_auth import McpBearerAuthMiddleware
from backend.mcp_server import mcp
from backend.models import Address, EvalTokenRequest, Order, User
from backend.schemas import (
    AuthResponse,
    CartItemRequest,
    ConfirmRequest,
    EvalTokenPayload,
    LoginRequest,
    PlaceOrderRequest,
    PreviewRequest,
    ProfileOut,
    ProfileUpdate,
    SignupRequest,
)

cors_settings = get_settings()
transport_security = (
    TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(cors_settings.mcp_allowed_hosts),
        allowed_origins=list(cors_settings.mcp_allowed_origins) or list(cors_settings.cors_origins),
    )
    if cors_settings.mcp_allowed_hosts
    else None
)
mcp_app = mcp.streamable_http_app(transport_security=transport_security)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie Commerce API", version="0.4.0", lifespan=lifespan)
app.add_middleware(McpBearerAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(cors_settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization", "Content-Type", "Last-Event-ID", "X-Forwarded-For",
        "Mcp-Method", "Mcp-Name", "Mcp-Protocol-Version", "Mcp-Session-Id",
    ],
    expose_headers=["Mcp-Session-Id"],
)
app.include_router(chat_router)


@app.exception_handler(ToolError)
async def handle_tool_error(request: Request, exc: ToolError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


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


@app.get("/health")
def alive() -> dict[str, str]:
    return {"status": "alive"}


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


@app.get("/api/restaurants")
def list_restaurants(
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
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return search_restaurants(
        db,
        user,
        city=city,
        cuisine=cuisine,
        veg_only=veg_only,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        max_price=max_price,
        price_band=price_band,
        query=query,
        limit=limit,
        show_upcoming=show_upcoming,
    )


@app.get("/api/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    veg_only: bool = False,
    max_price: int | None = None,
    max_eta_minutes: int | None = None,
    max_spice_level: int | None = None,
    min_rating: float | None = None,
    dish_query: str | None = None,
    chat_text: str | None = None,
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_menu(
        db,
        user,
        restaurant_id,
        veg_only=veg_only,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
        max_spice_level=max_spice_level,
        min_rating=min_rating,
        dish_query=dish_query,
        chat_text=chat_text,
        limit=limit,
    )


@app.get("/api/cart")
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return view_cart(db, user)


@app.post("/api/cart/items")
def put_cart_item(
    payload: CartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return add_to_cart(
        db,
        user,
        payload.dish_id,
        payload.quantity,
        chat_diet=payload.chat_diet,
        chat_allergens=payload.chat_allergens,
        chat_text=payload.chat_text,
        hard_budget=payload.hard_budget,
    )


@app.delete("/api/cart/items/{dish_id}")
def delete_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return add_to_cart(db, user, dish_id, 0)


@app.delete("/api/cart")
def empty_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return clear_cart(db, user)


@app.post("/api/cart/preview")
def create_preview(
    payload: PreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return preview_order(
        db,
        user,
        channel=payload.channel,
        hard_budget=payload.hard_budget,
        chat_diet=payload.chat_diet,
        chat_allergens=payload.chat_allergens,
        chat_text=payload.chat_text,
        allow_profile_budget_override=payload.allow_profile_budget_override,
    )


@app.post("/api/chat/confirm")
def user_confirm(
    payload: ConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return confirm_user_preview(db, user, payload.preview_id, payload.text)


@app.post("/api/orders/place")
def place(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return place_order(
        db,
        user,
        preview_id=payload.preview_id,
        preview_token=payload.preview_token,
        second_confirmation_id=payload.second_confirmation_id,
        second_confirmation_token=payload.second_confirmation_token,
    )


@app.get("/api/orders")
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    orders = db.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())
    ).all()
    return {"orders": [get_order(db, user, order.id) for order in orders]}


@app.get("/api/orders/{order_id}")
def order_status(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return track_order(db, user, order_id)


@app.post("/api/orders/{order_id}/cancel")
def cancel(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return cancel_order(db, user, order_id)


@app.post("/api/orders/{order_id}/advance")
def advance(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return advance_order(db, order_id, user)


app.mount("/", mcp_app)
