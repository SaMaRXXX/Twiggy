"""Pytest fixtures for isolated DB and seeded dataset testing."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# Point tests at an isolated SQLite DB so dev twiggy.db is never touched
TEST_DB_PATH = Path(__file__).resolve().parent / "test_twiggy.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["ORDER_STAGE_SECONDS"] = "1"
os.environ["CONFIRMATION_TTL_SECONDS"] = "300"


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    from backend.seed import init_db_and_seed

    init_db_and_seed()
    yield
    from backend.db import engine

    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
