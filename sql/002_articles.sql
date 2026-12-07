-- Phase 5+ tables. Safe to run more than once. Existing rss_entries data is kept.
CREATE TABLE IF NOT EXISTS scraping_batches (
    batch_id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    status                    TEXT NOT NULL DEFAULT 'running'
                              CHECK (status IN ('running','completed','interrupted','failed')),
    batch_size                INTEGER NOT NULL,
    entries_claimed           INTEGER NOT NULL DEFAULT 0,
    new_urls_since_last_batch INTEGER,
    settings                  JSONB,
    started_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at                  TIMESTAMPTZ,
    note                      TEXT
);

ALTER TABLE rss_entries
    ADD COLUMN IF NOT EXISTS domain           TEXT,
    ADD COLUMN IF NOT EXISTS batch_id         BIGINT REFERENCES scraping_batches(batch_id),
    ADD COLUMN IF NOT EXISTS attempt_count    SMALLINT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS next_retry_at    TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_error       TEXT,
    ADD COLUMN IF NOT EXISTS last_http_status SMALLINT,
    ADD COLUMN IF NOT EXISTS locked_at        TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS updated_at       TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_rss_entries_url_hash ON rss_entries (url_hash);
CREATE INDEX IF NOT EXISTS idx_rss_entries_domain   ON rss_entries (domain);
CREATE INDEX IF NOT EXISTS idx_rss_entries_batch    ON rss_entries (batch_id);
CREATE INDEX IF NOT EXISTS idx_rss_entries_retry    ON rss_entries (queue_status, next_retry_at);

CREATE TABLE IF NOT EXISTS articles (
    article_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entry_id          BIGINT REFERENCES rss_entries(entry_id),
    title             TEXT,
    content           TEXT,
    author            TEXT,
    description       TEXT,
    source_name       TEXT,
    domain            TEXT NOT NULL,
    original_url      TEXT NOT NULL,
    canonical_url     TEXT,
    published_at      TIMESTAMPTZ,
    scraped_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    word_count        INTEGER,
    extraction_status TEXT NOT NULL CHECK (extraction_status IN ('success','incomplete')),
    extraction_method TEXT,
    http_status       SMALLINT,
    url_hash          CHAR(64) NOT NULL UNIQUE,
    content_hash      CHAR(64),
    simhash           BIGINT,
    sh_b0 INTEGER, sh_b1 INTEGER, sh_b2 INTEGER, sh_b3 INTEGER,
    rss_feed_url      TEXT,
    rss_discovered_at TIMESTAMPTZ,
    attempt_count     SMALLINT NOT NULL DEFAULT 1,
    error_message     TEXT,
    duplicate_status  TEXT NOT NULL DEFAULT 'unique'
                      CHECK (duplicate_status IN ('unique','url_duplicate','exact_duplicate','near_duplicate')),
    duplicate_of      BIGINT,
    similarity        REAL,
    fetch_seconds     REAL,
    validation_notes  TEXT,
    batch_id          BIGINT REFERENCES scraping_batches(batch_id)
);
CREATE INDEX IF NOT EXISTS idx_articles_content_hash ON articles (content_hash);
CREATE INDEX IF NOT EXISTS idx_articles_status       ON articles (extraction_status, duplicate_status);
CREATE INDEX IF NOT EXISTS idx_articles_domain       ON articles (domain);
CREATE INDEX IF NOT EXISTS idx_articles_batch        ON articles (batch_id);
CREATE INDEX IF NOT EXISTS idx_articles_published    ON articles (published_at);
CREATE INDEX IF NOT EXISTS idx_articles_sh0 ON articles (sh_b0) WHERE extraction_status = 'success';
CREATE INDEX IF NOT EXISTS idx_articles_sh1 ON articles (sh_b1) WHERE extraction_status = 'success';
CREATE INDEX IF NOT EXISTS idx_articles_sh2 ON articles (sh_b2) WHERE extraction_status = 'success';
CREATE INDEX IF NOT EXISTS idx_articles_sh3 ON articles (sh_b3) WHERE extraction_status = 'success';

CREATE TABLE IF NOT EXISTS failed_articles (
    failure_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entry_id         BIGINT REFERENCES rss_entries(entry_id),
    url              TEXT NOT NULL,
    domain           TEXT,
    http_status      SMALLINT,
    error_message    TEXT,
    attempt_no       SMALLINT,
    resulting_status TEXT,
    batch_id         BIGINT REFERENCES scraping_batches(batch_id),
    failed_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_failed_batch  ON failed_articles (batch_id);
CREATE INDEX IF NOT EXISTS idx_failed_status ON failed_articles (http_status);

CREATE TABLE IF NOT EXISTS duplicate_groups (
    group_id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind                 TEXT NOT NULL CHECK (kind IN ('exact','near')),
    original_article_id  BIGINT NOT NULL,
    duplicate_article_id BIGINT NOT NULL UNIQUE,
    similarity           REAL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS scraping_logs (
    log_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    level     TEXT NOT NULL,
    event     TEXT NOT NULL,
    detail    TEXT
);

CREATE TABLE IF NOT EXISTS domain_pauses (
    domain        TEXT PRIMARY KEY,
    paused_until  TIMESTAMPTZ NOT NULL,
    reason        TEXT,
    blocked_count INTEGER NOT NULL DEFAULT 0
);