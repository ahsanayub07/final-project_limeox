"""Scrapy spider: downloads the URLs claimed for one batch and turns each into an item."""
import math
import time

import psycopg
import scrapy
from scrapy.exceptions import IgnoreRequest
from scrapy.http import TextResponse
from scrapy.spidermiddlewares.httperror import HttpError

from src.common.config import get_db_settings, load_config
from src.common.helpers import collection_settings
from src.extractors.article import extract_article
from src.scraper.middlewares import retry_after_seconds
from src.validation.article import validate_article


class NewsSpider(scrapy.Spider):
    name = "news_articles"

    def __init__(self, batch_id=None, **kwargs):
        super().__init__(**kwargs)
        if batch_id is None:
            raise ValueError("batch_id is required")
        self.batch_id = int(batch_id)
        self.cfg = load_config()
        self.v = self.cfg["validation"]
        self.retry_minutes = int(collection_settings(self.cfg)["retry_base_minutes"])
        self.pause_minutes = int(self.cfg["scraper"].get("pause_minutes", 30))

    def _load_entries(self):
        with psycopg.connect(**get_db_settings(), connect_timeout=10) as conn:
            cur = conn.execute(
                "SELECT entry_id, entry_link, feed_url, discovered_at, title, source_name, published_at, "
                "description, domain, url_hash, attempt_count FROM rss_entries "
                "WHERE batch_id=%s AND queue_status='processing' ORDER BY entry_id", (self.batch_id,))
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def _requests(self):
        entries = self._load_entries()
        n = len(entries)
        for i, e in enumerate(entries):
            yield scrapy.Request(e["entry_link"], callback=self.parse, errback=self.on_error,
                                 meta={"entry": e}, priority=n - i, dont_filter=True)

    async def start(self):               # Scrapy 2.13+
        for r in self._requests():
            yield r

    def start_requests(self):            # older Scrapy
        return self._requests()

    def _failure(self, entry, qs, http, err, minutes=None):
        return {"kind": "failure", "entry": entry, "batch_id": self.batch_id, "queue_status": qs,
                "http_status": http, "error": err, "retry_minutes": minutes or self.retry_minutes}

    def parse(self, response):
        entry = response.meta["entry"]
        try:
            t0 = time.monotonic()
            base = {"kind": "article", "entry": entry, "batch_id": self.batch_id, "http_status": response.status,
                    "source_name": entry.get("source_name")}
            if not isinstance(response, TextResponse):
                yield {**base, "title": None, "content": None, "author": None, "description": entry.get("description"),
                       "canonical_url": None, "published_at": entry.get("published_at"), "word_count": None,
                       "extraction_status": "incomplete", "extraction_method": "none",
                       "fetch_seconds": response.meta.get("download_latency"), "notes": "response is not an HTML page"}
                return
            ex = extract_article(response.text, response.url, self.v["min_word_count"])
            status, notes = validate_article(
                {"url": entry["entry_link"], "title": ex["title"], "content": ex["content"]},
                self.v["min_word_count"], self.v["min_title_length"])
            elapsed = (response.meta.get("download_latency") or 0) + (time.monotonic() - t0)
            yield {**base, "title": ex["title"], "content": ex["content"], "author": ex["author"],
                   "description": ex["description"] or entry.get("description"),
                   "canonical_url": ex["canonical_url"],
                   "source_name": entry.get("source_name") or ex["site_name"],
                   "published_at": ex["published_meta"] or entry.get("published_at") or ex["published_extracted"],
                   "word_count": ex["word_count"], "extraction_status": status,
                   "extraction_method": ex["extraction_method"], "fetch_seconds": round(elapsed, 3), "notes": notes}
        except Exception as exc:
            yield self._failure(entry, "failed", response.status, f"extraction exception: {type(exc).__name__}: {exc}")

    def on_error(self, failure):
        entry = failure.request.meta["entry"]
        status, minutes = None, None
        if failure.check(HttpError):
            resp = failure.value.response
            status = resp.status
            err = f"HTTP {status}"
            if status in (401, 402, 403, 451):
                qs, err = "failed", err + " access restricted (not bypassed)"
            elif status in (404, 410):
                qs = "failed"
            elif status == 429:
                qs = "retryable"
                ra = retry_after_seconds(resp.headers.get("Retry-After"))
                minutes = max(30, math.ceil(ra / 60)) if ra else 30
            elif 400 <= status < 500:
                qs = "failed"
            else:
                qs = "retryable"
        elif failure.check(IgnoreRequest):
            msg = str(failure.value)
            if "robots" in msg.lower():
                qs, err = "excluded", "blocked by robots.txt (respected)"
            else:
                qs, err, minutes = "retryable", msg, self.pause_minutes
        else:
            qs, err = "retryable", f"{failure.type.__name__}: {failure.value}"
        yield self._failure(entry, qs, status, err, minutes)