"""Read-only integrity check of the real database."""
from src.database.db import connect
from src.scraper.progress import snapshot


def run(cfg):
    target = cfg["project"]["target_article_count"]
    minw = cfg["validation"]["min_word_count"]
    with connect() as conn:
        q = lambda sql, p=(): conn.execute(sql, p).fetchone()[0]
        counted = snapshot(conn, cfg)["counted"]
        checks = {
            "success rows missing title": q("SELECT count(*) FROM articles WHERE extraction_status='success' AND (title IS NULL OR title='')"),
            "success rows missing content": q("SELECT count(*) FROM articles WHERE extraction_status='success' AND (content IS NULL OR content='')"),
            f"success rows under {minw} words": q("SELECT count(*) FROM articles WHERE extraction_status='success' AND word_count < %s", (minw,)),
            "success rows missing url/domain/hash": q("SELECT count(*) FROM articles WHERE extraction_status='success' AND (original_url IS NULL OR domain IS NULL OR url_hash IS NULL OR content_hash IS NULL)"),
            "success rows missing scraped_at/method/http": q("SELECT count(*) FROM articles WHERE extraction_status='success' AND (scraped_at IS NULL OR extraction_method IS NULL OR http_status IS NULL)"),
            "repeated url_hash in articles (must be 0)": q("SELECT count(*) FROM (SELECT url_hash FROM articles GROUP BY 1 HAVING count(*)>1) t"),
            "unique rows sharing a content_hash (must be 0)": q("SELECT count(*) FROM (SELECT content_hash FROM articles WHERE extraction_status='success' AND duplicate_status='unique' GROUP BY 1 HAVING count(*)>1) t"),
            "URLs stuck in processing": q("SELECT count(*) FROM rss_entries WHERE queue_status='processing'"),
            "articles pointing to a missing rss entry": q("SELECT count(*) FROM articles a LEFT JOIN rss_entries r ON r.entry_id=a.entry_id WHERE r.entry_id IS NULL"),
        }
        print("=== VERIFY (values come from the database) ===")
        for k, v in checks.items():
            print(f"{'OK   ' if v == 0 else 'CHECK'}  {k}: {v}")
        print(f"\nCounted successful articles: {counted:,} of target {target:,}")
        print("TARGET REACHED" if counted >= target else f"TARGET NOT REACHED. Shortfall: {target - counted:,}")