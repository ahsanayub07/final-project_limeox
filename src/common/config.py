"""Loads config/config.yaml and database credentials from .env."""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def load_config(path: str = "config/config.yaml") -> dict:
    with open(ROOT / path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_db_settings() -> dict:
    """Returns keyword arguments for psycopg.connect(). Password is read from .env only."""
    load_dotenv(ROOT / ".env")
    settings = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
    }
    missing = [k for k, v in settings.items() if v in (None, "")]
    if missing:
        raise RuntimeError(f"Missing database settings in .env: {missing}")
    return settings