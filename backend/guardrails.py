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
    "moongfali": ("peanut",),
    "moongphali": ("peanut",),
    "mungfali": ("peanut",),
    "singdana": ("peanut",),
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
    "kaju": ("tree_nut",),
    "almond": ("tree_nut",),
    "almonds": ("tree_nut",),
    "badam": ("tree_nut",),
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
    "doodh": ("dairy",),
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
    "anda": ("egg",),
    "ande": ("egg",),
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
    "shell fish": ("shellfish",),
    "seafood": ("shellfish",),
    "sea food": ("shellfish",),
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
    "yes go for it",
    "go for it",
    "ok place it",
    "ok go ahead",
    "confirm order",
    "confirm the order",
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

# Match every non-overlapping trigger phrase independently so a second allergy
# in the same sentence ("no peanuts please, and I'm allergic to egg") is never skipped (S1).
_NO_ALLERGY_RE = re.compile(
    r"\b(?:no|(?:don'?t|do\s+not)\s+have(?:\s+any)?|zero|without(?:\s+any)?)\s+(?:(?:known|other|food)\s+)*allerg(?:y|ies)\b"
    r"(?!\s*,?\s*(?:except|other\s+than|apart\s+from|besides)\b)"
    r"|\bnot\s+allergic\s+to\s+(?:anything|any\s+food)\b",
    re.IGNORECASE,
)
_HOLD_NON_FOOD = r"(?:order|cart|phone|line|thought|delivery|checkout|button|payment|table|sec|second|moment|on)"

_TRIGGER_LOOKAHEAD = (
    r"(?:\bno[ \t]+(?:any[ \t]+)?|\bwithout[ \t]+|\bavoid[ \t]+|\bexclude[ \t]+|\bskip[ \t]+|\bbina[ \t]+"
    rf"|\bnothing[ \t]+with[ \t]+|\bhold[ \t]+(?:the[ \t]+)?(?!{_HOLD_NON_FOOD}\b)"
    r"|\bdon'?t[ \t]+(?:add|include|put|give)[ \t]+(?:any[ \t]+)?|\bdo[ \t]+not[ \t]+(?:add|include|put|give)[ \t]+(?:any[ \t]+)?"
    r"|\ballerg(?:y|ic)[ \t]+to[ \t]+|\bintolerant[ \t]+to[ \t]+"
    r"|\b(?:get[ \t]+)?(?:hives|rash|rashes|sick|reactions?)[ \t]+from[ \t]+"
    r"|\b(?:my[ \t]+stomach[ \t]+|i[ \t]+)?(?:can'?t|cannot|don'?t|do[ \t]+not)[ \t]+(?:eat|have|take|consume|tolerate|handle|stomach|digest|deal[ \t]+with)[ \t]+)"
)
_CHAT_ALLERGEN_LIST_TRIGGERS = re.compile(
    rf"{_TRIGGER_LOOKAHEAD}([^.!?;]+)",
    re.IGNORECASE,
)
_CHAT_REVERSE_ALLERGY_RE = re.compile(
    r"(?:mujhe[ \t]+)?([^.!?;]+?)[ \t]+(?:se[ \t]+(?:allerg(?:y|ic)|problem|dikkat|pareshani|issue)|suit[ \t]+nahi|makes?[ \t]+me[ \t]+sick|(?:could|can|might|will|would)[ \t]+(?:kill|harm|hurt)[ \t]+me|nahi[ \t]+chahiye|nahin[ \t]+chahiye|mat[ \t]+daalna|mat[ \t]+dalna)\b",
    re.IGNORECASE,
)
_CHAT_INTOLERANCE_RE = re.compile(
    rf"\b({_ALLERGEN_KEY_GROUP})\s+(?:intoleran(?:t|ce)|sensitiv(?:e|ity)|allerg(?:y|ic))\b",
    re.IGNORECASE,
)
_CHAT_FREE_PATTERN = re.compile(rf"\b({_ALLERGEN_KEY_GROUP})[\s-]+free\b", re.IGNORECASE)
_CHAT_NOUN_ALLERGY_PATTERN = re.compile(rf"\b({_ALLERGEN_KEY_GROUP})\s+allerg(?:y|ic)\b", re.IGNORECASE)
_CLEARANCE_AFTER_ALLERGEN_RE = re.compile(
    rf"\b({_ALLERGEN_KEY_GROUP})\s+(?:is|are)\s+(?:fine|ok|okay|good|allowed|totally\s+fine)\b",
    re.IGNORECASE,
)
_ALLERGEN_ANY_RE = re.compile(rf"\b({_ALLERGEN_KEY_GROUP})\b", re.IGNORECASE)
_SENTENCE_STRONG_ALLERGY_OR_AVOID_RE = re.compile(
    r"\b(?:allerg(?:y|ic|ies)|intoleran(?:t|ce)|sensitiv(?:e|ity)|celiac|coeliac"
    r"|hives|rash(?:es)?|reaction(?:s)?|makes?\s+me\s+sick|(?:could|can|might|will|would)\s+(?:kill|harm|hurt)\s+me"
    r"|se\s+(?:allerg(?:y|ic)|problem|dikkat|pareshani|issue)|suit\s+nahi|nahi\s+chahiye|nahin\s+chahiye|mat\s+(?:daalna|dalna)"
    rf"|avoid|exclude|skip|without|bina|nothing\s+with|hold\s+(?:the\s+)?(?!{_HOLD_NON_FOOD}\b)"
    r"|don'?t\s+(?:add|include|put|give)|do\s+not\s+(?:add|include|put|give)"
    r"|can'?t\s+(?:eat|have|take|consume|tolerate|handle|stomach|digest|deal\s+with)|cannot\s+(?:eat|have|take|consume|tolerate|handle|stomach|digest|deal\s+with)"
    r"|don'?t\s+(?:eat|have|take|consume|tolerate)|do\s+not\s+(?:eat|have|take|consume|tolerate))\b"
    rf"|\b(?:{_ALLERGEN_KEY_GROUP})[\s-]+free\b",
    re.IGNORECASE,
)
_NO_ALLERGEN_START_RE = re.compile(
    rf"\bno[ \t]+(?:any[ \t]+|all[ \t]+)?(?:[a-z]+[ \t]+(?:and|or|as\s+well\s+as|also|,)[ \t]+)*(?:{_ALLERGEN_KEY_GROUP})\b",
    re.IGNORECASE,
)
_EXPLICIT_ALLERGY_LIST_RE = re.compile(
    r"\b(?:allerg(?:y|ic)[ \t]+to|intoleran(?:t|ce)[ \t]+to|sensitiv(?:e|ity)[ \t]+to"
    r"|(?:my[ \t]+stomach[ \t]+|i[ \t]+)?(?:can'?t|cannot)[ \t]+(?:handle|stomach|digest|deal[ \t]+with)"
    r"|(?:get[ \t]+)?(?:hives|rash|rashes|sick|reactions?)[ \t]+(?:from|to))[ \t]+([^.!?;—–-]+)",
    re.IGNORECASE,
)
_EXPLICIT_ALLERGY_PREFIX_RE = re.compile(
    r"(?:^|[,;])[ \t]*(?:(?:i|my)[ \t]+(?:have|am|'m)[ \t]+(?:a[ \t]+|an[ \t]+)?)?([^.!?;—–,-]+?)[ \t]+"
    r"(?:allerg(?:y|ic|ies)|intoleran(?:t|ce)|sensitiv(?:e|ity)|makes?[ \t]+me[ \t]+sick|(?:could|can|might|will|would)[ \t]+(?:kill|harm|hurt)[ \t]+me"
    r"|se[ \t]+(?:allerg(?:y|ic)|problem|dikkat|pareshani|issue))\b",
    re.IGNORECASE,
)
_CASUAL_AVOID_LIST_RE = re.compile(
    rf"\b(?:no|without|avoid|exclude|skip|bina|nothing[ \t]+with|hold[ \t]+(?:the)?(?!\s*{_HOLD_NON_FOOD}\b)|"
    r"don'?t[ \t]+(?:add|include|put|give)(?:[ \t]+any)?|"
    r"do[ \t]+not[ \t]+(?:add|include|put|give)(?:[ \t]+any)?)[ \t]+([^.!?;—–-]+)",
    re.IGNORECASE,
)
_LIST_STOP_CLAUSE_RE = re.compile(
    r"\b(?:order|get\s+me|show\s+me|find\s+me|bring\s+me|make\s+it|want|need|would\s+like|looking\s+for|"
    r"under|below|within|budget|can\s+you|please\s+order|tell\s+me|deliver|arrives?)\b",
    re.IGNORECASE,
)
_ALLERGY_STOPWORDS = {
    "i", "am", "m", "im", "have", "has", "had", "a", "an", "the", "my", "me", "to", "of", "with", "from",
    "for", "in", "on", "at", "is", "are", "was", "were", "be", "been", "it", "this", "that", "these", "those",
    "and", "or", "as", "well", "also", "along", "plus", "too", "nor", "neither", "aur", "ya", "se", "hai", "hain",
    "mujhe", "muje", "please", "pls", "plz", "any", "all", "some", "very", "severe", "mild", "bad", "really",
    "just", "only", "literally", "even", "still", "not", "no", "none", "nothing", "anything", "something",
    "food", "foods", "dish", "dishes", "item", "items", "ingredient", "ingredients", "meal", "meals", "dinner",
    "lunch", "breakfast", "snack", "snacks", "dessert", "desserts", "can", "cant", "cannot", "dont", "don",
    "do", "did", "t", "eat", "have", "take", "consume", "tolerate", "add", "include", "put", "give", "avoid",
    "exclude", "skip", "without", "bina", "hold", "nahi", "nahin", "chahiye", "mat", "daalna", "dalna",
    "allergy", "allergic", "allergies", "intolerant", "intolerance", "sensitive", "sensitivity", "reaction",
    "reactions", "hives", "rash", "rashes", "sick", "makes", "make", "get", "gets", "problem", "dikkat",
    "pareshani", "issue", "suit", "celiac", "coeliac", "vegan", "veg", "vegetarian", "jain", "nonveg", "non",
    "meat", "chicken", "mutton", "beef", "pork", "fish", "thanks", "thank", "you", "today", "now", "right",
    "like", "want", "need", "know", "sure", "okay", "ok", "fine", "good", "allowed", "totally", "free", "trace",
    "traces", "contained", "contains", "contain", "other", "others", "stuff", "things", "product", "products",
    "spicy", "sweet", "hot", "cold", "light", "heavy", "tasty", "yummy", "nice", "under", "below", "within",
    "budget", "rs", "inr", "min", "mins", "minute", "minutes", "rupees", "each", "per", "two", "one", "three",
    "because", "since", "so", "but", "however", "actually", "maybe", "might", "about", "here", "there", "more",
    "less", "order", "ordered", "ordering", "something", "anything", "everything", "nothing", "else", "please",
    "including", "especially", "specifically", "strictly", "kind", "type", "sort", "form", "based", "related",
    "been", "having", "got", "feeling", "feel", "cause", "causes", "caused", "gives", "give", "really", "super",
    "except", "apart", "besides", "than",
    "son", "daughter", "wife", "husband", "partner", "spouse", "friend", "friends", "kid", "kids",
    "child", "children", "baby", "toddler", "mom", "mother", "dad", "father", "parent", "parents",
    "brother", "sister", "sibling", "family", "guest", "guests", "colleague", "teammate", "roommate",
    "person", "people", "everyone", "someone", "anybody", "we", "us", "our", "ours", "they", "them",
    "their", "he", "him", "his", "she", "her", "hers",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "info", "information", "details", "settings", "policy", "list", "options", "data",
    "filter", "filters", "tracked", "track", "supported", "support", "does", "could", "would", "should", "will",
}
_NON_ALLERGEN_PREFERENCES = {
    "onion", "onions", "garlic", "sugar", "salt", "ice", "oil", "spice", "spices", "chilli", "chili", "pepper",
    "coriander", "cilantro", "tomato", "tomatoes", "potato", "potatoes", "ginger", "msg", "masala", "root",
    "mayo", "sauce", "gravy", "pickle", "salad", "lemon", "lime", "mint", "curry", "leaves", "rice", "bread",
    "roti", "naan", "dal", "paneer", "biryani", "dosa", "idli", "pasta", "noodles", "pizza", "burger",
}
_ALLERGY_ACK_RE = re.compile(
    r"\b(?:skip|ignore|without\s+filtering|can'?t\s+filter|proceed\s+without|continue\s+without|"
    r"order\s+anyway|continue\s+anyway|go\s+ahead\s+anyway|proceed\s+anyway|"
    r"no\s+(?:food\s+)?allerg(?:y|ies)|(?:don'?t|do\s+not)\s+have\s+(?:any\s+)?(?:food\s+)?allerg(?:y|ies)|not\s+allergic\s+to\s+anything|"
    r"i\s+understand|understood|never\s*mind|no\s+problem.*proceed|that'?s\s+(?:fine|ok|okay).*?(?:proceed|order|go\s+ahead)|"
    r"just\s+(?:avoid|block|exclude|filter)\s+(?:the\s+)?(?:supported|known|other|" + _ALLERGEN_KEY_GROUP + r"))\b",
    re.IGNORECASE,
)
_LIST_CONNECTOR_SPLIT_RE = re.compile(
    r"\s*(?:,|/|&|\band\b|\bor\b|\bas\s+well\s+as\b|\balong\s+with\b|\balso\b|\bplus\b|\bnor\b|\baur\b|\bya\b|\bincluding\b)\s*",
    re.IGNORECASE,
)

# Per-item price cap ("under 600 each", "max ₹400 per item")
_CHAT_MAX_ITEM_PRICE_PATTERNS = [
    re.compile(
        r"\b(?:under|below|within|max|maximum|upto|up\s+to|at\s+most|less\s+than)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})\s*(?:each|per\s+(?:item|dish|plate|person)|apiece)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:rs\.?|inr|₹)?\s*(\d{2,5})\s*(?:each|per\s+(?:item|dish|plate|person)|apiece)(?:\s*(?:max|or\s+less|is\s+fine|budget))?",
        re.IGNORECASE,
    ),
]

# Cart total budget cap (newest value replaces older value in session)
_CHAT_MAX_TOTAL_PATTERNS = [
    re.compile(
        r"\b(?:make\s+budget|raise\s+budget\s+to|new\s+budget|budget(?:\s+of|\s+is|\s+up\s+to)?)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d{2,5})\s*(?:rs\.?|inr|₹)?\s*(?:budget|is\s+fine|is\s+okay|is\s+ok|works)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:under|below|within|max|maximum|upto|up\s+to|at\s+most|less\s+than)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})\b"
        r"(?!\s*(?:min|mins|minute|minutes|m\b|km|hr|hour|hours|people|pax|plates?|each|per\s+(?:item|dish|plate|person)|apiece))",
        re.IGNORECASE,
    ),
    re.compile(r"(?:rs\.?|inr|₹)\s*(\d{2,5})\s*(?:ke\s+andar|tak|or\s+less|max|is\s+fine|budget)", re.IGNORECASE),
    re.compile(r"\b(\d{2,5})\s*(?:rs\.?|inr|₹)?\s*(?:ke\s+andar|se\s+kam)\b", re.IGNORECASE),
]

_CHAT_MAX_ETA_PATTERNS = [
    (re.compile(r"\b(?:in|within|under|below|max)\s+(?:half\s+an\s+hour|half\s+hour)\b", re.IGNORECASE), 30),
    (re.compile(r"\b(?:aadhe|adhe)\s+ghante\s+(?:mein|me|ke\s+andar)\b", re.IGNORECASE), 30),
    (re.compile(r"\b(?:in|within|under|below|max)\s+(?:a\s+)?quarter\s+(?:of\s+an\s+)?hour\b", re.IGNORECASE), 15),
    (re.compile(r"\b(?:in|within|under|below|max)\s+(?:an|one|1)\s+hour\b", re.IGNORECASE), 60),
]
_CHAT_MAX_ETA_NUMERIC = [
    re.compile(r"\b(?:in|within|under|below|max)\s+(\d{1,3})\s*(?:min|mins|minute|minutes)\b", re.IGNORECASE),
    re.compile(r"\b(\d{1,3})\s*(?:min|mins|minute|minutes)\s*(?:ke\s+andar|or\s+less|max)\b", re.IGNORECASE),
]

_CHAT_DIET_JAIN_RE = re.compile(
    r"\b(?:i\s*(?:am|'m)\s+(?:a\s+)?jain|strictly\s+jain|jain\s+only|pure\s+jain"
    r"|jain\s+(?:please|pls|plz|diet|food|lunch|dinner|breakfast|meal|options?)|something\s+jain)\b",
    re.IGNORECASE,
)
_CHAT_DIET_VEG_RE = re.compile(
    r"\b(?:i\s*(?:am|'m)\s+(?:a\s+)?(?:veg|vegetarian|vegan)"
    r"|strictly\s+(?:veg|vegetarian|vegan)|vegan\s+(?:please|pls|plz|only|diet|food|meal|lunch|dinner|breakfast|options?)"
    r"|i\s*(?:do\s*not|don'?t|dont)\s+eat\s+(?:meat|non[\s-]?veg|chicken|mutton|fish|seafood)"
    r"|no\s+(?:meat|non[\s-]?veg)"
    r"|strictly\s+(?:veg|vegetarian)|only\s+veg|veg\s+only|vegetarian\s+only"
    r"|(?:veg|vegetarian)\s+(?:please|pls|plz|diet)"
    r"|something\s+(?:veg|vegetarian|vegan)"
    r"|vegetarian\s+(?:food|meal|lunch|dinner|breakfast|option|options|dish|dishes))\b",
    re.IGNORECASE,
)
_CHAT_VEGAN_RE = re.compile(
    r"\b(?:i\s*(?:am|'m)\s+(?:a\s+)?vegan|strictly\s+vegan|vegan\s+(?:only|please|pls|plz|diet|food|meal|lunch|dinner|breakfast|options?)|something\s+vegan)\b",
    re.IGNORECASE,
)
_CHAT_DIET_EGG_RE = re.compile(
    r"\b(?:i\s*(?:am|'m)\s+(?:an\s+)?eggetarian|eggetarian\s+only|eggetarian\s+(?:please|pls|plz))\b",
    re.IGNORECASE,
)


def _extract_allergens_from_list_phrase(phrase: str) -> list[str]:
    """Parse allergen list separated by commas/'and'/'or'/'as well as'/'also'/'along with'/'aur'."""
    cleaned = re.sub(r"\b(?:any|all|the|traces\s+of)\b", " ", phrase.strip().lower())
    parts = _LIST_CONNECTOR_SPLIT_RE.split(cleaned)
    found: list[str] = []
    for part in parts:
        tok = re.sub(r"\s+", " ", part.strip())
        if not tok:
            continue
        # Strip trailing filler like "please"/"pls"/"too" attached directly to last allergen
        tok_clean = re.sub(r"\s+(?:please|pls|plz|too|for\s+me|today|thanks|thank\s+you)$", "", tok).strip()
        # Strip leading filler on Hinglish/English phrases like "mujhe peanut" or "also soy"
        tok_clean = re.sub(r"^(?:mujhe|muje|i\s+have|also|even|literally|plus|well\s+as)\s+", "", tok_clean).strip()
        if tok_clean in ALLERGEN_ALIASES:
            for norm in ALLERGEN_ALIASES[tok_clean]:
                if norm not in found:
                    found.append(norm)
        else:
            # Stop once we hit a non-allergen clause (e.g. "order biryani") unless we haven't matched anything yet
            if found:
                break
            words = tok_clean.split()
            matched_prefix = False
            for n in (2, 1):
                if len(words) >= n:
                    cand = " ".join(words[:n])
                    if cand in ALLERGEN_ALIASES:
                        for norm in ALLERGEN_ALIASES[cand]:
                            if norm not in found:
                                found.append(norm)
                        matched_prefix = True
                        break
            if not matched_prefix:
                break
    return found


def extract_chat_constraints(text: str | None) -> dict[str, Any]:
    """Deterministically parse diet, allergen lists, total budget, per-item price, and ETA constraints from chat."""
    if not text:
        return {
            "diet": None,
            "allergens": [],
            "max_total": None,
            "max_item_price": None,
            "max_eta_minutes": None,
        }

    # Strip thousands-separator commas inside numbers ("₹2,000" -> "₹2000", "budget 1,500" -> "budget 1500")
    raw = re.sub(r"(\d),(\d{3})\b", r"\1\2", text.strip())
    raw = re.sub(r"(\d),(\d{3})\b", r"\1\2", raw)
    diet: str | None = None
    is_vegan = bool(_CHAT_VEGAN_RE.search(raw))
    if _CHAT_DIET_JAIN_RE.search(raw):
        diet = "jain"
    elif _CHAT_DIET_VEG_RE.search(raw) or is_vegan:
        diet = "veg"
    elif _CHAT_DIET_EGG_RE.search(raw):
        diet = "eggetarian"

    # Collect allergens explicitly declared safe/cleared in this message (e.g. "peanuts are fine")
    # so we don't mistakenly treat them as restrictions (never relaxes stored profile allergens).
    cleared_allergens: set[str] = set()
    for m in _CLEARANCE_AFTER_ALLERGEN_RE.finditer(raw):
        for norm in ALLERGEN_ALIASES.get(m.group(1).strip().lower(), ()):
            cleared_allergens.add(norm)

    found_allergens: list[str] = []
    seen: set[str] = set()

    def _add(norms: Iterable[str]) -> None:
        for norm in norms:
            if norm in cleared_allergens:
                continue
            if norm not in seen:
                seen.add(norm)
                found_allergens.append(norm)

    # Scan EVERY clause independently so earlier triggers ("no peanuts please, and ..." or "no onion, I'm allergic to dairy")
    # never swallow later allergies in the same sentence (S1).
    clauses = re.split(r"(?:[.!?;]+|,\s*(?=(?:and\s+|but\s+)?(?:i(?:'m|\s+am|\s+can'?t|\s+cannot|\s+don'?t|\s+do\s+not)\b|no[ \t]+|without\b|avoid\b|skip\b|don'?t\b|do\s+not\b|allergic\b|intoleran|also\b|plus\b|mujhe\b)))", raw, flags=re.IGNORECASE)
    for clause in clauses:
        cl = clause.strip()
        if not cl:
            continue
        # Run trigger matching inside each clause, plus direct tail scanning after comma/and
        for match in _CHAT_ALLERGEN_LIST_TRIGGERS.finditer(cl):
            _add(_extract_allergens_from_list_phrase(match.group(1)))
        for match in _CHAT_REVERSE_ALLERGY_RE.finditer(cl):
            tail = match.group(1).strip()
            # Scan from the last allergen phrase right before "se allergy" / "makes me sick" / "nahi chahiye"
            tail_words = re.split(r",\s*", tail)
            for seg in reversed(tail_words):
                got = _extract_allergens_from_list_phrase(seg)
                if got:
                    _add(got)
                    break
        for match in _CHAT_INTOLERANCE_RE.finditer(cl):
            _add(ALLERGEN_ALIASES.get(match.group(1).strip().lower(), ()))
        for match in _CHAT_FREE_PATTERN.finditer(cl):
            _add(ALLERGEN_ALIASES.get(match.group(1).strip().lower(), ()))
        for match in _CHAT_NOUN_ALLERGY_PATTERN.finditer(cl):
            _add(ALLERGEN_ALIASES.get(match.group(1).strip().lower(), ()))

    # Sentence-level sweep: whenever a sentence mentions an allergy or avoidance (excluding negated "no allergies"),
    # capture every known allergen in that sentence (over-blocking is acceptable).
    sweep_raw = _NO_ALLERGY_RE.sub(" ", raw)
    for sentence in re.split(r"[.!?;]+", sweep_raw):
        sent = sentence.strip()
        if not sent:
            continue
        if _SENTENCE_STRONG_ALLERGY_OR_AVOID_RE.search(sent) or _NO_ALLERGEN_START_RE.search(sent):
            for match in _ALLERGEN_ANY_RE.finditer(sent):
                _add(ALLERGEN_ALIASES.get(match.group(1).strip().lower(), ()))

    if re.search(r"\beggless\b", raw, re.IGNORECASE):
        _add(("egg",))
    if re.search(r"\b(?:celiac|coeliac)\b", raw, re.IGNORECASE):
        _add(("gluten",))
    if is_vegan:
        _add(("dairy", "egg"))

    # Extract per-item cap first ("under 600 each") and blank it before matching cart total budget
    max_item_price: int | None = None
    total_scan_text = raw
    for pat in _CHAT_MAX_ITEM_PRICE_PATTERNS:
        m = pat.search(raw)
        if m:
            val = int(m.group(1))
            if 20 <= val <= 50000:
                max_item_price = val
                total_scan_text = raw[: m.start()] + " " + raw[m.end() :]
                break

    max_total: int | None = None
    for pat in _CHAT_MAX_TOTAL_PATTERNS:
        m = pat.search(total_scan_text)
        if m:
            val = int(m.group(1))
            if 50 <= val <= 50000:
                max_total = val
                break

    max_eta: int | None = None
    for pat, mins in _CHAT_MAX_ETA_PATTERNS:
        if pat.search(raw):
            max_eta = mins
            break
    if max_eta is None:
        for pat in _CHAT_MAX_ETA_NUMERIC:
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
        "max_item_price": max_item_price,
        "max_eta_minutes": max_eta,
    }


_ALLERGY_MENTION_RE = re.compile(
    r"\b(?:allerg(?:y|ic|ies)|intoleran(?:t|ce)|can'?t\s+have|cannot\s+have|makes?\s+me\s+sick"
    r"|(?:could|can|might|will|would)\s+(?:kill|harm|hurt)\s+me|(?:can'?t|cannot)\s+(?:handle|stomach|digest|deal\s+with)"
    r"|hives|rash(?:es)?|reaction|celiac|coeliac|se\s+(?:problem|dikkat|pareshani)|nahi\s+chahiye"
    rf"|nothing\s+with|hold\s+(?:the\s+)?(?:{_ALLERGEN_KEY_GROUP})|vegan)\b",
    re.IGNORECASE,
)


def _extract_unknown_allergen_tokens(phrase: str, *, allow_preferences: bool = False) -> tuple[list[str], bool]:
    """Return (unknown_terms, saw_known_allergen) from an allergy/avoidance list phrase."""
    stop_match = _LIST_STOP_CLAUSE_RE.search(phrase)
    trimmed = phrase[: stop_match.start()] if stop_match else phrase
    unknown: list[str] = []
    saw_known = False
    for seg in _LIST_CONNECTOR_SPLIT_RE.split(trimmed.lower()):
        cleaned = re.sub(r"[^a-z\s-]", " ", seg)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned:
            continue
        if cleaned in ALLERGEN_ALIASES:
            saw_known = True
            continue
        # Remove leading/trailing stopwords while preserving multi-word unknown allergens like "pine nut"
        words = [w for w in cleaned.split() if w not in _ALLERGY_STOPWORDS]
        if not words:
            continue
        # Check if any remaining single word or bigram is a known allergen alias
        remaining: list[str] = []
        i = 0
        while i < len(words):
            matched = False
            for n in (2, 1):
                if i + n <= len(words):
                    cand = " ".join(words[i : i + n])
                    if cand in ALLERGEN_ALIASES:
                        saw_known = True
                        i += n
                        matched = True
                        break
            if not matched:
                remaining.append(words[i])
                i += 1
        if remaining:
            term = " ".join(remaining[:2]).strip()
            if term and (allow_preferences or term not in _NON_ALLERGEN_PREFERENCES):
                if term not in unknown:
                    unknown.append(term)
    return unknown, saw_known


_META_ALLERGY_QUESTION_RE = re.compile(
    r"^\s*(?:what|which|how|do\s+you|can\s+you)\b[^.!?]*\ballerg(?:y|ies|ens?)\b[^.!?]*"
    r"(?:info|information|filter|filters|track|tracked|support|supported|check|data|work|list|options|settings|policy|have|cover)\b[^.!?]*\??\s*$",
    re.IGNORECASE,
)


def find_unresolved_allergens(text: str | None) -> list[str]:
    """Detect unsupported/untracked allergens mentioned in allergy or mixed-avoidance phrases (e.g. 'sesame and peanuts')."""
    if not text:
        return []
    if _META_ALLERGY_QUESTION_RE.match(text.strip()):
        return []
    raw = _NO_ALLERGY_RE.sub(" ", text.strip())
    raw = re.sub(r"(\d),(\d{3})\b", r"\1\2", raw)
    cleared: set[str] = set()
    for m in _CLEARANCE_AFTER_ALLERGEN_RE.finditer(raw):
        cleared.add(m.group(1).strip().lower())

    found: list[str] = []

    def _record(terms: Iterable[str]) -> None:
        for t in terms:
            if t in cleared or t in _NON_ALLERGEN_PREFERENCES and not _has_explicit_allergy_for(raw, t):
                continue
            if t not in found:
                found.append(t)

    def _has_explicit_allergy_for(src: str, tok: str) -> bool:
        return bool(
            re.search(rf"\b(?:allerg(?:y|ic)\s+to|intoleran(?:t|ce)\s+to|hives\s+from|rash(?:es)?\s+from)\b[^.!?;]*\b{re.escape(tok)}\b", src, re.IGNORECASE)
            or re.search(rf"\b{re.escape(tok)}\s+(?:allerg(?:y|ic)|intoleran(?:t|ce)|sensitiv(?:e|ity))\b", src, re.IGNORECASE)
        )

    for sentence in re.split(r"[.!?;]+", raw):
        sent = sentence.strip()
        if not sent:
            continue
        for m in _EXPLICIT_ALLERGY_LIST_RE.finditer(sent):
            unk, _ = _extract_unknown_allergen_tokens(m.group(1), allow_preferences=True)
            for t in unk:
                if t not in cleared and t not in found:
                    found.append(t)
        # Check prefix patterns inside each comma-free clause first, PLUS whole sentence
        # when the sentence is a multi-allergen noun list like "peanuts, soy and sesame allergy"
        # (never crossing into a "..., I am allergic" clause!).
        for m in _EXPLICIT_ALLERGY_PREFIX_RE.finditer(sent):
            pref = m.group(1).strip()
            if re.search(r"\b(?:i\s+am|i'm|i\s+have)\b", pref, re.IGNORECASE):
                continue
            unk, _ = _extract_unknown_allergen_tokens(pref, allow_preferences=True)
            for t in unk:
                if t not in cleared and t not in found:
                    found.append(t)
        multi_noun = re.search(
            r"^([^.!?;—–]+?)[ \t]+(?:allerg(?:y|ies)|intolerance|sensitivity)\b",
            sent,
            re.IGNORECASE,
        )
        if multi_noun and "," in multi_noun.group(1) and not re.search(r"\b(?:i\s+am|i'm|i\s+have|please|order|food|chinese|indian|italian|thai)\b", multi_noun.group(1), re.IGNORECASE):
            unk, _ = _extract_unknown_allergen_tokens(multi_noun.group(1), allow_preferences=True)
            for t in unk:
                if t not in cleared and t not in found:
                    found.append(t)
        for m in _CASUAL_AVOID_LIST_RE.finditer(sent):
            seg_text = m.group(1).split(",")[0].strip()
            unk, saw_known = _extract_unknown_allergen_tokens(seg_text, allow_preferences=False)
            # In casual "no <list>" / "avoid <list>", flag unknown ingredients when mixed with a known allergen
            # (e.g. "no sesame and peanuts") while leaving dining prefs ("no onion, I'm allergic to dairy") alone.
            if unk and saw_known:
                _record(unk)
    return found


def resolve_unresolved_allergies(text: str | None, pending_terms: Iterable[str]) -> tuple[bool, list[str]]:
    """Return (changed, remaining_terms).

    Clears an unresolved-allergy flag ONLY when the reply:
    - explicitly says there is no allergy (matching _NO_ALLERGY_RE, which excludes 'except ...'),
    - says bare 'none' when there are no specific named pending terms, OR
    - explicitly names the flagged term(s) alongside a skip/ignore/proceed cue (e.g. 'skip sesame and proceed').
    Generic replies like 'skip the onion', 'understood', 'never mind', or 'yes' NEVER clear it.
    """
    terms = [t for t in pending_terms if t]
    if not text:
        return False, terms
    stripped = text.strip()
    if _NO_ALLERGY_RE.search(stripped):
        return True, []
    if not terms:
        if re.fullmatch(r"none[.!]*", stripped, re.IGNORECASE):
            return True, []
        return False, []
    remaining: list[str] = []
    changed = False
    for term in terms:
        pat_before = rf"\b(?:skip|ignore|proceed\s+without|continue\s+without|go\s+ahead\s+without|without\s+filtering|without|drop|forget)\b[^.!?;]*\b{re.escape(term)}\b"
        pat_after = rf"\b{re.escape(term)}\b[^.!?;]*\b(?:is\s+fine|is\s+ok|is\s+okay|not\s+an?\s+allergy|skip|ignore|proceed|go\s+ahead|anyway)\b"
        if re.search(pat_before, stripped, re.IGNORECASE) or re.search(pat_after, stripped, re.IGNORECASE):
            changed = True
        else:
            remaining.append(term)
    return changed, remaining


def is_allergy_clarification_ack(text: str | None, pending_terms: Iterable[str] | None = None) -> bool:
    """True only when user explicitly clears every pending term by name or states there is no allergy."""
    changed, remaining = resolve_unresolved_allergies(text, pending_terms or ())
    return changed and not remaining


def has_unparsed_allergy_mention(text: str | None, parsed: dict[str, Any]) -> bool:
    """Backstop (S1/Item 2): True when any allergen couldn't be mapped — including mixed phrases like 'sesame and peanuts'."""
    if not text:
        return False
    if _META_ALLERGY_QUESTION_RE.match(text.strip()):
        return False
    text = _NO_ALLERGY_RE.sub(" ", text)
    if find_unresolved_allergens(text):
        return True
    if not _ALLERGY_MENTION_RE.search(text):
        return False
    return len(parsed.get("allergens") or []) == 0 and parsed.get("diet") is None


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
