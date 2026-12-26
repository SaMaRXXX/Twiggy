"""FastAPI application + Streamable HTTP MCP endpoint (/mcp) + React SPA server."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import commerce
from backend.agent import run_agent_stream
from backend.auth import (
    create_access_token,
    create_demo_web_user,
    create_eval_user,
    create_mcp_token,
    create_user_record,
    decode_token_payload,
    decode_user_id_from_token,
    extract_bearer_token,
    get_current_user,
    get_human_web_user,
    is_human_web_token_payload,
    verify_password,
)
from backend.commerce import CommerceError
from backend.config import (
    DEFAULT_JWT_SECRET,
    GLOBAL_DAILY_CHAT_CAP,
    GROUP_LINK_TTL_HOURS,
    GROUP_MAX_TOTAL_ITEMS,
    IS_PRODUCTION,
    JWT_SECRET,
)
from backend.db import get_db, session_scope
from backend.mcp_server import create_mcp_http_app, mcp_server
from backend.models import ChatSession, GroupCartSession, User
from backend.schemas import (
    EvalTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
)
from backend.seed import init_db_and_seed

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

# Build the MCP Streamable HTTP Starlette app first so mcp_server.session_manager is initialized
mcp_subapp = create_mcp_http_app()


class _SlidingWindowRateLimiter:
    """Lightweight in-memory per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


_rate_limiter = _SlidingWindowRateLimiter()


def _parse_valid_ip(raw: str | None) -> str | None:
    if not raw:
        return None
    candidate = raw.strip()
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _client_ip(request: Request) -> str:
    """Resolve client IP without trusting caller-spoofed leftmost X-Forwarded-For values.

    Render terminates traffic through Cloudflare:
    - In production (RENDER=true / ENV=production), CF-Connecting-IP and True-Client-IP are
      overwritten by Cloudflare's edge with the origin client IP.
    - If neither header is present, walk X-Forwarded-For from RIGHT to LEFT to skip
      untrusted leftmost entries injected by the caller, picking the rightmost public IP.
    - Locally (not behind a trusted proxy), ignore forwarding headers and use request.client.host.
    """
    if IS_PRODUCTION:
        for hdr in ("CF-Connecting-IP", "True-Client-IP"):
            parsed = _parse_valid_ip(request.headers.get(hdr))
            if parsed:
                return parsed
        xff = request.headers.get("X-Forwarded-For", "")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            for entry in reversed(parts):
                parsed = _parse_valid_ip(entry)
                if parsed and ipaddress.ip_address(parsed).is_global:
                    return parsed
            for entry in reversed(parts):
                parsed = _parse_valid_ip(entry)
                if parsed:
                    return parsed
    return request.client.host if request.client else "unknown"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if IS_PRODUCTION and JWT_SECRET == DEFAULT_JWT_SECRET:
        raise RuntimeError(
            "FATAL: JWT_SECRET is set to the public default value in production. "
            "Set a strong random JWT_SECRET environment variable before starting the server."
        )
    init_db_and_seed()
    async with mcp_server.session_manager.run():
        yield


api_app = FastAPI(
    title="Twiggy Genie API",
    version="1.0.0",
    description="Twiggy Commerce API, Remote MCP Server (/mcp), and Genie AI Web Agent",
    lifespan=lifespan,
)

api_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _handle_commerce_error(exc: CommerceError) -> HTTPException:
    status_code = status.HTTP_400_BAD_REQUEST
    if exc.code in ("RESTAURANT_NOT_FOUND", "DISH_NOT_FOUND", "ORDER_NOT_FOUND", "NO_ORDERS"):
        status_code = status.HTTP_404_NOT_FOUND
    elif exc.code in ("INVALID_CONFIRMATION_ID", "MISSING_CONFIRMATION_ID"):
        status_code = status.HTTP_403_FORBIDDEN
    return HTTPException(status_code=status_code, detail=exc.to_dict())


# ---------------------------------------------------------------------------
# Health & Auth / Eval Contract
# ---------------------------------------------------------------------------


@api_app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    from sqlalchemy import func
    from backend.models import Dish, Restaurant

    r_count = db.scalar(select(func.count()).select_from(Restaurant)) or 0
    d_count = db.scalar(select(func.count()).select_from(Dish)) or 0
    return {"ok": True, "restaurants": r_count, "dishes": d_count, "mcp_endpoint": "/mcp"}


@api_app.post("/api/auth/signup")
def signup(payload: SignupRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    from backend.auth import serialize_user_profile

    _rate_limiter.check(f"auth:{_client_ip(request)}", limit=60)
    try:
        user, token = create_user_record(
            db,
            email=payload.email,
            password=payload.password,
            name=payload.name,
            city=payload.city,
            address=payload.address,
            lat=payload.lat,
            lng=payload.lng,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.default_budget,
            is_eval=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"ok": True, "token": token, "profile": serialize_user_profile(user)}


@api_app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    from backend.auth import serialize_user_profile

    _rate_limiter.check(f"auth:{_client_ip(request)}", limit=60)
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    token = create_access_token(user, token_use="web")
    return {"ok": True, "token": token, "profile": serialize_user_profile(user)}


@api_app.post("/api/auth/demo")
def create_demo_account(payload: EvalTokenRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Create a throwaway browser web session for the Instant Demo button (isolated from MCP /api/eval/token)."""
    from backend.auth import serialize_user_profile

    _rate_limiter.check(f"auth:{_client_ip(request)}", limit=60)
    try:
        user, token = create_demo_web_user(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"ok": True, "token": token, "profile": serialize_user_profile(user)}


@api_app.post("/api/auth/mcp-token")
def issue_mcp_token(user: User = Depends(get_human_web_user)) -> dict[str, Any]:
    """Mint a scoped MCP bearer token for external MCP clients (cannot self-approve via REST /approve or chat)."""
    return {"ok": True, "mcp_token": create_mcp_token(user), "token_use": "mcp"}


@api_app.post("/api/eval/token")
def issue_eval_token(payload: EvalTokenRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Required automated-testing contract: creates a fresh isolated user and returns an MCP bearer token."""
    from backend.auth import serialize_user_profile

    _rate_limiter.check(f"eval:{_client_ip(request)}", limit=120)
    try:
        user, token = create_eval_user(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"token": token, "user_id": user.id, "profile": serialize_user_profile(user)}


@api_app.get("/api/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    from backend.auth import serialize_user_profile

    return {
        "ok": True,
        "profile": serialize_user_profile(user),
        "preferences": commerce.get_user_preferences(db, user),
    }


@api_app.put("/api/profile")
def put_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_human_web_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from backend.auth import serialize_user_profile

    try:
        updated = commerce.update_user_profile(
            db,
            user,
            name=payload.name,
            address=payload.address,
            city=payload.city,
            lat=payload.lat,
            lng=payload.lng,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.default_budget,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"ok": True, "profile": serialize_user_profile(updated)}


# ---------------------------------------------------------------------------
# Commerce Endpoints
# ---------------------------------------------------------------------------


@api_app.get("/api/restaurants")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    q: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice_level: int | None = None,
    only_open: bool = False,
    limit: int = 30,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.search_restaurants(
            db,
            user,
            city=city,
            cuisine=cuisine,
            query=q,
            veg_only=veg_only,
            jain_only=jain_only,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            min_spice_level=min_spice_level,
            only_open=only_open,
            limit=limit,
        )
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.get("/api/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    only_safe: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.get_menu(db, user, restaurant_id=restaurant_id, only_safe=only_safe)
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


class CartItemBody(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    mode: Literal["add", "set", "remove"] = "add"
    replace_cart_if_different_restaurant: bool = False


@api_app.get("/api/cart")
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return commerce.view_cart(db, user)


@api_app.post("/api/cart/items")
def post_cart_item(
    body: CartItemBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.add_to_cart(
            db,
            user,
            dish_id=body.dish_id,
            quantity=body.quantity,
            mode=body.mode,
            replace_cart_if_different_restaurant=body.replace_cart_if_different_restaurant,
        )
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.delete("/api/cart")
def delete_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return commerce.clear_cart(db, user)


class ApproveConfirmationBody(BaseModel):
    approve_high_value: bool = True
    approve_budget_override: bool = True


class PlaceOrderBody(BaseModel):
    confirmation_id: str
    high_value_confirmation_id: str | None = None
    budget_override_id: str | None = None


@api_app.post("/api/orders/preview")
def post_preview_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return commerce.preview_order(db, user)
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.get("/api/orders/confirmations/{confirmation_id}")
def get_confirmation_details(
    confirmation_id: str,
    user: User = Depends(get_human_web_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.get_confirmation_for_approval(db, user, confirmation_id=confirmation_id)
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.post("/api/orders/confirmations/{confirmation_id}/approve")
def post_approve_confirmation(
    confirmation_id: str,
    body: ApproveConfirmationBody,
    user: User = Depends(get_human_web_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.approve_order_confirmation(
            db,
            user,
            confirmation_id=confirmation_id,
            approve_high_value=body.approve_high_value,
            approve_budget_override=body.approve_budget_override,
        )
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.post("/api/orders")
def post_place_order(
    body: PlaceOrderBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.place_order(
            db,
            user,
            confirmation_id=body.confirmation_id,
            high_value_confirmation_id=body.high_value_confirmation_id,
            budget_override_id=body.budget_override_id,
        )
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.get("/api/orders")
def get_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"ok": True, "orders": commerce.list_orders(db, user)}


@api_app.get("/api/orders/{order_id}")
def get_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return commerce.track_order(db, user, order_id=order_id)
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.post("/api/orders/{order_id}/cancel")
def post_cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.cancel_order(db, user, order_id=order_id)
    except CommerceError as exc:
        raise _handle_commerce_error(exc) from exc


@api_app.get("/api/orders/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    token: str | None = Query(default=None),
):
    """G3 Live Order Tracking pushed over Server-Sent Events."""
    auth_header = request.headers.get("Authorization", "")
    raw_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else (token or "")
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
    user_id = decode_user_id_from_token(raw_token)

    async def event_generator():
        last_status = None
        for _ in range(600):
            if await request.is_disconnected():
                break
            with session_scope() as db:
                user = db.get(User, user_id)
                if not user:
                    break
                try:
                    data = commerce.track_order(db, user, order_id=order_id)
                except CommerceError as exc:
                    yield f"event: error\ndata: {json.dumps(exc.to_dict())}\n\n"
                    break

                order_obj = data["order"]
                cur_status = order_obj["status"]
                if cur_status != last_status:
                    last_status = cur_status
                    yield f"event: status\ndata: {json.dumps(order_obj)}\n\n"
                if cur_status in ("DELIVERED", "CANCELLED"):
                    break
            await asyncio.sleep(2.0)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Genie Streaming Chat API
# ---------------------------------------------------------------------------


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None


@api_app.post("/api/chat")
async def chat_stream(body: ChatBody, request: Request, user: User = Depends(get_current_user)):
    _rate_limiter.check("chat:global_daily", limit=GLOBAL_DAILY_CHAT_CAP, window_seconds=86400)
    _rate_limiter.check(f"chat:{user.id}", limit=60)
    raw_token = extract_bearer_token(request)
    payload = decode_token_payload(raw_token)
    allow_human_approval = is_human_web_token_payload(payload, user)
    user_id = user.id

    async def sse_gen():
        with session_scope() as db:
            db_user = db.get(User, user_id)
            if not db_user:
                yield f"event: error\ndata: {json.dumps({'error': 'User not found'})}\n\n"
                return
            async for ev in run_agent_stream(
                db,
                db_user,
                body.message,
                body.session_id,
                allow_human_approval=allow_human_approval,
            ):
                yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'])}\n\n"

    return StreamingResponse(sse_gen(), media_type="text/event-stream")


@api_app.get("/api/chat/sessions/latest")
def get_latest_chat(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    sess = db.scalar(
        select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.updated_at.desc()).limit(1)
    )
    if not sess:
        return {"ok": True, "session_id": None, "messages": []}
    return {"ok": True, "session_id": sess.id, "messages": sess.messages_json or []}


# ---------------------------------------------------------------------------
# Bonus Feature: Group Order Shareable Friend Link
# ---------------------------------------------------------------------------


class CreateGroupCartBody(BaseModel):
    title: str = "Friends Food Order"


class GroupCartItemBody(BaseModel):
    dish_id: str
    friend_name: str = Field(min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=5)


def _strip_group_cart_private_fields(cart: dict[str, Any]) -> dict[str, Any]:
    for key in ("delivery_address", "user_budget", "exceeds_user_budget", "requires_high_value_confirm"):
        cart.pop(key, None)
    return cart


def _is_group_cart_valid(gc: GroupCartSession | None) -> bool:
    if not gc or not gc.is_active:
        return False
    if gc.expires_at is None:
        return True
    exp = gc.expires_at if gc.expires_at.tzinfo else gc.expires_at.replace(tzinfo=timezone.utc)
    return exp > datetime.now(timezone.utc)


@api_app.post("/api/group-cart")
def create_group_cart(
    body: CreateGroupCartBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    code = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:10]
    expires_at = datetime.now(timezone.utc) + timedelta(hours=GROUP_LINK_TTL_HOURS)
    gc = GroupCartSession(
        share_code=code,
        host_user_id=user.id,
        title=body.title.strip() or "Group Order",
        expires_at=expires_at,
    )
    db.add(gc)
    db.commit()
    return {
        "ok": True,
        "share_code": code,
        "share_path": f"/?group={code}",
        "title": gc.title,
        "expires_at": expires_at.isoformat(),
    }


@api_app.post("/api/group-cart/{share_code}/close")
@api_app.delete("/api/group-cart/{share_code}")
def close_group_cart(
    share_code: str,
    user: User = Depends(get_human_web_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    gc = db.get(GroupCartSession, share_code)
    if not gc or gc.host_user_id != user.id:
        raise HTTPException(status_code=404, detail="Group order link not found for your account")
    gc.is_active = False
    db.commit()
    return {"ok": True, "share_code": share_code, "is_active": False}


@api_app.get("/api/group-cart/{share_code}")
def get_group_cart(share_code: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    gc = db.get(GroupCartSession, share_code)
    if not _is_group_cart_valid(gc):
        raise HTTPException(status_code=404, detail="Group order link not found or expired")
    assert gc is not None
    host = db.get(User, gc.host_user_id)
    if not host:
        raise HTTPException(status_code=404, detail="Group host not found")
    cart = _strip_group_cart_private_fields(commerce.view_cart(db, host))
    restaurants = commerce.search_restaurants(db, host, only_open=True, limit=15)["restaurants"]
    exp_iso = (
        (gc.expires_at if gc.expires_at.tzinfo else gc.expires_at.replace(tzinfo=timezone.utc)).isoformat()
        if gc.expires_at
        else None
    )
    # Privacy: never expose host name, street address, budget, diet, or allergen/health data publicly
    return {
        "ok": True,
        "share_code": gc.share_code,
        "title": gc.title,
        "city": host.city,
        "expires_at": exp_iso,
        "cart": cart,
        "restaurants": restaurants,
    }


@api_app.post("/api/group-cart/{share_code}/items")
def add_group_cart_item(
    share_code: str,
    body: GroupCartItemBody,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _rate_limiter.check(f"group:{_client_ip(request)}", limit=60)
    gc = db.get(GroupCartSession, share_code)
    if not _is_group_cart_valid(gc):
        raise HTTPException(status_code=404, detail="Group order link not found or expired")
    assert gc is not None
    host = db.get(User, gc.host_user_id)
    if not host:
        raise HTTPException(status_code=404, detail="Group host not found")
    cur_cart = commerce.view_cart(db, host)
    cur_qty = sum(int(i["quantity"]) for i in cur_cart.get("items", []))
    if cur_qty + body.quantity > GROUP_MAX_TOTAL_ITEMS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Group cart limit reached (maximum {GROUP_MAX_TOTAL_ITEMS} total items).",
        )
    try:
        cart = commerce.add_to_cart(
            db,
            host,
            dish_id=body.dish_id,
            quantity=body.quantity,
            mode="add",
            added_by=body.friend_name.strip(),
        )
        return {"ok": True, "cart": _strip_group_cart_private_fields(cart)}
    except CommerceError as exc:
        # S6: never leak the host's diet or allergen profile in public group-order errors
        if exc.code in ("DIET_VIOLATION", "ALLERGEN_VIOLATION", "SAFETY_GUARDRAIL_BLOCKED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"ok": False, "error_code": "GROUP_ITEM_NOT_ALLOWED", "error": "This dish is not allowed in this group order."},
            ) from exc
        raise _handle_commerce_error(exc) from exc


# Serve built React frontend if present
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        api_app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @api_app.get("/")
    def serve_spa_index():
        return FileResponse(FRONTEND_DIST / "index.html")


class TwiggyASGIApp:
    """Routes /mcp and /.well-known/* to the authenticated Streamable HTTP MCP subapp, and everything else to FastAPI."""

    def __init__(self, fastapi_app: FastAPI, mcp_app: Any):
        self.fastapi_app = fastapi_app
        self.mcp_app = mcp_app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.fastapi_app(scope, receive, send)
            return
        path = scope.get("path", "")
        if path == "/mcp" or path.startswith("/mcp/") or path.startswith("/.well-known/"):
            # Normalize /mcp/ -> /mcp so MCPServer's /mcp route matches seamlessly
            if path == "/mcp/":
                scope = dict(scope, path="/mcp")
            await self.mcp_app(scope, receive, send)
            return
        await self.fastapi_app(scope, receive, send)


app = TwiggyASGIApp(api_app, mcp_subapp)
