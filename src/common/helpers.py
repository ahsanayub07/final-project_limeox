"""Small config helpers with safe defaults."""
DEFAULTS = {
    "refresh_when_pending_below": 200,
    "refresh_interval_minutes": 30,
    "max_idle_refreshes": 12,
    "batch_timeout_minutes": 40,
    "max_batch_attempts": 3,
    "retry_base_minutes": 15,
    "pause_between_batches_seconds": 3,
    "connectivity_check_host": "www.bbc.co.uk",
    "excluded_domains": ["news.google.com"],
}


def collection_settings(cfg: dict) -> dict:
    d = dict(DEFAULTS)
    d.update(cfg.get("collection") or {})
    return d