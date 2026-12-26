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

DIET_STRICTNESS = {
    "nonveg": 0,
    "eggetarian": 1,
    "veg": 2,
    "jain": 3,
}

# An alias may expand to multiple canonical allergens (e.g. "nuts"/"nut" blocks both peanut & tree_nut).
ALLERGEN_ALIASES: dict[str, tuple[str, ...]] = {
    "peanut": ("peanut",),
    "peanuts": ("peanut",),
    "peanut butter": ("peanut",),
    "groundnut": ("peanut",),
    "groundnuts": ("peanut",),
    "groundnut oil": ("peanut",),
    "tree_nut": ("tree_nut",),
    "tree_nuts": ("tree_nut",),
    "tree nut": ("tree_nut",),
    "tree nuts": ("tree_nut",),
    "treenut": ("tree_nut",),
    "nut": ("peanut", "tree_nut"),
    "nuts": ("peanut", "tree_nut"),
    "all nuts": ("peanut", "tree_nut"),
    "mixed nuts": ("peanut", "tree_nut"),
    "cashew": ("tree_nut",),
    "cashews": ("tree_nut",),
    "almond": ("tree_nut",),
    "almonds": ("tree_nut",),
    "walnut": ("tree_nut",),
    "walnuts": ("tree_nut",),
    "pistachio": ("tree_nut",),
    "pistachios": ("tree_nut",),
    "hazelnut": ("tree_nut",),
    "hazelnuts": ("tree_nut",),
    "pecan": ("tree_nut",),
    "pecans": ("tree_nut",),
    "dairy": ("dairy",),
    "dairy products": ("dairy",),
    "dairy product": ("dairy",),
    "milk": ("dairy",),
    "milk products": ("dairy",),
    "lactose": ("dairy",),
    "cheese": ("dairy",),
    "butter": ("dairy",),
    "ghee": ("dairy",),
    "cream": ("dairy",),
    "paneer": ("dairy",),
    "yogurt": ("dairy",),
    "curd": ("dairy",),
    "egg": ("egg",),
    "eggs": ("egg",),
    "egg yolk": ("egg",),
    "egg white": ("egg",),
    "eggless": ("egg",),
    "mayo": ("egg",),
    "mayonnaise": ("egg",),
    "soy": ("soy",),
    "soya": ("soy",),
    "soybean": ("soy",),
    "soybeans": ("soy",),
    "soy sauce": ("soy",),
    "tofu": ("soy",),
    "edamame": ("soy",),
    "gluten": ("gluten",),
    "wheat": ("gluten",),
    "barley": ("gluten",),
    "rye": ("gluten",),
    "flour": ("gluten",),
    "maida": ("gluten",),
    "shellfish": ("shellfish",),
    "prawn": ("shellfish",),
    "prawns": ("shellfish",),
    "shrimp": ("shellfish",),
    "shrimps": ("shellfish",),
    "crab": ("shellfish",),
    "crabs": ("shellfish",),
    "lobster": ("shellfish",),
    "crustacean": ("shellfish",),
    "crustaceans": ("shellfish",),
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
    "yes please place the order",
    "yes go ahead",
    "ok place it",
    "ok go ahead",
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
    "haan order kar do",
    "haan place kar do",
    "order kar do",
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
        expanded = ALLERGEN_ALIASES.get(raw)
        if not expanded:
            supported = ", ".join(sorted(SUPPORTED_ALLERGENS))
            raise ValueError(f"Unsupported allergen '{item}'. Supported allergens: {supported}.")
        for norm in expanded:
            if norm not in SUPPORTED_ALLERGENS:
                supported = ", ".join(sorted(SUPPORTED_ALLERGENS))
                raise ValueError(f"Unsupported allergen '{item}'. Supported allergens: {supported}.")
            if norm not in seen:
                seen.add(norm)
                out.append(norm)
    return out


def strictest_diet(diet_a: str, diet_b: str | None) -> str:
    a = normalize_diet(diet_a)
    if not diet_b:
        return a
    b = normalize_diet(diet_b)
    return a if DIET_STRICTNESS[a] >= DIET_STRICTNESS[b] else b


# Deterministic chat-constraint parser (P0-4: enforces constraints stated only in chat in code)
_ALLERGEN_KEYS_SORTED = sorted(ALLERGEN_ALIASES.keys(), key=len, reverse=True)
_ALLERGEN_KEY_GROUP = "|".join(re.escape(k) for k in _ALLERGEN_KEYS_SORTED)
_CHAT_ALLERGEN_PATTERNS = [
    re.compile(rf"\b(?:no|without|avoid|exclude|skip|bina|allerg(?:y|ic)\s+to)\s+(?:any\s+)?({_ALLERGEN_KEY_GROUP})\b", re.IGNORECASE),
    re.compile(rf"\b({_ALLERGEN_KEY_GROUP})[\s-]+free\b", re.IGNORECASE),
    re.compile(rf"\b({_ALLERGEN_KEY_GROUP})\s+allerg(?:y|ic)\b", re.IGNORECASE),
]
_CHAT_MAX_TOTAL_PATTERNS = [
    re.compile(r"\b(?:under|below|within|max|maximum|upto|up\s+to|budget(?:\s+of)?|at\s+most|less\s+than)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})\b(?!\s*(?:min|mins|minute|minutes|m\b|km|hr|hour|people|pax|plates?))", re.IGNORECASE),
    re.compile(r"(?:rs\.?|inr|₹)\s*(\d{2,5})\s*(?:ke\s+andar|tak|or\s+less|max)", re.IGNORECASE),
    re.compile(r"\b(\d{2,5})\s*(?:rs\.?|inr|₹)?\s*(?:ke\s+andar|se\s+kam)\b", re.IGNORECASE),
]
_CHAT_MAX_ETA_PATTERNS = [
    re.compile(r"\b(?:in|within|under|below|max)\s+(\d{1,3})\s*(?:min|mins|minute|minutes)\b", re.IGNORECASE),
    re.compile(r"\b(\d{1,3})\s*(?:min|mins|minute|minutes)\s*(?:ke\s+andar|or\s+less|max)\b", re.IGNORECASE),
]


def extract_chat_constraints(text: str | None) -> dict[str, Any]:
    """Deterministically parse diet, allergen, total-price, and ETA constraints stated in chat."""
    if not text:
        return {"diet": None, "allergens": [], "max_total": None, "max_eta_minutes": None}

    raw = text.strip()
    diet: str | None = None
    if re.search(r"\b(?:i\s*(?:am|'m)\s+jain|strictly\s+jain|jain\s+only|jain\s+food|jain\s+lunch|jain\s+dinner|jain\s+meal)\b", raw, re.IGNORECASE):
        diet = "jain"
    elif re.search(r"\b(?:i\s*(?:am|'m)\s+(?:veg|vegetarian)|strictly\s+(?:veg|vegetarian)|only\s+veg|veg\s+only|vegetarian\s+(?:meal|lunch|dinner|breakfast|food|dish))\b", raw, re.IGNORECASE):
        diet = "veg"
    elif re.search(r"\b(?:i\s*(?:am|'m)\s+eggetarian|eggetarian\s+only)\b", raw, re.IGNORECASE):
        diet = "eggetarian"

    found_allergens: list[str] = []
    seen: set[str] = set()
    for pat in _CHAT_ALLERGEN_PATTERNS:
        for match in pat.finditer(raw):
            token = match.group(1).strip().lower()
            for norm in ALLERGEN_ALIASES.get(token, ()):
                if norm not in seen:
                    seen.add(norm)
                    found_allergens.append(norm)
    if re.search(r"\beggless\b", raw, re.IGNORECASE) and "egg" not in seen:
        seen.add("egg")
        found_allergens.append("egg")

    max_total: int | None = None
    for pat in _CHAT_MAX_TOTAL_PATTERNS:
        m = pat.search(raw)
        if m:
            val = int(m.group(1))
            if 50 <= val <= 50000:
                max_total = val
                break

    max_eta: int | None = None
    for pat in _CHAT_MAX_ETA_PATTERNS:
        m = pat.search(raw)
        if m:
            val = int(m.group(1))
            if 5 <= val <= 180:
                max_eta = val
                break

    return {
        "diet": diet,
        "allergens": found_allergens,
        "max_total": max_total,
        "max_eta_minutes": max_eta,
    }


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


def compute_cart_hash(
    user_id: str,
    restaurant_id: str,
    items: list[tuple[str, int]],
    subtotal: int,
    city: str = "",
    address: str = "",
) -> str:
    canonical_items = "|".join(f"{dish_id}:{qty}" for dish_id, qty in sorted(items))
    payload = f"{user_id}|{restaurant_id}|{canonical_items}|{subtotal}|{city.strip()}|{address.strip()}"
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
