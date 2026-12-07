"""Saves every scraped result to PostgreSQL immediately, with duplicate detection."""
import time

import psycopg

from src.common.config import get_db_settings, load_config
from src.common.helpers import collection_settings
from src.deduplication.hashing import content_hash
from src.deduplication.simhash import blocks as sh_blocks
from src.deduplication.simhash import from_signed, hamming, simhash64, to_signed

INSERT_ARTICLE = """
INSERT INTO articles (entry_id, title, content, author, description, source_name, domain, original_url,
    canonical_url, published_at, scraped_at, word_count, extraction_status, extraction_method, http_status,
    url_hash, content_hash, simhash, sh_b0, sh_b1, sh_b2, sh_b3, rss_feed_url, rss_discovered_at,
    attempt_count, error_message, duplicate_status, duplicate_of, similarity, fetch_seconds,
    validation_notes, batch_id)
VALUES (%(entry_id)s, %(title)s, %(content)s, %(author)s, %(description)s, %(source_name)s, %(domain)s,
    %(original_url)s, %(canonical_url)s, %(published_at)s, now(), %(word_count)s, %(extraction_status)s,
    %(extraction_method)s, %(http_status)s, %(url_hash)s, %(content_hash)s, %(simhash)s, %(b0)s, %(b1)s,
    %(b2)s, %(b3)s, %(feed_url)s, %(discovered_at)s, %(attempt_count)s, %(error_message)s,
    %(duplicate_status)s, %(duplicate_of)s, %(similarity)s, %(fetch_seconds)s, %(notes)s, %(batch_id)s)
ON CONFLICT (url_hash) DO NOTHING
RETURNING article_id
"""


class PostgresPipeline:
    def open_spider(self, spider=None):
        cfg = load_config()
        dd = cfg.get("deduplication", {})
        self.dd_on = bool(dd.get("enabled", True))
        self.thr = min(int(dd.get("simhash_hamming_threshold", 3)), 3)   # 4-block index is exact up to 3
        coll = collection_settings(cfg)
        self.maxa = int(coll["max_batch_attempts"])
        self.retry_base = int(coll["retry_base_minutes"])
        self.conn = None
        self._connect()

    def close_spider(self, spider=None):
        if self.conn is not None:
            self.conn.close()

    def _connect(self):
        self.conn = psycopg.connect(**get_db_settings(), autocommit=True, connect_timeout=10)

    def process_item(self, item, spider=None):
        for attempt in range(5):
            try:
                if self.conn is None or self.conn.closed:
                    self._connect()
                if item["kind"] == "article":
                    self._store_article(item)
                else:
                    self._store_failure(item)
                return item
            except psycopg.OperationalError:
                time.sleep(5 * (attempt + 1))
                try:
                    self._connect()
                except Exception:
                    pass
        # Could not save. The URL stays 'processing' and is reset on the next start.
        return item

    def _store_article(self, it):
        e, c = it["entry"], self.conn
        dup_status, dup_of, sim = "unique", None, None
        ch = sh = None
        bl = (None, None, None, None)
        if it["extraction_status"] == "success":
            ch = content_hash(it["content"])
            sh = simhash64(it["content"])
            bl = sh_blocks(sh)
        with c.transaction():
            if ch:
                row = c.execute("SELECT article_id FROM articles WHERE content_hash=%s AND "
                                "extraction_status='success' ORDER BY article_id LIMIT 1", (ch,)).fetchone()
                if row:
                    dup_status, dup_of, sim = "exact_duplicate", row[0], 1.0
                elif self.dd_on:
                    cands = c.execute("SELECT article_id, simhash FROM articles WHERE extraction_status='success' "
                                      "AND duplicate_status='unique' AND (sh_b0=%s OR sh_b1=%s OR sh_b2=%s "
                                      "OR sh_b3=%s)", bl).fetchall()
                    best = None
                    for aid, s in cands:
                        dist = hamming(sh, from_signed(s))
                        if dist <= self.thr and (best is None or (dist, aid) < best):
                            best = (dist, aid)
                    if best:
                        dup_status, dup_of, sim = "near_duplicate", best[1], round(1 - best[0] / 64, 4)
            params = {
                "entry_id": e["entry_id"], "title": it["title"], "content": it["content"],
                "author": it["author"], "description": it["description"], "source_name": it["source_name"],
                "domain": e["domain"], "original_url": e["entry_link"], "canonical_url": it["canonical_url"],
                "published_at": it["published_at"], "word_count": it["word_count"],
                "extraction_status": it["extraction_status"], "extraction_method": it["extraction_method"],
                "http_status": it["http_status"], "url_hash": e["url_hash"], "content_hash": ch,
                "simhash": to_signed(sh) if sh is not None else None,
                "b0": bl[0], "b1": bl[1], "b2": bl[2], "b3": bl[3],
                "feed_url": e["feed_url"], "discovered_at": e["discovered_at"],
                "attempt_count": e["attempt_count"],
                "error_message": it["notes"] if it["extraction_status"] != "success" else None,
                "duplicate_status": dup_status, "duplicate_of": dup_of, "similarity": sim,
                "fetch_seconds": it["fetch_seconds"], "notes": it["notes"], "batch_id": it["batch_id"],
            }
            row = c.execute(INSERT_ARTICLE, params).fetchone()
            if row is None:   # same normalized URL already stored
                c.execute("UPDATE rss_entries SET queue_status='excluded', last_error='url_duplicate: already stored', "
                          "updated_at=now() WHERE entry_id=%s", (e["entry_id"],))
                return
            if dup_of is not None:
                c.execute("INSERT INTO duplicate_groups (kind, original_article_id, duplicate_article_id, similarity) "
                          "VALUES (%s,%s,%s,%s) ON CONFLICT (duplicate_article_id) DO NOTHING",
                          ("exact" if dup_status == "exact_duplicate" else "near", dup_of, row[0], sim))
            c.execute("UPDATE rss_entries SET queue_status=%s, last_http_status=%s, last_error=%s, updated_at=now() "
                      "WHERE entry_id=%s",
                      ("success" if it["extraction_status"] == "success" else "incomplete",
                       it["http_status"], it["notes"], e["entry_id"]))

    def _store_failure(self, it):
        e, c = it["entry"], self.conn
        with c.transaction():
            row = c.execute(
                "UPDATE rss_entries SET "
                "queue_status = CASE WHEN %(st)s::text = 'retryable' AND attempt_count >= %(maxa)s::int "
                "THEN 'failed' ELSE %(st)s::text END, "
                "next_retry_at = CASE WHEN %(st)s::text = 'retryable' THEN now() + make_interval(mins => "
                "LEAST(%(m)s::int * (1 << LEAST(attempt_count - 1, 6)), 1440)) END, "
                "last_http_status = %(http)s, last_error = %(err)s, updated_at = now() "
                "WHERE entry_id = %(id)s RETURNING queue_status, attempt_count",
                {"st": it["queue_status"], "maxa": self.maxa, "m": it["retry_minutes"] or self.retry_base,
                 "http": it["http_status"], "err": it["error"], "id": e["entry_id"]}).fetchone()
            final_status, attempts = (row[0], row[1]) if row else (it["queue_status"], e["attempt_count"])
            c.execute("INSERT INTO failed_articles (entry_id, url, domain, http_status, error_message, attempt_no, "
                      "resulting_status, batch_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                      (e["entry_id"], e["entry_link"], e["domain"], it["http_status"], it["error"],
                       attempts, final_status, it["batch_id"]))