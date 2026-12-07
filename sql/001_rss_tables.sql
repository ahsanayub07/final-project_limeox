-- Phase 4 tables. Safe to run more than once.
CREATE TABLE IF NOT EXISTS rss_feeds (
    feed_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feed_url         TEXT NOT NULL UNIQUE,
    feed_name        TEXT NOT NULL,
    feed_type        TEXT,
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    last_checked_at  TIMESTAMPTZ,
    last_http_status SMALLINT,
    last_entry_count INTEGER,
    last_error       TEXT
);

CREATE TABLE IF NOT EXISTS rss_entries (
    entry_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feed_id       BIGINT REFERENCES rss_feeds(feed_id),
    feed_url      TEXT NOT NULL,
    entry_link    TEXT NOT NULL UNIQUE,   -- temporary key; Phase 5 adds the SHA-256 fingerprint
    title         TEXT,
    source_name   TEXT,
    source_url    TEXT,
    published_at  TIMESTAMPTZ,
    description   TEXT,
    discovered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    url_hash      CHAR(64),               -- filled in Phase 5
    queue_status  TEXT NOT NULL DEFAULT 'pending'
        CHECK (queue_status IN ('pending','processing','success','failed','retryable','incomplete','excluded'))
);

CREATE INDEX IF NOT EXISTS idx_rss_entries_status ON rss_entries (queue_status);
CREATE INDEX IF NOT EXISTS idx_rss_entries_feed   ON rss_entries (feed_id);
CREATE INDEX IF NOT EXISTS idx_rss_entries_pub    ON rss_entries (published_at);