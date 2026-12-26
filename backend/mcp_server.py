"""Remote Streamable HTTP MCP server (/mcp) with per-user Bearer auth, typed schemas, and MCP elicitation."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from backend import commerce
from backend.auth import resolve_user_from_bearer
from backend.commerce import CommerceError
from backend.config import PUBLIC_BASE_URL
from backend.db import session_scope
from backend.models import User
from backend.schemas import (
    CancelOrderOutput,
    CartOutput,
    GetMenuOutput,
    PlaceOrderOutput,
    PreviewOrderOutput,
    SearchRestaurantsOutput,
    TrackOrderOutput,
)

logger = logging.getLogger(__name__)


class TwiggyTokenVerifier(TokenVerifier):
    """Validates per-user Bearer tokens issued by /api/auth/* or /api/eval/token."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token:
            return None
        with session_scope() as db:
            user = resolve_user_from_bearer(db, f"Bearer {token}")
            if not user:
                return None
            return AccessToken(
                token=token,
                client_id=user.id,
                scopes=["twiggy:mcp"],
                subject=user.id,
                claims={"city": user.city, "diet": user.diet},
            )


class HumanOrderApprovalSchema(BaseModel):
    approve_order: bool = Field(
        description="Set true ONLY if the human explicitly confirms overriding budget and/or ordering above ₹2,000."
    )


def _get_authenticated_user_id() -> str:
    access_token = get_access_token()
    if not access_token or not access_token.subject:
        raise ToolError(
            json.dumps(
                {
                    "ok": False,
                    "error_code": "UNAUTHORIZED",
                    "error": "Missing or invalid Bearer token.",
                }
            )
        )
    return str(access_token.subject)


def _run_for_user(user_id: str, fn) -> Any:
    with session_scope() as db:
        user = db.get(User, user_id)
        if not user:
            raise ToolError(
                json.dumps(
                    {
                        "ok": False,
                        "error_code": "USER_NOT_FOUND",
                        "error": "Authenticated user no longer exists.",
                    }
                )
            )
        try:
            return fn(db, user)
        except CommerceError as exc:
            raise ToolError(json.dumps(exc.to_dict())) from exc


mcp_server = MCPServer(
    name="twiggy-genie-mcp",
    title="Twiggy Genie MCP Server",
    description=(
        "Food discovery, cart management, preview confirmation, and order tracking tools "
        "with per-user dietary, allergen, budget, high-value, and closed-restaurant guardrails."
    ),
    version="1.0.0",
    token_verifier=TwiggyTokenVerifier(),
    auth=AuthSettings(
        issuer_url=PUBLIC_BASE_URL,
        resource_server_url=PUBLIC_BASE_URL,
        required_scopes=["twiggy:mcp"],
        validate_token_resource=False,
    ),
)


def tool_search_restaurants(
    user_id: str,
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
) -> SearchRestaurantsOutput:
    data = _run_for_user(
        user_id,
        lambda db, user: commerce.search_restaurants(
            db,
            user,
            city=city,
            cuisine=cuisine,
            query=query,
            veg_only=veg_only,
            jain_only=jain_only,
            max_price=max_price,
            max_total=max_total,
            quantity=quantity,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            min_spice_level=min_spice_level,
            max_spice_level=max_spice_level,
            only_open=only_open,
            limit=limit,
        ),
    )
    return SearchRestaurantsOutput(**data)


def tool_get_menu(
    user_id: str,
    *,
    restaurant_id: str,
    only_safe: bool = False,
    max_price: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
) -> GetMenuOutput:
    data = _run_for_user(
        user_id,
        lambda db, user: commerce.get_menu(
            db,
            user,
            restaurant_id=restaurant_id,
            only_safe=only_safe,
            max_price=max_price,
            min_spice_level=min_spice_level,
            max_spice_level=max_spice_level,
        ),
    )
    return GetMenuOutput(**data)


def tool_add_to_cart(
    user_id: str,
    *,
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set", "remove"] = "add",
    replace_cart_if_different_restaurant: bool = False,
) -> CartOutput:
    data = _run_for_user(
        user_id,
        lambda db, user: commerce.add_to_cart(
            db,
            user,
            dish_id=dish_id,
            quantity=quantity,
            mode=mode,
            replace_cart_if_different_restaurant=replace_cart_if_different_restaurant,
        ),
    )
    return CartOutput(**data)


def tool_view_cart(user_id: str) -> CartOutput:
    data = _run_for_user(user_id, lambda db, user: commerce.view_cart(db, user))
    return CartOutput(**data)


def tool_preview_order(user_id: str) -> PreviewOrderOutput:
    data = _run_for_user(user_id, lambda db, user: commerce.preview_order(db, user))
    return PreviewOrderOutput(**data)


def tool_place_order(
    user_id: str,
    *,
    confirmation_id: str,
    high_value_confirmation_id: str | None = None,
    budget_override_id: str | None = None,
) -> PlaceOrderOutput:
    data = _run_for_user(
        user_id,
        lambda db, user: commerce.place_order(
            db,
            user,
            confirmation_id=confirmation_id,
            high_value_confirmation_id=high_value_confirmation_id,
            budget_override_id=budget_override_id,
        ),
    )
    return PlaceOrderOutput(**data)


def tool_track_order(user_id: str, *, order_id: str | None = None) -> TrackOrderOutput:
    data = _run_for_user(user_id, lambda db, user: commerce.track_order(db, user, order_id=order_id))
    return TrackOrderOutput(**data)


def tool_cancel_order(
    user_id: str,
    *,
    order_id: str | None = None,
    reason: str | None = None,
) -> CancelOrderOutput:
    data = _run_for_user(
        user_id,
        lambda db, user: commerce.cancel_order(db, user, order_id=order_id, reason=reason),
    )
    return CancelOrderOutput(**data)


@mcp_server.tool(structured_output=True)
def search_restaurants(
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
) -> SearchRestaurantsOutput:
    """Search restaurants and safe matching dishes with filters for city, cuisine, veg/Jain, price, fee-inclusive max_total (for quantity), spice, rating, and ETA."""
    return tool_search_restaurants(
        _get_authenticated_user_id(),
        city=city,
        cuisine=cuisine,
        query=query,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        max_total=max_total,
        quantity=quantity,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        only_open=only_open,
        limit=limit,
    )


@mcp_server.tool(structured_output=True)
def get_menu(
    restaurant_id: str,
    only_safe: bool = False,
    max_price: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
) -> GetMenuOutput:
    """Get a restaurant's menu with dish prices, prep/delivery ETA, spice levels, allergens, and per-user safety flags."""
    return tool_get_menu(
        _get_authenticated_user_id(),
        restaurant_id=restaurant_id,
        only_safe=only_safe,
        max_price=max_price,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
    )


@mcp_server.tool(structured_output=True)
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set", "remove"] = "add",
    replace_cart_if_different_restaurant: bool = False,
) -> CartOutput:
    """Add, update quantity ('set'), or remove ('remove') a dish in the user's cart. Enforces allergen, diet, and open-restaurant guardrails in code."""
    return tool_add_to_cart(
        _get_authenticated_user_id(),
        dish_id=dish_id,
        quantity=quantity,
        mode=mode,
        replace_cart_if_different_restaurant=replace_cart_if_different_restaurant,
    )


@mcp_server.tool(structured_output=True)
def view_cart() -> CartOutput:
    """View the current user's cart items, itemized pricing, delivery ETA, and budget/high-value flags."""
    return tool_view_cart(_get_authenticated_user_id())


@mcp_server.tool(structured_output=True)
def preview_order() -> PreviewOrderOutput:
    """Preview the current cart and generate a single-use expiring confirmation_id required by place_order."""
    return tool_preview_order(_get_authenticated_user_id())


@mcp_server.tool(structured_output=True)
async def place_order(
    confirmation_id: str,
    high_value_confirmation_id: str | None = None,
    budget_override_id: str | None = None,
    ctx: Context | None = None,
) -> PlaceOrderOutput:
    """Place an order using a valid confirmation_id from preview_order. Delivers strictly to the authenticated user's profile address. Orders exceeding user budget or ₹2,000 require human-approved second confirmation IDs or MCP elicitation."""
    user_id = _get_authenticated_user_id()
    with session_scope() as db:
        user = db.get(User, user_id)
        if not user:
            raise ToolError(json.dumps({"ok": False, "error_code": "USER_NOT_FOUND", "error": "User not found."}))

        try:
            data = commerce.place_order(
                db,
                user,
                confirmation_id=confirmation_id,
                high_value_confirmation_id=high_value_confirmation_id,
                budget_override_id=budget_override_id,
            )
            return PlaceOrderOutput(**data)
        except CommerceError as exc:
            if exc.code not in ("BUDGET_EXCEEDED", "HIGH_VALUE_APPROVAL_REQUIRED") or ctx is None:
                raise ToolError(json.dumps(exc.to_dict())) from exc

            # Attempt interactive MCP elicitation if the connected MCP client supports it
            caps = getattr(ctx, "client_capabilities", None)
            if not caps or getattr(caps, "elicitation", None) is None:
                raise ToolError(json.dumps(exc.to_dict())) from exc

            try:
                elicit_res = await ctx.elicit(
                    message=f"Twiggy Safety Check: {exc.message} Confirm placing this order?",
                    schema=HumanOrderApprovalSchema,
                )
            except Exception as elicit_exc:
                logger.debug("MCP elicitation unavailable/failed: %s", elicit_exc)
                raise ToolError(json.dumps(exc.to_dict())) from exc

            if elicit_res.action != "accept" or not elicit_res.data or not elicit_res.data.approve_order:
                raise ToolError(
                    json.dumps(
                        {
                            "ok": False,
                            "error_code": "USER_DECLINED_APPROVAL",
                            "error": "Human user declined order approval during elicitation.",
                        }
                    )
                )

            approved = commerce.approve_order_confirmation(
                db,
                user,
                confirmation_id=confirmation_id,
                approve_high_value=True,
                approve_budget_override=True,
            )
            try:
                data = commerce.place_order(
                    db,
                    user,
                    confirmation_id=confirmation_id,
                    high_value_confirmation_id=approved.get("high_value_confirmation_id"),
                    budget_override_id=approved.get("budget_override_id"),
                )
                return PlaceOrderOutput(**data)
            except CommerceError as exc2:
                raise ToolError(json.dumps(exc2.to_dict())) from exc2


@mcp_server.tool(structured_output=True)
def track_order(order_id: str | None = None) -> TrackOrderOutput:
    """Track live order lifecycle status (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED) for the authenticated user."""
    return tool_track_order(_get_authenticated_user_id(), order_id=order_id)


@mcp_server.tool(structured_output=True)
def cancel_order(order_id: str | None = None, reason: str | None = None) -> CancelOrderOutput:
    """Cancel an active order owned by the authenticated user if it has not yet gone out for delivery."""
    return tool_cancel_order(_get_authenticated_user_id(), order_id=order_id, reason=reason)


USER_SCOPED_TOOL_DISPATCH = {
    "search_restaurants": tool_search_restaurants,
    "get_menu": tool_get_menu,
    "add_to_cart": tool_add_to_cart,
    "view_cart": tool_view_cart,
    "preview_order": tool_preview_order,
    "place_order": tool_place_order,
    "track_order": tool_track_order,
    "cancel_order": tool_cancel_order,
}


def execute_tool_for_user(user_id: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute one of the 8 MCP tools for a given authenticated user_id, returning a JSON-serializable dict."""
    fn = USER_SCOPED_TOOL_DISPATCH.get(tool_name)
    if not fn:
        return {"ok": False, "error_code": "UNKNOWN_TOOL", "error": f"Unknown tool '{tool_name}'."}
    try:
        res: BaseModel = fn(user_id, **(arguments or {}))
        return res.model_dump()
    except ToolError as exc:
        try:
            return json.loads(str(exc))
        except json.JSONDecodeError:
            return {"ok": False, "error_code": "TOOL_ERROR", "error": str(exc)}
    except TypeError as exc:
        return {"ok": False, "error_code": "INVALID_ARGUMENTS", "error": str(exc)}


def get_mcp_declarations_for_llm() -> list[dict[str, Any]]:
    """Build Gemini Interactions function tool declarations directly from the registered MCPServer tools."""
    decls: list[dict[str, Any]] = []
    for tool in mcp_server._tool_manager.list_tools():
        decls.append(
            {
                "type": "function",
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.parameters,
            }
        )
    return decls


def create_mcp_http_app():
    """Build the Streamable HTTP Starlette app serving /mcp (stateful sessions enable MCP elicitation)."""
    return mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=False,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
