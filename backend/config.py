"""Configuration and constants for Twiggy Genie."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATASET_DIR = ROOT_DIR / "twiggy_genie_v1"

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(ROOT_DIR / 'twiggy.db').as_posix()}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

DEFAULT_JWT_SECRET = "dev-twiggy-genie-secret-change-in-prod"
JWT_SECRET = os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)
IS_PRODUCTION = os.getenv("ENV", "").strip().lower() == "production" or os.getenv("RENDER", "").strip().lower() == "true"
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "72"))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

ORDER_STAGE_SECONDS = int(os.getenv("ORDER_STAGE_SECONDS", "12"))
CONFIRMATION_TTL_SECONDS = int(os.getenv("CONFIRMATION_TTL_SECONDS", "300"))
GROUP_LINK_TTL_HOURS = int(os.getenv("GROUP_LINK_TTL_HOURS", "4"))
GROUP_MAX_TOTAL_ITEMS = int(os.getenv("GROUP_MAX_TOTAL_ITEMS", "20"))
GLOBAL_DAILY_CHAT_CAP = int(os.getenv("GLOBAL_DAILY_CHAT_CAP", "500"))
HIGH_VALUE_THRESHOLD_INR = 2000

CITY_CENTROIDS: dict[str, tuple[float, float, str]] = {
    "Bengaluru": (12.96801, 77.58710, "MG Road, Bengaluru"),
    "Mumbai": (19.05897, 72.87822, "Bandra West, Mumbai"),
    "Delhi": (28.62248, 77.21457, "Connaught Place, New Delhi"),
    "Hyderabad": (17.38923, 78.48036, "Banjara Hills, Hyderabad"),
    "Pune": (18.51159, 73.87447, "Koregaon Park, Pune"),
    "Chennai": (13.06893, 80.27467, "T. Nagar, Chennai"),
}

# Approximate coordinates for major localities so address changes affect delivery ETA (S3).
LOCALITY_COORDS: dict[str, dict[str, tuple[float, float]]] = {
    "Bengaluru": {
        "whitefield": (12.9698, 77.7500),
        "electronic city": (12.8452, 77.6602),
        "indiranagar": (12.9784, 77.6408),
        "koramangala": (12.9352, 77.6245),
        "hsr": (12.9121, 77.6446),
        "jayanagar": (12.9250, 77.5938),
        "hebbal": (13.0358, 77.5970),
        "yelahanka": (13.1007, 77.5963),
        "mg road": (12.9756, 77.6066),
        "marathahalli": (12.9591, 77.6974),
        "jp nagar": (12.9063, 77.5857),
    },
    "Mumbai": {
        "bandra": (19.0596, 72.8295),
        "andheri": (19.1136, 72.8697),
        "powai": (19.1176, 72.9060),
        "colaba": (18.9067, 72.8147),
        "dadar": (19.0178, 72.8478),
        "thane": (19.2183, 72.9781),
        "borivali": (19.2307, 72.8567),
        "lower parel": (18.9986, 72.8300),
        "juhu": (19.1075, 72.8263),
        "malad": (19.1874, 72.8484),
    },
    "Delhi": {
        "connaught place": (28.6315, 77.2167),
        "dwarka": (28.5921, 77.0460),
        "rohini": (28.7495, 77.0565),
        "saket": (28.5245, 77.2066),
        "karol bagh": (28.6519, 77.1909),
        "lajpat nagar": (28.5677, 77.2433),
        "hauz khas": (28.5494, 77.2001),
        "vasant kunj": (28.5293, 77.1536),
        "noida": (28.5355, 77.3910),
        "gurgaon": (28.4595, 77.0266),
        "gurugram": (28.4595, 77.0266),
    },
    "Hyderabad": {
        "banjara hills": (17.4126, 78.4482),
        "jubilee hills": (17.4319, 78.4073),
        "gachibowli": (17.4401, 78.3489),
        "madhapur": (17.4483, 78.3915),
        "hitec city": (17.4435, 78.3772),
        "kukatpally": (17.4849, 78.4138),
        "secunderabad": (17.4399, 78.4983),
        "kondapur": (17.4698, 78.3578),
    },
    "Pune": {
        "koregaon park": (18.5362, 73.8940),
        "hinjewadi": (18.5913, 73.7389),
        "wakad": (18.5987, 73.7615),
        "baner": (18.5590, 73.7868),
        "kothrud": (18.5074, 73.8077),
        "viman nagar": (18.5679, 73.9143),
        "hadapsar": (18.5089, 73.9260),
        "aundh": (18.5580, 73.8075),
        "magarpatta": (18.5158, 73.9272),
    },
    "Chennai": {
        "t. nagar": (13.0418, 80.2341),
        "t nagar": (13.0418, 80.2341),
        "adyar": (13.0012, 80.2565),
        "velachery": (12.9815, 80.2180),
        "anna nagar": (13.0850, 80.2101),
        "tambaram": (12.9249, 80.1000),
        "omr": (12.9010, 80.2279),
        "mylapore": (13.0339, 80.2619),
        "guindy": (13.0067, 80.2206),
    },
}


def resolve_address_coords(
    city: str,
    address: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> tuple[float, float]:
    """Resolve coordinates from explicit lat/lng, locality match in address, or city centroid."""
    if lat is not None and lng is not None:
        return round(float(lat), 5), round(float(lng), 5)
    if address:
        addr_low = address.strip().lower()
        for loc, coords in LOCALITY_COORDS.get(city, {}).items():
            if loc in addr_low:
                return coords
    c_lat, c_lng, _ = CITY_CENTROIDS.get(city, CITY_CENTROIDS["Bengaluru"])
    return c_lat, c_lng
