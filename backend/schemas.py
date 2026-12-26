"""Typed Pydantic schemas shared across Commerce API, MCP Server tools, and Genie UI."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=6)
    name: str = "Twiggy User"
    city: str = "Bengaluru"
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int | None = 500
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    address: str | None = None
    city: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    estimated_total_with_fees: int = 0
    prep_minutes: int
    delivery_eta_minutes: int
    rating: float
    safe_for_user: bool
    safety_block_reasons: list[str] = Field(default_factory=list)


class RestaurantSummaryOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    injection_flagged: bool = False
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    travel_minutes: int
    estimated_eta_minutes: int
    matching_safe_dishes_count: int = 0
    sample_safe_dishes: list[DishOut] = Field(default_factory=list)


class SearchRestaurantsOutput(BaseModel):
    ok: bool = True
    city: str
    user_diet: str
    user_allergens: list[str]
    user_budget: int
    restaurants: list[RestaurantSummaryOut]
    closed_matches: list[RestaurantSummaryOut] = Field(default_factory=list)
    total_matches: int
    search_note: str | None = None


class RestaurantHeaderOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    injection_flagged: bool = False
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    travel_minutes: int


class GetMenuOutput(BaseModel):
    ok: bool = True
    restaurant: RestaurantHeaderOut
    warning: str | None = None
    dishes: list[DishOut]


class CartRestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    is_open: bool
    distance_km: float
    travel_minutes: int


class CartItemOut(BaseModel):
    cart_item_id: int
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    added_by: str = "self"
    safe_for_user: bool = True
    safety_block_reasons: list[str] = Field(default_factory=list)


class CartOutput(BaseModel):
    ok: bool = True
    is_empty: bool
    restaurant: CartRestaurantOut | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    subtotal: int
    delivery_fee: int
    taxes: int
    total: int
    eta_minutes: int
    delivery_address: str | None = None
    user_budget: int
    exceeds_user_budget: bool
    requires_high_value_confirm: bool


class PreviewOrderOutput(BaseModel):
    ok: bool = True
    confirmation_id: str
    expires_at: str
    ttl_seconds: int
    restaurant: CartRestaurantOut
    items: list[CartItemOut]
    subtotal: int
    delivery_fee: int
    taxes: int
    total: int
    eta_minutes: int
    delivery_address: str
    user_budget: int
    exceeds_user_budget: bool
    budget_approval_status: str = "NOT_REQUIRED"
    requires_high_value_confirm: bool
    high_value_approval_status: str = "NOT_REQUIRED"
    high_value_approval_url: str | None = None
    warnings: list[str] = Field(default_factory=list)


class OrderTimelineStepOut(BaseModel):
    stage: str
    completed: bool
    current: bool
    eta_offset_seconds: int


class OrderDetailOut(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemOut]
    subtotal: int
    delivery_fee: int
    taxes: int
    total: int
    eta_minutes: int
    eta_remaining_minutes: int
    delivery_address: str
    status: str
    can_cancel: bool
    placed_at: str
    cancelled_at: str | None = None
    timeline: list[OrderTimelineStepOut]


class PlaceOrderOutput(BaseModel):
    ok: bool = True
    order: OrderDetailOut
    message: str


class TrackOrderOutput(BaseModel):
    ok: bool = True
    order: OrderDetailOut


class CancelOrderOutput(BaseModel):
    ok: bool = True
    order: OrderDetailOut
    reason: str | None = None
    message: str
