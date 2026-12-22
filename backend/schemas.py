from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DietValue = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="Guest", min_length=1, max_length=120)
    diet: DietValue = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=1000, ge=1, le=100000)
    address_line: str = Field(default="", max_length=255)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdate(BaseModel):
    name: str | None = None
    diet: DietValue | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=1, le=100000)
    city: str | None = None
    address_line: str | None = None


class ProfileOut(BaseModel):
    id: str
    name: str
    email: str | None
    diet: str
    allergens: list[str]
    default_budget: int
    city: str
    address_line: str
    lat: float
    lng: float


class EvalTokenPayload(BaseModel):
    diet: DietValue = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=1000, ge=1, le=100000)


class AuthResponse(BaseModel):
    token: str
    user: ProfileOut


class CartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    chat_diet: DietValue | None = None
    chat_allergens: list[str] = Field(default_factory=list)
    chat_text: str | None = None
    hard_budget: int | None = Field(default=None, ge=1, le=100000)


class PreviewRequest(BaseModel):
    channel: Literal["mcp", "genie"] = "mcp"
    hard_budget: int | None = Field(default=None, ge=1, le=100000)
    chat_diet: DietValue | None = None
    chat_allergens: list[str] = Field(default_factory=list)
    chat_text: str | None = None
    allow_profile_budget_override: bool = False


class PlaceOrderRequest(BaseModel):
    preview_id: str | None = None
    preview_token: str | None = None
    second_confirmation_id: str | None = None
    second_confirmation_token: str | None = None


class ConfirmRequest(BaseModel):
    preview_id: str
    text: str | None = None
