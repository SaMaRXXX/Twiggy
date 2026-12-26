"""Idempotent dataset seeder for Twiggy Genie (120 restaurants, 3,000 dishes)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from backend.config import DATASET_DIR
from backend.db import Base, engine, session_scope
from backend.models import Dish, Restaurant

logger = logging.getLogger(__name__)


def seed_database(db: Session, dataset_dir: Path = DATASET_DIR) -> dict[str, int]:
    """Seed restaurants and dishes from JSON files if not already populated."""
    existing_restaurants = db.scalar(select(func.count()).select_from(Restaurant)) or 0
    existing_dishes = db.scalar(select(func.count()).select_from(Dish)) or 0

    if existing_restaurants >= 120 and existing_dishes >= 3000:
        return {"restaurants": existing_restaurants, "dishes": existing_dishes, "seeded": 0}

    restaurants_path = dataset_dir / "restaurants.json"
    dishes_path = dataset_dir / "dishes.json"
    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(f"Dataset JSON files not found in {dataset_dir}")

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    if existing_restaurants < len(restaurants_data):
        existing_ids = set(db.scalars(select(Restaurant.id)).all())
        new_restaurants = [
            Restaurant(
                id=r["id"],
                name=r["name"],
                city=r["city"],
                cuisine=r["cuisine"],
                description=r["description"],
                lat=float(r["lat"]),
                lng=float(r["lng"]),
                rating=float(r["rating"]),
                open_hours=r["open_hours"],
                is_open=bool(r["is_open"]),
                price_band=int(r["price_band"]),
            )
            for r in restaurants_data
            if r["id"] not in existing_ids
        ]
        db.add_all(new_restaurants)
        db.flush()

    if existing_dishes < len(dishes_data):
        existing_dish_ids = set(db.scalars(select(Dish.id)).all())
        new_dishes = [
            Dish(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                veg_type=d["veg_type"],
                jain_friendly=bool(d["jain_friendly"]),
                spice_level=int(d["spice_level"]),
                allergens=[str(a).strip().lower() for a in d.get("allergens", [])],
                price=int(d["price"]),
                prep_minutes=int(d["prep_minutes"]),
                rating=float(d["rating"]),
            )
            for d in dishes_data
            if d["id"] not in existing_dish_ids
        ]
        db.add_all(new_dishes)
        db.flush()

    total_r = db.scalar(select(func.count()).select_from(Restaurant)) or 0
    total_d = db.scalar(select(func.count()).select_from(Dish)) or 0
    logger.info("Seeded database: %s restaurants, %s dishes", total_r, total_d)
    return {"restaurants": total_r, "dishes": total_d, "seeded": 1}


def _migrate_existing_columns() -> None:
    """Safely add newly introduced columns when upgrading an existing SQLite/Postgres DB."""
    insp = inspect(engine)
    bool_default = "FALSE" if engine.dialect.name == "postgresql" else "0"
    json_type = "JSONB" if engine.dialect.name == "postgresql" else "JSON"
    ts_type = "TIMESTAMP WITH TIME ZONE" if engine.dialect.name == "postgresql" else "DATETIME"
    tables = set(insp.get_table_names())

    migrations: dict[str, dict[str, str]] = {
        "order_confirmations": {
            "high_value_approved": f"ALTER TABLE order_confirmations ADD COLUMN high_value_approved BOOLEAN DEFAULT {bool_default}",
            "high_value_confirmation_id": "ALTER TABLE order_confirmations ADD COLUMN high_value_confirmation_id VARCHAR(96)",
            "budget_override_approved": f"ALTER TABLE order_confirmations ADD COLUMN budget_override_approved BOOLEAN DEFAULT {bool_default}",
            "budget_override_id": "ALTER TABLE order_confirmations ADD COLUMN budget_override_id VARCHAR(96)",
        },
        "group_cart_sessions": {
            "expires_at": f"ALTER TABLE group_cart_sessions ADD COLUMN expires_at {ts_type}",
        },
        "chat_sessions": {
            "pending_cart_hash": "ALTER TABLE chat_sessions ADD COLUMN pending_cart_hash VARCHAR(64)",
            "session_diet": "ALTER TABLE chat_sessions ADD COLUMN session_diet VARCHAR(32)",
            "session_allergens": f"ALTER TABLE chat_sessions ADD COLUMN session_allergens {json_type} DEFAULT '[]'",
            "session_max_total": "ALTER TABLE chat_sessions ADD COLUMN session_max_total INTEGER",
            "session_max_item_price": "ALTER TABLE chat_sessions ADD COLUMN session_max_item_price INTEGER",
            "session_max_eta_minutes": "ALTER TABLE chat_sessions ADD COLUMN session_max_eta_minutes INTEGER",
            "unresolved_allergy_pending": f"ALTER TABLE chat_sessions ADD COLUMN unresolved_allergy_pending BOOLEAN DEFAULT {bool_default}",
            "unresolved_allergy_terms": f"ALTER TABLE chat_sessions ADD COLUMN unresolved_allergy_terms {json_type} DEFAULT '[]'",
        },
    }
    with engine.begin() as conn:
        for table_name, cols in migrations.items():
            if table_name not in tables:
                continue
            existing_cols = {col["name"] for col in insp.get_columns(table_name)}
            for col_name, ddl in cols.items():
                if col_name not in existing_cols:
                    conn.execute(text(ddl))


def init_db_and_seed(dataset_dir: Path = DATASET_DIR) -> dict[str, int]:
    """Create all database tables and seed dataset idempotently."""
    Base.metadata.create_all(bind=engine)
    _migrate_existing_columns()
    with session_scope() as db:
        return seed_database(db, dataset_dir=dataset_dir)
