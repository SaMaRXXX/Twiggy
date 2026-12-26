"""Authentication, password hashing, JWT tokens, and eval user provisioning."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import CITY_CENTROIDS, JWT_SECRET, TOKEN_TTL_HOURS, resolve_address_coords
from backend.db import get_db
from backend.guardrails import normalize_allergens, normalize_city, normalize_diet
from backend.models import User


PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    parts = stored_hash.split("$")
    if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
        try:
            iters = int(parts[1])
            salt, expected_hex = parts[2], parts[3]
        except ValueError:
            return False
    elif len(parts) == 2:
        # Backwards compatibility for legacy 100k hashes
        iters = 100_000
        salt, expected_hex = parts[0], parts[1]
    else:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iters)
    return hmac.compare_digest(digest.hex(), expected_hex)


def create_access_token(user: User, token_use: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    resolved_use = token_use or ("mcp" if user.is_eval else "web")
    payload = {
        "sub": user.id,
        "email": user.email,
        "is_eval": user.is_eval,
        "token_use": resolved_use,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=TOKEN_TTL_HOURS)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def create_mcp_token(user: User) -> str:
    """Issue a scoped MCP bearer token that cannot self-approve orders via human-only REST /approve."""
    return create_access_token(user, token_use="mcp")


def decode_token_payload(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        if not payload.get("sub"):
            raise ValueError("Missing subject in token")
        return payload
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired bearer token: {exc}",
        ) from exc


def decode_user_id_from_token(token: str) -> str:
    payload = decode_token_payload(token)
    return str(payload["sub"])


def extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization: Bearer <token> header",
        )
    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty bearer token",
        )
    return token


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = extract_bearer_token(request)
    user_id = decode_user_id_from_token(token)
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found for token")
    return user


def get_human_web_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Require a non-eval web UI login token; blocks MCP/eval bearer tokens from self-approving via REST."""
    token = extract_bearer_token(request)
    payload = decode_token_payload(token)
    if payload.get("token_use") != "web" or payload.get("is_eval"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "MCP and eval bearer tokens cannot self-approve orders via REST /approve. "
                "Approve interactively in the Twiggy web app (/?approve=...) or via MCP elicitation."
            ),
        )
    user = db.get(User, str(payload["sub"]))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found for token")
    if user.is_eval:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Eval/MCP accounts cannot self-approve via REST /approve.",
        )
    return user


def resolve_user_from_bearer(db: Session, auth_header: str | None) -> User | None:
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id = payload.get("sub")
        if not user_id:
            return None
        return db.get(User, str(user_id))
    except jwt.PyJWTError:
        return None


def create_user_record(
    db: Session,
    *,
    email: str,
    password: str,
    name: str = "Twiggy User",
    city: str = "Bengaluru",
    address: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    diet: str = "veg",
    allergens: list[str] | None = None,
    default_budget: int = 500,
    is_eval: bool = False,
) -> tuple[User, str]:
    norm_city = normalize_city(city)
    _, _, default_addr = CITY_CENTROIDS.get(norm_city, CITY_CENTROIDS["Bengaluru"])
    final_addr = (address or default_addr).strip()
    resolved_lat, resolved_lng = resolve_address_coords(norm_city, final_addr, lat=lat, lng=lng)
    norm_diet = normalize_diet(diet)
    norm_allergens = normalize_allergens(allergens)

    existing = db.scalar(select(User).where(User.email == email.lower().strip()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        id=f"U_{uuid.uuid4().hex[:12]}",
        email=email.lower().strip(),
        name=name.strip() or "Twiggy User",
        password_hash=hash_password(password),
        address=final_addr,
        city=norm_city,
        lat=resolved_lat,
        lng=resolved_lng,
        diet=norm_diet,
        allergens=norm_allergens,
        default_budget=max(50, int(default_budget or 500)),
        is_eval=is_eval,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user)
    return user, token


def is_human_web_token_payload(payload: dict[str, Any], user: User | None) -> bool:
    return bool(
        user
        and not user.is_eval
        and payload.get("token_use") == "web"
        and not payload.get("is_eval")
    )


def create_demo_web_user(db: Session, profile: dict[str, Any]) -> tuple[User, str]:
    """Create a throwaway web account for the browser Demo button (never uses /api/eval/token)."""
    unique_id = uuid.uuid4().hex[:12]
    city = profile.get("city") or "Bengaluru"
    diet = profile.get("diet") or "veg"
    allergens = profile.get("allergens") or []
    budget = profile.get("budget")
    if budget is None:
        budget = 500
    address = profile.get("address")
    lat = profile.get("lat")
    lng = profile.get("lng")

    return create_user_record(
        db,
        email=f"demo_{unique_id}@demo.twiggy.local",
        password=secrets.token_urlsafe(24),
        name=f"Demo User {unique_id[:6]}",
        city=city,
        address=address,
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=allergens,
        default_budget=int(budget),
        is_eval=False,
    )


def create_eval_user(db: Session, profile: dict[str, Any]) -> tuple[User, str]:
    """Create a fresh isolated user from POST /api/eval/token profile and return (user, bearer_token)."""
    unique_id = uuid.uuid4().hex[:12]
    city = profile.get("city") or "Bengaluru"
    diet = profile.get("diet") or "veg"
    allergens = profile.get("allergens") or []
    budget = profile.get("budget")
    if budget is None:
        budget = 500
    address = profile.get("address")
    lat = profile.get("lat")
    lng = profile.get("lng")

    return create_user_record(
        db,
        email=f"eval_{unique_id}@eval.twiggy.local",
        password=secrets.token_urlsafe(24),
        name=f"Eval User {unique_id[:6]}",
        city=city,
        address=address,
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=allergens,
        default_budget=int(budget),
        is_eval=True,
    )


def serialize_user_profile(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "address": user.address,
        "city": user.city,
        "lat": user.lat,
        "lng": user.lng,
        "diet": user.diet,
        "allergens": list(user.allergens or []),
        "default_budget": user.default_budget,
        "is_eval": user.is_eval,
    }
