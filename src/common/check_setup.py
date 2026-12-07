"""Read-only check that Phase 3 setup works. Creates and changes nothing."""
import importlib
import sys

from src.common.config import get_db_settings, load_config


def main() -> int:
    ok = True
    print(f"Python: {sys.version.split()[0]}")

    print("\nPackages:")
    for mod in ["scrapy", "feedparser", "trafilatura", "bs4", "lxml", "requests",
                "psycopg", "yaml", "dotenv", "pandas", "tldextract", "pytest"]:
        try:
            importlib.import_module(mod)
            print(f"  OK       {mod}")
        except Exception as e:
            ok = False
            print(f"  MISSING  {mod}: {e}")

    print("\nConfig:")
    try:
        cfg = load_config()
        print(f"  OK  target={cfg['project']['target_article_count']}, "
              f"batch={cfg['batch']['size']}, concurrency={cfg['scraper']['global_concurrency']}")
    except Exception as e:
        ok = False
        print(f"  FAILED: {e}")

    print("\nDatabase:")
    try:
        import psycopg
        db = get_db_settings()
        with psycopg.connect(**db, connect_timeout=5) as conn:
            version = conn.execute("SELECT version()").fetchone()[0]
            encoding = conn.execute("SHOW server_encoding").fetchone()[0]
            print(f"  OK  connected as '{db['user']}' to '{db['dbname']}'")
            print(f"      {version[:40]}...")
            print(f"      server_encoding = {encoding}")
            if encoding.upper() != "UTF8":
                print("  WARNING: encoding is not UTF8. Tell me before Phase 9.")
    except Exception as e:
        ok = False
        print(f"  FAILED: {e}")

    print("\nRESULT:", "ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())