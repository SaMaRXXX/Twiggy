"""Core Twiggy Commerce domain logic shared by REST API, MCP Server, and Genie Agent."""

from __future__ import annotations

import hmac
import math
import secrets
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import (
    CITY_CENTROIDS,
    CONFIRMATION_TTL_SECONDS,
    HIGH_VALUE_THRESHOLD_INR,
    ORDER_STAGE_SECONDS,
    PUBLIC_BASE_URL,
    resolve_address_coords,
)
from backend.guardrails import (
    compute_cart_hash,
    is_dish_allowed_for_diet,
    is_dish_safe_for_allergens,
    normalize_city,
    requires_high_value_reconfirmation,
    sanitize_friend_name,
    sanitize_untrusted_text,
)
from backend.models import CartItem, Dish, Order, OrderConfirmation, Restaurant, User

ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STAGES = {"PLACED", "ACCEPTED", "PREPARING"}


class CommerceError(Exception):
    """Domain error with machine-readable code for API & MCP responses."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error_code": self.code,
            "error": self.message,
            **self.details,
        }


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.asin(min(1.0, math.sqrt(a)))


def compute_travel_minutes(user: User, restaurant: Restaurant) -> tuple[float, int]:
    dist = haversine_km(user.lat, user.lng, restaurant.lat, restaurant.lng)
    travel = max(4, round(dist * 2.5))
    return round(dist, 2), travel


def _dish_safety_for_user(user: User, dish: Dish) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    diet_ok, diet_reason = is_dish_allowed_for_diet(user.diet, dish.veg_type, dish.jain_friendly)
    if not diet_ok and diet_reason:
        reasons.append(diet_reason)
    allergen_ok, conflicts = is_dish_safe_for_allergens(user.allergens or [], dish.allergens or [], dish.veg_type)
    if not allergen_ok:
        reasons.append(f"Contains user allergen(s): {', '.join(conflicts)}")
    return len(reasons) == 0, reasons


def _serialize_dish(dish: Dish, travel_minutes: int, user: User) -> dict[str, Any]:
    safe, reasons = _dish_safety_for_user(user, dish)
    _, _, est_total = _compute_fees(dish.price)
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "estimated_total_with_fees": est_total,
        "prep_minutes": dish.prep_minutes,
        "delivery_eta_minutes": dish.prep_minutes + travel_minutes,
        "rating": dish.rating,
        "safe_for_user": safe,
        "safety_block_reasons": reasons,
    }


def search_restaurants(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: int | None = None,
    max_total: int | None = None,
    quantity: int = 1,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    only_open: bool = True,
    limit: int = 12,
    sanitize_descriptions: bool = True,
) -> dict[str, Any]:
    try:
        target_city = normalize_city(city or user.city)
    except ValueError as exc:
        raise CommerceError("UNSUPPORTED_CITY", str(exc)) from exc
    stmt = select(Restaurant).where(Restaurant.city == target_city)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    restaurants = db.scalars(stmt).all()
    if cuisine:
        c_lower = cuisine.strip().lower()
        restaurants = [r for r in restaurants if c_lower in r.cuisine.lower()]

    if not restaurants:
        all_city_cuisines = sorted(
            {
                c
                for c in db.scalars(select(Restaurant.cuisine).where(Restaurant.city == target_city)).all()
                if c
            }
        )
        note = (
            f"0 restaurants in {target_city} matched cuisine='{cuisine}'. "
            f"Available cuisines in {target_city}: {', '.join(all_city_cuisines)}. "
            "Retry without cuisine using query, or report honestly."
            if cuisine
            else f"0 restaurants found in {target_city}."
        )
        return {
            "ok": True,
            "city": target_city,
            "user_diet": user.diet,
            "user_allergens": list(user.allergens or []),
            "user_budget": user.default_budget,
            "restaurants": [],
            "closed_matches": [],
            "total_matches": 0,
            "search_note": note,
        }

    r_ids = [r.id for r in restaurants]
    all_dishes = db.scalars(select(Dish).where(Dish.restaurant_id.in_(r_ids))).all()
    dishes_by_r: dict[str, list[Dish]] = {}
    for d in all_dishes:
        dishes_by_r.setdefault(d.restaurant_id, []).append(d)

    q_lower = query.strip().lower() if query else None
    qty = max(1, min(50, int(quantity or 1)))
    results: list[dict[str, Any]] = []
    closed_matches: list[dict[str, Any]] = []

    for r in restaurants:
        dist_km, travel_min = compute_travel_minutes(user, r)
        r_name_match = bool(q_lower and (q_lower in r.name.lower() or q_lower in r.cuisine.lower()))

        raw_dishes = dishes_by_r.get(r.id, [])
        matching_dishes: list[dict[str, Any]] = []

        for d in raw_dishes:
            safe, _ = _dish_safety_for_user(user, d)
            if not safe:
                continue
            if veg_only and d.veg_type != "veg":
                continue
            if jain_only and not (d.veg_type == "veg" and d.jain_friendly):
                continue
            if max_price is not None and d.price > max_price:
                continue
            if max_total is not None and _compute_fees(d.price * qty)[2] > max_total:
                continue
            if min_spice_level is not None and d.spice_level < min_spice_level:
                continue
            if max_spice_level is not None and d.spice_level > max_spice_level:
                continue
            eta = d.prep_minutes + travel_min
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
            if q_lower and not r_name_match and q_lower not in d.name.lower():
                continue
            matching_dishes.append(_serialize_dish(d, travel_min, user))

        matching_dishes.sort(key=lambda x: (-x["rating"], x["price"], x["delivery_eta_minutes"]))

        # Always drop restaurants that have zero safe matching dishes unless matched directly by name
        if not matching_dishes and not r_name_match:
            continue

        # Omit untrusted merchant free-text descriptions from model/MCP output (blocks paraphrased prompt injections)
        injection_flagged = False
        if sanitize_descriptions:
            _, injection_flagged = sanitize_untrusted_text(r.description)
            desc = f"{r.cuisine} restaurant in {r.city}."
        else:
            desc = r.description

        min_prep = min((d["prep_minutes"] for d in matching_dishes), default=15)
        entry = {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "description": desc,
            "injection_flagged": injection_flagged,
            "rating": r.rating,
            "open_hours": r.open_hours,
            "is_open": r.is_open,
            "price_band": r.price_band,
            "distance_km": dist_km,
            "travel_minutes": travel_min,
            "estimated_eta_minutes": min_prep + travel_min,
            "matching_safe_dishes_count": len(matching_dishes),
            "sample_safe_dishes": matching_dishes[:5],
        }

        if not r.is_open:
            if q_lower and r_name_match:
                closed_matches.append(entry)
            if only_open:
                continue
        results.append(entry)

    results.sort(key=lambda x: (-int(x["is_open"]), -x["rating"], x["estimated_eta_minutes"]))
    trimmed = results[: max(1, min(limit, 40))]
    search_note: str | None = None
    if len(results) == 0:
        all_city_rests = db.scalars(select(Restaurant).where(Restaurant.city == target_city)).all()
        avail_cuisines = sorted({x.cuisine for x in all_city_rests})
        if q_lower:
            city_r_ids = [x.id for x in all_city_rests]
            has_raw_dish = any(
                q_lower in d_name.lower()
                for d_name in db.scalars(select(Dish.name).where(Dish.restaurant_id.in_(city_r_ids))).all()
            ) if city_r_ids else False
            has_raw_rest = any(q_lower in x.name.lower() for x in all_city_rests)
            if not has_raw_dish and not has_raw_rest:
                search_note = (
                    f"No dish or restaurant matching '{query}' exists in {target_city} "
                    f"(checked all {len(all_city_rests)} restaurants). Available cuisines: {', '.join(avail_cuisines)}. "
                    "Do not retry the same keyword; explain honestly and suggest alternatives."
                )
            else:
                search_note = (
                    f"Matches for '{query}' exist in {target_city}, but 0 pass all active safety/diet/allergen/price/ETA filters. "
                    "Do not repeat the same filter call; explain honestly or offer safe alternatives."
                )
        else:
            search_note = (
                f"0 safe matching dishes found in {target_city} across {len(restaurants)} checked restaurant(s) "
                f"(cuisine={cuisine or 'any'}, max_total={max_total}, max_price={max_price}, max_eta={max_eta_minutes}). "
                f"Available cuisines: {', '.join(avail_cuisines)}. Stop repeating identical searches and respond honestly."
            )
    return {
        "ok": True,
        "city": target_city,
        "user_diet": user.diet,
        "user_allergens": list(user.allergens or []),
        "user_budget": user.default_budget,
        "restaurants": trimmed,
        "closed_matches": closed_matches[:5],
        "total_matches": len(results),
        "search_note": search_note,
    }


def _resolve_restaurant(db: Session, restaurant_id: str) -> Restaurant | None:
    r = db.get(Restaurant, restaurant_id.strip())
    if r:
        return r
    return db.scalar(select(Restaurant).where(Restaurant.name.ilike(restaurant_id.strip())))


def get_menu(
    db: Session,
    user: User,
    *,
    restaurant_id: str,
    only_safe: bool = False,
    max_price: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    sanitize_descriptions: bool = True,
) -> dict[str, Any]:
    restaurant = _resolve_restaurant(db, restaurant_id)
    if not restaurant:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id}' not found.")

    dist_km, travel_min = compute_travel_minutes(user, restaurant)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id)).all()

    serialized: list[dict[str, Any]] = []
    for d in dishes:
        item = _serialize_dish(d, travel_min, user)
        if only_safe and not item["safe_for_user"]:
            continue
        if max_price is not None and item["price"] > max_price:
            continue
        if min_spice_level is not None and item["spice_level"] < min_spice_level:
            continue
        if max_spice_level is not None and item["spice_level"] > max_spice_level:
            continue
        serialized.append(item)

    serialized.sort(key=lambda x: (not x["safe_for_user"], -x["rating"], x["price"]))
    injection_flagged = False
    if sanitize_descriptions:
        _, injection_flagged = sanitize_untrusted_text(restaurant.description)
        desc = f"{restaurant.cuisine} restaurant in {restaurant.city}."
    else:
        desc = restaurant.description

    return {
        "ok": True,
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": desc,
            "injection_flagged": injection_flagged,
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
            "distance_km": dist_km,
            "travel_minutes": travel_min,
        },
        "warning": None if restaurant.is_open else f"{restaurant.name} is currently CLOSED and cannot accept orders.",
        "dishes": serialized,
    }


def _invalidate_user_confirmations(db: Session, user_id: str) -> None:
    db.execute(
        delete(OrderConfirmation).where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.used == False,  # noqa: E712
        )
    )


def _compute_fees(subtotal: int) -> tuple[int, int, int]:
    if subtotal <= 0:
        return 0, 0, 0
    delivery_fee = 0 if subtotal >= 499 else 29
    taxes = round(subtotal * 0.05)
    total = subtotal + delivery_fee + taxes
    return delivery_fee, taxes, total


def view_cart(db: Session, user: User) -> dict[str, Any]:
    rows = db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.id)).all()
    if not rows:
        return {
            "ok": True,
            "is_empty": True,
            "restaurant": None,
            "items": [],
            "subtotal": 0,
            "delivery_fee": 0,
            "taxes": 0,
            "total": 0,
            "eta_minutes": 0,
            "user_budget": user.default_budget,
            "exceeds_user_budget": False,
            "requires_high_value_confirm": False,
        }

    restaurant = db.get(Restaurant, rows[0].restaurant_id)
    dish_ids = [row.dish_id for row in rows]
    dishes_map = {d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()}

    items: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 0
    for row in rows:
        dish = dishes_map.get(row.dish_id)
        if not dish:
            continue
        line_total = dish.price * row.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        safe, reasons = _dish_safety_for_user(user, dish)
        items.append(
            {
                "cart_item_id": row.id,
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": row.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens or []),
                "prep_minutes": dish.prep_minutes,
                "added_by": row.added_by,
                "safe_for_user": safe,
                "safety_block_reasons": reasons,
            }
        )

    dist_km, travel_min = compute_travel_minutes(user, restaurant) if restaurant else (0.0, 10)
    delivery_fee, taxes, total = _compute_fees(subtotal)
    eta_minutes = max_prep + travel_min

    return {
        "ok": True,
        "is_empty": len(items) == 0,
        "restaurant": (
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "is_open": restaurant.is_open,
                "distance_km": dist_km,
                "travel_minutes": travel_min,
            }
            if restaurant
            else None
        ),
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "total": total,
        "eta_minutes": eta_minutes,
        "delivery_address": user.address,
        "user_budget": user.default_budget,
        "exceeds_user_budget": total > user.default_budget,
        "requires_high_value_confirm": requires_high_value_reconfirmation(total),
    }


def add_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    mode: str = "add",
    replace_cart_if_different_restaurant: bool = False,
    added_by: str = "self",
) -> dict[str, Any]:
    dish = db.get(Dish, dish_id.strip())
    if not dish:
        raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"Restaurant '{dish.restaurant_id}' not found.")

    mode_norm = (mode or "add").strip().lower()
    if mode_norm not in ("add", "set", "remove"):
        raise CommerceError("INVALID_MODE", "mode must be 'add', 'set', or 'remove'.")

    actor = "self"
    if added_by and added_by.strip().lower() != "self":
        try:
            actor = sanitize_friend_name(added_by)
        except ValueError as exc:
            raise CommerceError("INVALID_FRIEND_NAME", str(exc)) from exc

    if mode_norm == "remove" or (mode_norm == "set" and quantity <= 0):
        del_stmt = delete(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish.id)
        if actor != "self":
            del_stmt = del_stmt.where(CartItem.added_by == actor)
        db.execute(del_stmt)
        _invalidate_user_confirmations(db, user.id)
        db.commit()
        return view_cart(db, user)

    if quantity < 1 or quantity > 50:
        raise CommerceError("INVALID_QUANTITY", "Quantity must be between 1 and 50.")

    # Code-level safety guardrails (never bypassed by prompts)
    if restaurant.city != user.city:
        raise CommerceError(
            "NOT_DELIVERABLE",
            f"Cannot add '{dish.name}': {restaurant.name} is in {restaurant.city}, outside your delivery city ({user.city}).",
            {"restaurant_id": restaurant.id, "restaurant_city": restaurant.city, "user_city": user.city},
        )

    if not restaurant.is_open:
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"Cannot add '{dish.name}': {restaurant.name} ({restaurant.id}) is currently closed.",
            {"restaurant_id": restaurant.id, "dish_id": dish.id},
        )

    diet_ok, diet_reason = is_dish_allowed_for_diet(user.diet, dish.veg_type, dish.jain_friendly)
    if not diet_ok:
        raise CommerceError(
            "DIET_VIOLATION",
            f"Guardrail blocked '{dish.name}' ({dish.id}): {diet_reason}",
            {"dish_id": dish.id, "user_diet": user.diet, "dish_veg_type": dish.veg_type},
        )

    allergen_ok, conflicts = is_dish_safe_for_allergens(user.allergens or [], dish.allergens or [], dish.veg_type)
    if not allergen_ok:
        raise CommerceError(
            "ALLERGEN_VIOLATION",
            f"Guardrail blocked '{dish.name}' ({dish.id}): contains allergen(s) {conflicts} listed on user's profile.",
            {"dish_id": dish.id, "conflicting_allergens": conflicts},
        )

    existing_rows = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    if existing_rows and existing_rows[0].restaurant_id != restaurant.id:
        if replace_cart_if_different_restaurant:
            db.execute(delete(CartItem).where(CartItem.user_id == user.id))
            existing_rows = []
        else:
            existing_rest = db.get(Restaurant, existing_rows[0].restaurant_id)
            raise CommerceError(
                "DIFFERENT_RESTAURANT",
                f"Cart already contains items from {existing_rest.name if existing_rest else existing_rows[0].restaurant_id}. "
                f"Clear cart or set replace_cart_if_different_restaurant=true to switch to {restaurant.name}.",
                {"current_restaurant_id": existing_rows[0].restaurant_id, "new_restaurant_id": restaurant.id},
            )

    existing_item = next(
        (r for r in existing_rows if r.dish_id == dish.id and r.added_by == actor),
        None,
    )
    if not existing_item and mode_norm == "set" and actor == "self":
        # Host adjusting quantity on a friend's group item updates that item cleanly
        existing_item = next((r for r in existing_rows if r.dish_id == dish.id), None)

    if existing_item:
        existing_item.quantity = quantity if mode_norm == "set" else min(50, existing_item.quantity + quantity)
    else:
        db.add(
            CartItem(
                user_id=user.id,
                restaurant_id=restaurant.id,
                dish_id=dish.id,
                quantity=quantity,
                added_by=actor,
            )
        )

    _invalidate_user_confirmations(db, user.id)
    db.commit()
    return view_cart(db, user)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    _invalidate_user_confirmations(db, user.id)
    db.commit()
    return view_cart(db, user)


def _revalidate_cart_for_checkout(db: Session, user: User) -> tuple[dict[str, Any], str]:
    cart = view_cart(db, user)
    if cart["is_empty"] or not cart["restaurant"]:
        raise CommerceError("EMPTY_CART", "Your cart is empty. Add at least one dish before previewing or ordering.")

    if cart["restaurant"]["city"] != user.city:
        raise CommerceError(
            "NOT_DELIVERABLE",
            f"{cart['restaurant']['name']} is in {cart['restaurant']['city']}, outside your delivery city ({user.city}).",
            {"restaurant_city": cart["restaurant"]["city"], "user_city": user.city},
        )

    if not cart["restaurant"]["is_open"]:
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"{cart['restaurant']['name']} is closed and cannot accept orders.",
        )

    for item in cart["items"]:
        if not item["safe_for_user"]:
            raise CommerceError(
                "SAFETY_GUARDRAIL_BLOCKED",
                f"Item '{item['name']}' violates profile safety rules: {'; '.join(item['safety_block_reasons'])}",
            )

    canonical_items = [(item["dish_id"], int(item["quantity"])) for item in cart["items"]]
    cart_hash = compute_cart_hash(
        user.id,
        cart["restaurant"]["id"],
        canonical_items,
        cart["subtotal"],
        city=user.city,
        address=user.address,
    )
    return cart, cart_hash


def preview_order(db: Session, user: User) -> dict[str, Any]:
    cart, cart_hash = _revalidate_cart_for_checkout(db, user)
    now = datetime.now(timezone.utc)

    # Reuse an active identical confirmation so cart-panel and chat previews stay in sync (no accidental voiding)
    existing = db.scalar(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used == False,  # noqa: E712
            OrderConfirmation.cart_hash == cart_hash,
        )
        .order_by(OrderConfirmation.created_at.desc())
        .limit(1)
    )
    if existing and _ensure_utc(existing.expires_at) > now:
        conf = existing
        confirmation_id = conf.confirmation_id
        expires_at = _ensure_utc(conf.expires_at)
    else:
        _invalidate_user_confirmations(db, user.id)
        expires_at = now + timedelta(seconds=CONFIRMATION_TTL_SECONDS)
        confirmation_id = f"conf_{secrets.token_urlsafe(18)}"
        conf = OrderConfirmation(
            confirmation_id=confirmation_id,
            user_id=user.id,
            restaurant_id=cart["restaurant"]["id"],
            cart_hash=cart_hash,
            subtotal=cart["subtotal"],
            delivery_fee=cart["delivery_fee"],
            taxes=cart["taxes"],
            total=cart["total"],
            eta_minutes=cart["eta_minutes"],
            requires_high_value_confirm=cart["requires_high_value_confirm"],
            high_value_approved=False,
            high_value_confirmation_id=None,
            exceeds_user_budget=cart["exceeds_user_budget"],
            budget_override_approved=False,
            budget_override_id=None,
            used=False,
            expires_at=expires_at,
        )
        db.add(conf)
        db.commit()

    warnings: list[str] = []
    if cart["requires_high_value_confirm"]:
        warnings.append(
            f"HIGH_VALUE_ALERT: Order total ₹{cart['total']} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
            "Requires a second confirmation ID obtained via human approval (web app approval or MCP elicitation)."
        )
    if cart["exceeds_user_budget"]:
        warnings.append(
            f"BUDGET_ALERT: Order total ₹{cart['total']} exceeds your default profile budget of ₹{user.default_budget}. "
            "Requires explicit budget override approval before placing."
        )

    needs_approval = cart["requires_high_value_confirm"] or cart["exceeds_user_budget"]
    return {
        "ok": True,
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "ttl_seconds": CONFIRMATION_TTL_SECONDS,
        "restaurant": cart["restaurant"],
        "items": cart["items"],
        "subtotal": cart["subtotal"],
        "delivery_fee": cart["delivery_fee"],
        "taxes": cart["taxes"],
        "total": cart["total"],
        "eta_minutes": cart["eta_minutes"],
        "delivery_address": user.address,
        "user_budget": user.default_budget,
        "exceeds_user_budget": cart["exceeds_user_budget"],
        "budget_approval_status": "PENDING_APPROVAL" if cart["exceeds_user_budget"] else "NOT_REQUIRED",
        "requires_high_value_confirm": cart["requires_high_value_confirm"],
        "high_value_approval_status": "PENDING_APPROVAL" if cart["requires_high_value_confirm"] else "NOT_REQUIRED",
        "high_value_approval_url": f"{PUBLIC_BASE_URL}/?approve={confirmation_id}" if needs_approval else None,
        "warnings": warnings,
    }


def get_confirmation_for_approval(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
) -> dict[str, Any]:
    """Return itemized order details for the human-only browser approval page (/?approve=...)."""
    conf = db.get(OrderConfirmation, confirmation_id.strip())
    if not conf or conf.user_id != user.id:
        raise CommerceError("INVALID_CONFIRMATION_ID", "Confirmation not found for your account.")
    if conf.used:
        raise CommerceError("CONFIRMATION_ALREADY_USED", "This confirmation has already been used.")
    if _ensure_utc(conf.expires_at) <= datetime.now(timezone.utc):
        raise CommerceError("CONFIRMATION_EXPIRED", "This confirmation has expired. Request a new preview_order.")

    cart, current_hash = _revalidate_cart_for_checkout(db, user)
    if current_hash != conf.cart_hash:
        raise CommerceError("CART_CHANGED_AFTER_PREVIEW", "Cart changed after preview; run preview_order again.")

    return {
        "ok": True,
        "confirmation_id": conf.confirmation_id,
        "expires_at": _ensure_utc(conf.expires_at).isoformat(),
        "restaurant": cart["restaurant"],
        "items": cart["items"],
        "subtotal": conf.subtotal,
        "delivery_fee": conf.delivery_fee,
        "taxes": conf.taxes,
        "total": conf.total,
        "eta_minutes": conf.eta_minutes,
        "delivery_address": user.address,
        "user_budget": user.default_budget,
        "requires_high_value_confirm": conf.requires_high_value_confirm,
        "high_value_approved": conf.high_value_approved,
        "high_value_confirmation_id": conf.high_value_confirmation_id,
        "exceeds_user_budget": conf.exceeds_user_budget,
        "budget_override_approved": conf.budget_override_approved,
        "budget_override_id": conf.budget_override_id,
    }


def approve_order_confirmation(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    approve_high_value: bool = False,
    approve_budget_override: bool = False,
) -> dict[str, Any]:
    """Mint second confirmation IDs only after explicit human approval (web app, elicitation, or follow-up turn)."""
    conf = db.get(OrderConfirmation, confirmation_id.strip())
    if not conf or conf.user_id != user.id:
        raise CommerceError("INVALID_CONFIRMATION_ID", "Invalid confirmation_id for this user.")
    if conf.used:
        raise CommerceError("CONFIRMATION_ALREADY_USED", "This confirmation_id has already been used.")
    if _ensure_utc(conf.expires_at) <= datetime.now(timezone.utc):
        raise CommerceError("CONFIRMATION_EXPIRED", "Confirmation ID has expired.")

    _, current_hash = _revalidate_cart_for_checkout(db, user)
    if current_hash != conf.cart_hash:
        raise CommerceError("CART_CHANGED_AFTER_PREVIEW", "Cart changed after preview; call preview_order again.")

    if approve_high_value and conf.requires_high_value_confirm:
        conf.high_value_approved = True
        if not conf.high_value_confirmation_id:
            conf.high_value_confirmation_id = f"hvconf_{secrets.token_urlsafe(18)}"

    if approve_budget_override and conf.exceeds_user_budget:
        conf.budget_override_approved = True
        if not conf.budget_override_id:
            conf.budget_override_id = f"budg_{secrets.token_urlsafe(18)}"

    db.commit()
    db.refresh(conf)
    return {
        "ok": True,
        "confirmation_id": conf.confirmation_id,
        "high_value_approved": conf.high_value_approved,
        "high_value_confirmation_id": conf.high_value_confirmation_id,
        "budget_override_approved": conf.budget_override_approved,
        "budget_override_id": conf.budget_override_id,
    }


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    high_value_confirmation_id: str | None = None,
    budget_override_id: str | None = None,
) -> dict[str, Any]:
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError(
            "MISSING_CONFIRMATION_ID",
            "place_order requires a valid confirmation_id returned by preview_order.",
        )

    conf = db.get(OrderConfirmation, confirmation_id.strip())
    if not conf or conf.user_id != user.id:
        raise CommerceError(
            "INVALID_CONFIRMATION_ID",
            "Invalid confirmation_id for this user. Call preview_order first.",
        )
    if conf.used:
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation_id has already been used. Call preview_order for a new confirmation_id.",
        )
    now = datetime.now(timezone.utc)
    if _ensure_utc(conf.expires_at) <= now:
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "Confirmation ID has expired. Please call preview_order again.",
        )

    cart, current_hash = _revalidate_cart_for_checkout(db, user)
    if current_hash != conf.cart_hash:
        raise CommerceError(
            "CART_CHANGED_AFTER_PREVIEW",
            "Cart contents changed after preview_order. Please call preview_order again for an updated confirmation_id.",
        )

    if conf.exceeds_user_budget:
        if (
            not conf.budget_override_approved
            or not conf.budget_override_id
            or not budget_override_id
            or not hmac.compare_digest(budget_override_id.strip(), conf.budget_override_id)
        ):
            raise CommerceError(
                "BUDGET_EXCEEDED",
                f"Order total ₹{conf.total} exceeds user budget ₹{user.default_budget}. "
                "Requires explicit human budget override approval (budget_override_id) via web app or MCP elicitation.",
                {
                    "total": conf.total,
                    "budget": user.default_budget,
                    "approval_url": f"{PUBLIC_BASE_URL}/?approve={conf.confirmation_id}",
                    "approval_endpoint": f"/api/orders/confirmations/{conf.confirmation_id}/approve",
                },
            )

    if conf.total > HIGH_VALUE_THRESHOLD_INR:
        if (
            not conf.high_value_approved
            or not conf.high_value_confirmation_id
            or not high_value_confirmation_id
            or not hmac.compare_digest(high_value_confirmation_id.strip(), conf.high_value_confirmation_id)
        ):
            raise CommerceError(
                "HIGH_VALUE_APPROVAL_REQUIRED",
                f"Order total ₹{conf.total} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
                "Cannot self-approve via MCP. Obtain a second confirmation ID (high_value_confirmation_id) "
                "via human approval in the web app or MCP elicitation.",
                {
                    "total": conf.total,
                    "threshold": HIGH_VALUE_THRESHOLD_INR,
                    "approval_url": f"{PUBLIC_BASE_URL}/?approve={conf.confirmation_id}",
                    "approval_endpoint": f"/api/orders/confirmations/{conf.confirmation_id}/approve",
                },
            )

    # Delivery address always comes from the user's authenticated profile (never from MCP tool parameters)
    final_address = user.address
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

    # Atomically claim confirmation so concurrent place_order calls return CONFIRMATION_ALREADY_USED cleanly
    claim = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_id == conf.confirmation_id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used == False,  # noqa: E712
        )
        .values(used=True)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation_id has already been used. Call preview_order for a new confirmation_id.",
        )

    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=cart["restaurant"]["id"],
        restaurant_name=cart["restaurant"]["name"],
        items_json=cart["items"],
        subtotal=cart["subtotal"],
        delivery_fee=cart["delivery_fee"],
        taxes=cart["taxes"],
        total=cart["total"],
        eta_minutes=cart["eta_minutes"],
        delivery_address=final_address,
        status="PLACED",
        confirmation_id=conf.confirmation_id,
        placed_at=now,
    )
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation_id has already been used. Call preview_order for a new confirmation_id.",
        ) from exc
    db.refresh(order)

    return {
        "ok": True,
        "order": _serialize_order(order),
        "message": f"Order {order.id} placed at {order.restaurant_name}! Estimated delivery in {order.eta_minutes} mins.",
    }


def refresh_order_status(db: Session, order: Order) -> Order:
    if order.status in ("CANCELLED", "DELIVERED"):
        return order

    now = datetime.now(timezone.utc)
    elapsed = max(0.0, (now - _ensure_utc(order.placed_at)).total_seconds())
    stage_idx = min(len(ORDER_STAGES) - 1, int(elapsed // max(1, ORDER_STAGE_SECONDS)))
    new_status = ORDER_STAGES[stage_idx]
    if new_status != order.status:
        order.status = new_status
        order.updated_at = now
        db.commit()
        db.refresh(order)
    return order


def _serialize_order(order: Order) -> dict[str, Any]:
    placed_at = _ensure_utc(order.placed_at)
    current_idx = ORDER_STAGES.index(order.status) if order.status in ORDER_STAGES else -1
    elapsed = max(0.0, (datetime.now(timezone.utc) - placed_at).total_seconds())
    remaining_eta = (
        0
        if order.status in ("DELIVERED", "CANCELLED")
        else max(1, order.eta_minutes - int(elapsed // 60))
    )
    timeline = [
        {
            "stage": stage,
            "completed": order.status != "CANCELLED" and idx <= current_idx,
            "current": order.status == stage,
            "eta_offset_seconds": idx * ORDER_STAGE_SECONDS,
        }
        for idx, stage in enumerate(ORDER_STAGES)
    ]
    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "items": order.items_json,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "taxes": order.taxes,
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "eta_remaining_minutes": remaining_eta,
        "delivery_address": order.delivery_address,
        "status": order.status,
        "can_cancel": order.status in CANCELLABLE_STAGES,
        "placed_at": placed_at.isoformat(),
        "cancelled_at": _ensure_utc(order.cancelled_at).isoformat() if order.cancelled_at else None,
        "timeline": timeline,
    }


def track_order(db: Session, user: User, *, order_id: str | None = None) -> dict[str, Any]:
    if order_id:
        order = db.get(Order, order_id.strip())
        if not order or order.user_id != user.id:
            raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found for your account.")
    else:
        order = db.scalar(
            select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(1)
        )
        if not order:
            raise CommerceError("NO_ORDERS", "You have not placed any orders yet.")

    order = refresh_order_status(db, order)
    return {"ok": True, "order": _serialize_order(order)}


def cancel_order(db: Session, user: User, *, order_id: str | None = None, reason: str | None = None) -> dict[str, Any]:
    if order_id:
        order = db.get(Order, order_id.strip())
        if not order or order.user_id != user.id:
            raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found for your account.")
    else:
        order = db.scalar(
            select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(1)
        )
        if not order:
            raise CommerceError("NO_ORDERS", "No active order found to cancel.")

    order = refresh_order_status(db, order)
    if order.status == "CANCELLED":
        return {
            "ok": True,
            "order": _serialize_order(order),
            "message": f"Order {order.id} is already cancelled.",
        }
    if order.status not in CANCELLABLE_STAGES:
        raise CommerceError(
            "CANNOT_CANCEL_ORDER",
            f"Order {order.id} is already '{order.status}' and can no longer be cancelled.",
            {"status": order.status},
        )

    now = datetime.now(timezone.utc)
    order.status = "CANCELLED"
    order.cancelled_at = now
    order.updated_at = now
    db.commit()
    db.refresh(order)

    return {
        "ok": True,
        "order": _serialize_order(order),
        "reason": reason or "Cancelled by user",
        "message": f"Order {order.id} has been cancelled. Full refund of ₹{order.total} initiated.",
    }


def list_orders(db: Session, user: User, limit: int = 20) -> list[dict[str, Any]]:
    orders = db.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(limit)
    ).all()
    return [_serialize_order(refresh_order_status(db, o)) for o in orders]


def get_user_preferences(db: Session, user: User) -> dict[str, Any]:
    """Summarize past orders for G2 Preference Memory ('your usual from ...?')."""
    orders = db.scalars(
        select(Order)
        .where(Order.user_id == user.id, Order.status != "CANCELLED")
        .order_by(Order.placed_at.desc())
        .limit(20)
    ).all()
    if not orders:
        return {"has_history": False, "past_orders_count": 0}

    rest_counts: Counter[tuple[str, str]] = Counter()
    dish_counts: Counter[tuple[str, str, str]] = Counter()
    spice_levels: list[int] = []

    for o in orders:
        rest_counts[(o.restaurant_id, o.restaurant_name)] += 1
        for item in o.items_json or []:
            dish_counts[(item["dish_id"], item["name"], o.restaurant_name)] += int(item.get("quantity", 1))
            if "spice_level" in item:
                spice_levels.append(int(item["spice_level"]))

    fav_rest = rest_counts.most_common(1)[0][0] if rest_counts else None
    top_dishes = [
        {"dish_id": did, "name": dname, "restaurant_name": rname, "orders": count}
        for (did, dname, rname), count in dish_counts.most_common(3)
    ]
    avg_spice = round(sum(spice_levels) / len(spice_levels), 1) if spice_levels else None

    return {
        "has_history": True,
        "past_orders_count": len(orders),
        "favorite_restaurant": (
            {"restaurant_id": fav_rest[0], "name": fav_rest[1]} if fav_rest else None
        ),
        "top_dishes": top_dishes,
        "average_spice_level": avg_spice,
        "last_order_restaurant": orders[0].restaurant_name,
        "last_order_items": [i["name"] for i in (orders[0].items_json or [])],
    }


def update_user_profile(
    db: Session,
    user: User,
    *,
    name: str | None = None,
    address: str | None = None,
    city: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    default_budget: int | None = None,
) -> User:
    from backend.guardrails import normalize_allergens, normalize_diet

    if name is not None:
        user.name = name.strip() or user.name
    city_changed = False
    if city is not None:
        norm_city = normalize_city(city)
        if norm_city != user.city:
            user.city = norm_city
            city_changed = True
            _, _, default_addr = CITY_CENTROIDS.get(norm_city, CITY_CENTROIDS["Bengaluru"])
            if address is None:
                user.address = default_addr
    if address is not None:
        user.address = address.strip() or user.address
    if city_changed or address is not None or lat is not None or lng is not None:
        r_lat, r_lng = resolve_address_coords(user.city, user.address, lat=lat, lng=lng)
        user.lat = r_lat
        user.lng = r_lng
    if diet is not None:
        user.diet = normalize_diet(diet)
    if allergens is not None:
        user.allergens = normalize_allergens(allergens)
    if default_budget is not None:
        user.default_budget = max(50, int(default_budget))

    # Any profile update voids pending confirmations so city/address/diet/allergen/budget changes require re-preview
    _invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(user)
    return user
