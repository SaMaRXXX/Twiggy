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
HIGH_VALUE_THRESHOLD_INR = 2000

CITY_CENTROIDS: dict[str, tuple[float, float, str]] = {
    "Bengaluru": (12.96801, 77.58710, "MG Road, Bengaluru"),
    "Mumbai": (19.05897, 72.87822, "Bandra West, Mumbai"),
    "Delhi": (28.62248, 77.21457, "Connaught Place, New Delhi"),
    "Hyderabad": (17.38923, 78.48036, "Banjara Hills, Hyderabad"),
    "Pune": (18.51159, 73.87447, "Koregaon Park, Pune"),
    "Chennai": (13.06893, 80.27467, "T. Nagar, Chennai"),
}
