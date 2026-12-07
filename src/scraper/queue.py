"""The URL queue lives in PostgreSQL (rss_entries). This module prepares, claims and finalizes work."""
import json

from src.common.helpers import collection_settings
from src.common.urls import domain_of, normalize_url, url_fingerprint
from src.database.db import connect

ELIGIBLE = """(queue_status = 'pending'
   OR (queue_status = 'retryable' AND attempt_count < %(maxa)s
       AND (next_retry_at IS NULL OR next_retry_at <= now())))
 AND url_hash IS NOT NULL
 AND domain NOT IN (SELECT domain FROM domain_pauses WHERE paused_until > now())"""


def log_event(conn, level, event, detail=None):
    conn.execute("INSERT INTO scraping_logs (level, event, detail) VALUES (%s, %s, %s)", (level, event, detail))


def prepare_queue(cfg) -> dict:
    """Fills url_hash/domain, excludes unwanted entries, and links entries to articles already stored."""
    coll = collection_settings(cfg)
    stats = {}
    with connect() as conn:
        rows = conn.execute("SELECT entry_id, entry_link FROM rss_entries "
                            "WHERE url_hash IS NULL AND queue_status = 'pending'").fetchall()
        good, bad = [], []
        for eid, link in rows:
            n = normalize_url(link)
            if n is None:
                bad.append(eid)
            else:
                good.append((url_fingerprint(n), domain_of(n), eid))
        with conn.cursor() as cur:
            if good:
                cur.executemany("UPDATE rss_entries SET url_hash=%s, domain=%s, updated_at=now() "
                                "WHERE entry_id=%s", good)
            if bad:
                cur.execute("UPDATE rss_entries SET queue_status='excluded', last_error='invalid or non-http URL', "
                            "updated_at=now() WHERE entry_id = ANY(%s)", (bad,))
        stats["hashed"], stats["invalid"] = len(good), len(bad)
        stats["excluded_by_domain"] = conn.execute(
            "UPDATE rss_entries SET queue_status='excluded', last_error='domain excluded by config', updated_at=now() "
            "WHERE queue_status IN ('pending','retryable') AND domain = ANY(%s)",
            (list(coll["excluded_domains"]),)).rowcount
        stats["already_stored"] = conn.execute(
            "UPDATE rss_entries r SET queue_status = CASE WHEN a.extraction_status='success' "
            "THEN 'success' ELSE 'incomplete' END, updated_at=now() "
            "FROM articles a WHERE a.url_hash = r.url_hash AND r.queue_status IN ('pending','retryable')").rowcount
        stats["url_duplicates"] = conn.execute(
            "UPDATE rss_entries r SET queue_status='excluded', last_error='url_duplicate of an earlier entry', "
            "updated_at=now() WHERE r.queue_status='pending' AND r.url_hash IS NOT NULL AND EXISTS "
            "(SELECT 1 FROM rss_entries o WHERE o.url_hash = r.url_hash AND o.entry_id < r.entry_id)").rowcount
    return stats


def recover(conn):
    """After a stop or crash: nothing may stay 'processing'. Safe because only one scraper can run."""
    n = conn.execute("UPDATE rss_entries SET queue_status='pending', attempt_count=GREATEST(attempt_count-1,0), "
                     "updated_at=now() WHERE queue_status='processing'").rowcount
    m = conn.execute("UPDATE scraping_batches SET status='interrupted', ended_at=now(), "
                     "note=coalesce(note,'') || ' [recovered after stop]' WHERE status='running'").rowcount
    return n, m


def create_batch(conn, cfg, size):
    """Claims up to `size` eligible URLs (spread across domains). Returns (batch_id, claimed)."""
    coll = collection_settings(cfg)
    params = {"maxa": coll["max_batch_attempts"], "n": size}
    with conn.transaction():
        ids = [r[0] for r in conn.execute(
            f"""SELECT entry_id FROM (
                  SELECT entry_id, row_number() OVER (
                      PARTITION BY domain ORDER BY attempt_count, published_at DESC NULLS LAST, entry_id) AS rn
                  FROM rss_entries WHERE {ELIGIBLE}) t
                ORDER BY rn, entry_id LIMIT %(n)s""", params).fetchall()]
        if not ids:
            return None, 0
        new_urls = conn.execute(
            "SELECT count(*) FROM rss_entries WHERE discovered_at > "
            "COALESCE((SELECT max(started_at) FROM scraping_batches), 'epoch'::timestamptz)").fetchone()[0]
        batch_id = conn.execute(
            "INSERT INTO scraping_batches (batch_size, entries_claimed, new_urls_since_last_batch, settings) "
            "VALUES (%s, %s, %s, %s) RETURNING batch_id",
            (size, len(ids), new_urls, json.dumps(cfg["scraper"], default=str))).fetchone()[0]
        conn.execute("UPDATE rss_entries SET queue_status='processing', batch_id=%s, "
                     "attempt_count=attempt_count+1, locked_at=now(), updated_at=now() "
                     "WHERE entry_id = ANY(%s)", (batch_id, ids))
    return batch_id, len(ids)


def finalize_batch(conn, cfg, batch_id, status, note, burn_attempt):
    """Any URL still 'processing' was not finished. Returns how many."""
    maxa = collection_settings(cfg)["max_batch_attempts"]
    if burn_attempt:
        stuck = conn.execute(
            "UPDATE rss_entries SET queue_status = CASE WHEN attempt_count >= %s THEN 'failed' ELSE 'retryable' END, "
            "next_retry_at = now() + interval '10 minutes', last_error = 'batch ended before this URL was processed', "
            "updated_at = now() WHERE batch_id=%s AND queue_status='processing'", (maxa, batch_id)).rowcount
    else:
        stuck = conn.execute(
            "UPDATE rss_entries SET queue_status='pending', attempt_count=GREATEST(attempt_count-1,0), "
            "updated_at=now() WHERE batch_id=%s AND queue_status='processing'", (batch_id,)).rowcount
    conn.execute("UPDATE scraping_batches SET status=%s, ended_at=now(), note=%s WHERE batch_id=%s",
                 (status, note, batch_id))
    return stuck