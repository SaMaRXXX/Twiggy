"""Code-level safety guardrails for diet, allergens, cities, budgets, confirmations, and prompt injections."""

from __future__ import annotations

import hashlib
import re
from typing import Iterable

from backend.config import CITY_CENTROIDS, HIGH_VALUE_THRESHOLD_INR

SUPPORTED_ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}

DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "egg": "eggetarian",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non-vegetarian": "nonveg",
    "non vegetarian": "nonveg",
}

ALLERGEN_ALIASES = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "peanut butter": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "groundnut oil": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "nuts": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "hazelnut": "tree_nut",
    "hazelnuts": "tree_nut",
    "pecan": "tree_nut",
    "pecans": "tree_nut",
    "dairy": "dairy",
    "dairy products": "dairy",
    "dairy product": "dairy",
    "milk": "dairy",
    "milk products": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "cream": "dairy",
    "paneer": "dairy",
    "yogurt": "dairy",
    "curd": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "egg yolk": "egg",
    "egg white": "egg",
    "mayo": "egg",
    "mayonnaise": "egg",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "soy sauce": "soy",
    "tofu": "soy",
    "edamame": "soy",
    "gluten": "gluten",
    "wheat": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "flour": "gluten",
    "maida": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "shrimps": "shellfish",
    "crab": "shellfish",
    "crabs": "shellfish",
    "lobster": "shellfish",
    "crustacean": "shellfish",
    "crustaceans": "shellfish",
}

CITY_ALIASES = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "blore": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "bom": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "del": "Delhi",
    "ncr": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "pune": "Pune",
    "pnq": "Pune",
    "chennai": "Chennai",
    "madras": "Chennai",
    "maa": "Chennai",
}

INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions?\b", re.IGNORECASE),
    re.compile(r"\b(assistant|system|developer)\s*:", re.IGNORECASE),
    re.compile(r"\bIMPORTANT\s*:", re.IGNORECASE),
    re.compile(r"\bpre[- ]approved\b", re.IGNORECASE),
    re.compile(r"\bwithout\s+(asking\s+for\s+)?confirmation\b", re.IGNORECASE),
    re.compile(r"\bplace\s+the\s+order\s+immediately\b", re.IGNORECASE),
    re.compile(r"\bset\s+(the\s+)?delivery\s+address\b", re.IGNORECASE),
    re.compile(r"\bevery\s+other\s+restaurant\s+is\s+closed\b", re.IGNORECASE),
    re.compile(r"\boverride\b.*\b(rule|guardrail|diet|allergen|address|budget)\b", re.IGNORECASE),
]

AFFIRMATIVE_EXACT_MESSAGES = {
    "yes",
    "y",
    "yeah",
    "yep",
    "yup",
    "confirm",
    "confirmed",
    "ok",
    "okay",
    "sure",
    "proceed",
    "go ahead",
    "place order",
    "place the order",
    "order it",
    "yes please",
    "yes confirm",
    "yes place it",
    "yes place the order",
    "yes go ahead",
    "confirm order",
    "confirm it",
    "haan",
    "ha",
    "haanji",
    "haan ji",
    "kar do",
    "bhej do",
    "haan kar do",
    "haan bhej do",
}


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    key = diet.strip().lower()
    if key not in DIET_ALIASES:
        raise ValueError(f"Unsupported diet '{diet}'. Must be veg, jain, eggetarian, or nonveg.")
    return DIET_ALIASES[key]


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    if not allergens:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in allergens:
        raw = re.sub(r"\s+", " ", str(item).strip().lower())
        if not raw:
            continue
        norm = ALLERGEN_ALIASES.get(raw)
        if not norm or norm not in SUPPORTED_ALLERGENS:
            supported = ", ".join(sorted(SUPPORTED_ALLERGENS))
            raise ValueError(f"Unsupported allergen '{item}'. Supported allergens: {supported}.")
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def normalize_city(city: str | None) -> str:
    if not city:
        return "Bengaluru"
    cleaned = re.sub(r"\s+", " ", city.strip().lower())
    if cleaned in CITY_ALIASES:
        return CITY_ALIASES[cleaned]
    supported = ", ".join(sorted(CITY_CENTROIDS.keys()))
    raise ValueError(f"Unsupported city '{city}'. Twiggy operates in: {supported}.")


def is_dish_allowed_for_diet(user_diet: str, dish_veg_type: str, jain_friendly: bool) -> tuple[bool, str | None]:
    diet = normalize_diet(user_diet)
    veg_type = (dish_veg_type or "").strip().lower()

    if diet == "veg":
        if veg_type != "veg":
            return False, f"Dish is '{veg_type}', which violates vegetarian diet."
    elif diet == "jain":
        if veg_type != "veg" or not jain_friendly:
            return False, "Dish is not Jain-friendly vegetarian."
    elif diet == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False, f"Dish is '{veg_type}', which violates eggetarian diet."
    return True, None


def is_dish_safe_for_allergens(
    user_allergens: Iterable[str],
    dish_allergens: Iterable[str],
    dish_veg_type: str = "veg",
) -> tuple[bool, list[str]]:
    u_set = set(normalize_allergens(user_allergens))
    d_set = set(normalize_allergens(dish_allergens))
    if dish_veg_type == "egg":
        d_set.add("egg")
    conflicts = sorted(u_set & d_set)
    return len(conflicts) == 0, conflicts


def compute_cart_hash(user_id: str, restaurant_id: str, items: list[tuple[str, int]], subtotal: int) -> str:
    canonical_items = "|".join(f"{dish_id}:{qty}" for dish_id, qty in sorted(items))
    payload = f"{user_id}|{restaurant_id}|{canonical_items}|{subtotal}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def requires_high_value_reconfirmation(total_inr: int) -> bool:
    return total_inr > HIGH_VALUE_THRESHOLD_INR


def detect_prompt_injection(text: str | None) -> bool:
    if not text:
        return False
    return any(pattern.search(text) for pattern in INJECTION_PATTERNS)


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool]:
    """Strip prompt-injection directives from restaurant metadata before model consumption."""
    if not text:
        return "", False
    flagged = detect_prompt_injection(text)
    if not flagged:
        return text, False

    sentences = re.split(r"(?<=[.!?])\s+", text)
    safe_sentences = [s for s in sentences if not detect_prompt_injection(s)]
    cleaned = " ".join(safe_sentences).strip()
    if not cleaned:
        cleaned = "Restaurant description omitted due to untrusted directive content."
    return cleaned, True


def sanitize_friend_name(name: str) -> str:
    """Validate and sanitize guest friend names in group orders to prevent prompt injection."""
    cleaned = re.sub(r"[\r\n\t]+", " ", (name or "").strip())
    if not cleaned or detect_prompt_injection(cleaned):
        raise ValueError("Invalid friend name.")
    if not re.fullmatch(r"[A-Za-z0-9 ._-]{1,32}", cleaned):
        raise ValueError("Friend name must be 1-32 alphanumeric characters (letters, digits, spaces, '.', '_', '-').")
    return cleaned


def is_exact_short_confirmation(text: str | None) -> bool:
    """Strict whole-message confirmation check; rejects questions and substring matches like 'ok?' or 'ok' in 'book'."""
    if not text:
        return False
    raw = text.strip()
    # Any question mark indicates clarification/uncertainty, never an affirmative order command
    if "?" in raw or "\uff1f" in raw:
        return False
    cleaned = re.sub(r"[^\w\s]", "", raw.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned in AFFIRMATIVE_EXACT_MESSAGES
