"""Small helpers for talking to PostgreSQL."""
import psycopg

from src.common.config import ROOT, get_db_settings


def connect():
    return psycopg.connect(**get_db_settings(), connect_timeout=5)


def run_sql_file(relative_path: str) -> None:
    sql = (ROOT / relative_path).read_text(encoding="utf-8")
    with connect() as conn:      # commits automatically when the block ends without error
        conn.execute(sql)