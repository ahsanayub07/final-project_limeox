"""Live numbers straight from the database."""
from src.common.helpers import collection_settings
from src.scraper.queue import ELIGIBLE

KEYS = ["counted", "exact_dups", "near_dups", "incomplete", "pending", "processing",
        "failed", "retryable", "excluded"]


def counted_clause(cfg) -> str:
    near = cfg.get("deduplication", {}).get("near_duplicates_count_toward_target", True)
    statuses = "('unique','near_duplicate')" if near else "('unique')"
    return f"extraction_status = 'success' AND duplicate_status IN {statuses}"


def snapshot(conn, cfg) -> dict:
    coll = collection_settings(cfg)
    sql = f"""SELECT
      (SELECT count(*) FROM articles WHERE {counted_clause(cfg)}),
      (SELECT count(*) FROM articles WHERE duplicate_status = 'exact_duplicate'),
      (SELECT count(*) FROM articles WHERE duplicate_status = 'near_duplicate'),
      (SELECT count(*) FROM articles WHERE extraction_status = 'incomplete'),
      (SELECT count(*) FROM rss_entries WHERE {ELIGIBLE}),
      (SELECT count(*) FROM rss_entries WHERE queue_status = 'processing'),
      (SELECT count(*) FROM rss_entries WHERE queue_status = 'failed'),
      (SELECT count(*) FROM rss_entries WHERE queue_status = 'retryable'),
      (SELECT count(*) FROM rss_entries WHERE queue_status = 'excluded')"""
    row = conn.execute(sql, {"maxa": coll["max_batch_attempts"]}).fetchone()
    return dict(zip(KEYS, row))


def print_status(cfg):
    from src.database.db import connect
    with connect() as conn:
        s = snapshot(conn, cfg)
        target = cfg["project"]["target_article_count"]
        print(f"Target:                      {target:,}")
        print(f"Counted successful articles: {s['counted']:,}")
        print(f"Pending (ready now):         {s['pending']:,}")
        print(f"Processing:                  {s['processing']:,}")
        print(f"Retryable (waiting):         {s['retryable']:,}")
        print(f"Failed:                      {s['failed']:,}")
        print(f"Incomplete articles:         {s['incomplete']:,}")
        print(f"Exact duplicates:            {s['exact_dups']:,}")
        print(f"Near duplicates:             {s['near_dups']:,}")
        print(f"Excluded:                    {s['excluded']:,}")
        print(f"Batches run:                 {conn.execute('SELECT count(*) FROM scraping_batches').fetchone()[0]}")