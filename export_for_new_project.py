"""Export the scraped (raw) and preprocessed (cleaned) news data to CSV files for a NEW project.

    python export_for_new_project.py
    python export_for_new_project.py --out C:\\path\\to\\new_project\\data

Read-only: it only SELECTs from PostgreSQL, it never changes a table.
Uses the same .env settings as your other projects (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD).
Run it from a folder that has (or whose parent folder has) your .env file.

Writes, into --out (default: new_project_data):
    raw_articles.csv       <- public.articles          (what the scraper saved)
    cleaned_articles.csv   <- public.articles_cleaned  (after preprocessing, with the quality flag columns)
    DATA_INFO.txt          real row counts and column names
"""
import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

import psycopg2
from dotenv import find_dotenv, load_dotenv

TABLES = [("public.articles", "raw_articles.csv"), ("public.articles_cleaned", "cleaned_articles.csv")]


def connect():
    load_dotenv(find_dotenv(usecwd=True))
    password = os.getenv("DB_PASSWORD")
    if not password or password == "change_me":
        raise SystemExit("DB_PASSWORD is missing. Run this from a folder that has your .env file.")
    conn = psycopg2.connect(host=os.getenv("DB_HOST", "localhost"), port=os.getenv("DB_PORT", "5432"),
                            dbname=os.getenv("DB_NAME", "task3_articles"), user=os.getenv("DB_USER", "task3_user"),
                            password=password, connect_timeout=int(os.getenv("DB_CONNECT_TIMEOUT", "10")))
    conn.set_session(isolation_level="REPEATABLE READ", readonly=True)   # cannot write
    return conn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", default="new_project_data", help="folder to write the files into")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    info = [f"Exported {datetime.now():%Y-%m-%d %H:%M} from PostgreSQL (read-only).", ""]
    with connect() as conn, conn.cursor() as cur:
        for table, filename in TABLES:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            n = cur.fetchone()[0]
            cur.execute(f"SELECT column_name, data_type FROM information_schema.columns "
                        f"WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
                        tuple(table.split(".")))
            cols = cur.fetchall()
            print(f"{table}: {n:,} rows, {len(cols)} columns -> {out / filename}")
            with open(out / filename, "w", encoding="utf-8", newline="") as f:
                cur.copy_expert(f"COPY (SELECT * FROM {table} ORDER BY 1) TO STDOUT WITH (FORMAT csv, HEADER true)", f)
            info += [f"{filename}  <-  {table}: {n:,} rows", *[f"    {c}  ({t})" for c, t in cols], ""]
    (out / "DATA_INFO.txt").write_text("\n".join(info), encoding="utf-8")
    print(f"done. Files are in: {out.resolve()}")


if __name__ == "__main__":
    sys.exit(main())
    