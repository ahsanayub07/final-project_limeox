"""Saves feeds and entries to PostgreSQL. Re-running never creates repeats."""


def upsert_feed(conn, result: dict) -> int:
    row = conn.execute(
        """
        INSERT INTO rss_feeds (feed_url, feed_name, feed_type, is_active,
                               last_checked_at, last_http_status, last_entry_count, last_error)
        VALUES (%s, %s, %s, TRUE, now(), %s, %s, %s)
        ON CONFLICT (feed_url) DO UPDATE SET
            feed_name = EXCLUDED.feed_name,
            feed_type = EXCLUDED.feed_type,
            last_checked_at = now(),
            last_http_status = EXCLUDED.last_http_status,
            last_entry_count = EXCLUDED.last_entry_count,
            last_error = EXCLUDED.last_error
        RETURNING feed_id
        """,
        (result["feed_url"], result["feed_name"], result["feed_type"],
         result["http_status"], len(result["entries"]), result["error"]),
    ).fetchone()
    return row[0]


def insert_entries(conn, feed_id: int, feed_url: str, entries: list) -> int:
    """Returns how many entries were NEW (already-known links are skipped silently)."""
    new = 0
    with conn.cursor() as cur:
        for e in entries:
            if not e["link"]:
                continue
            cur.execute(
                """
                INSERT INTO rss_entries (feed_id, feed_url, entry_link, title, source_name,
                                         source_url, published_at, description)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (entry_link) DO NOTHING
                """,
                (feed_id, feed_url, e["link"], e["title"], e["source_name"],
                 e["source_url"], e["published_at"], e["description"]),
            )
            new += cur.rowcount
    return new