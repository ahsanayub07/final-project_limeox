"""Politeness: honours Retry-After and pauses a domain after repeated 403/429 answers."""
import email.utils
from collections import Counter
from datetime import datetime, timedelta, timezone

import psycopg
from scrapy.exceptions import IgnoreRequest

from src.common.config import get_db_settings, load_config
from src.common.urls import domain_of


def retry_after_seconds(raw):
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("latin-1")
    raw = raw.strip()
    try:
        return max(0, int(raw))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0, int((dt - datetime.now(timezone.utc)).total_seconds()))
    except Exception:
        return None


class DomainPauseMiddleware:
    MAX_PAUSE_SECONDS = 6 * 3600

    def __init__(self):
        sc = load_config()["scraper"]
        self.limit = int(sc.get("pause_after_blocked_responses", 3))
        self.pause_seconds = int(sc.get("pause_minutes", 30)) * 60
        self.respect_ra = bool(sc.get("respect_retry_after", True))
        self.blocked = Counter()
        self.paused = {}
        try:
            with psycopg.connect(**get_db_settings(), connect_timeout=10) as conn:
                for d, until in conn.execute("SELECT domain, paused_until FROM domain_pauses "
                                             "WHERE paused_until > now()").fetchall():
                    self.paused[d] = until
        except Exception:
            pass

    @classmethod
    def from_crawler(cls, crawler):
        return cls()

    def _pause(self, domain, seconds, reason):
        seconds = min(int(seconds), self.MAX_PAUSE_SECONDS)
        until = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        self.paused[domain] = until
        try:
            with psycopg.connect(**get_db_settings(), connect_timeout=10) as conn:
                conn.execute(
                    "INSERT INTO domain_pauses (domain, paused_until, reason, blocked_count) VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT (domain) DO UPDATE SET paused_until = GREATEST(domain_pauses.paused_until, "
                    "EXCLUDED.paused_until), reason = EXCLUDED.reason, blocked_count = EXCLUDED.blocked_count",
                    (domain, until, reason, self.blocked[domain]))
                conn.execute("INSERT INTO scraping_logs (level, event, detail) VALUES ('WARNING','domain_paused',%s)",
                             (f"{domain} paused {seconds}s: {reason}",))
        except Exception:
            pass

    def process_request(self, request, spider=None):
        until = self.paused.get(domain_of(request.url))
        if until and until > datetime.now(timezone.utc):
            raise IgnoreRequest(f"domain paused until {until.isoformat()}")

    def process_response(self, request, response, spider=None):
        d = domain_of(request.url)
        s = response.status
        ra = retry_after_seconds(response.headers.get("Retry-After")) if self.respect_ra else None
        if s in (403, 429):
            self.blocked[d] += 1
            if self.blocked[d] >= self.limit:
                self._pause(d, self.pause_seconds, f"{self.blocked[d]} blocked responses (HTTP {s})")
            elif ra:
                self._pause(d, ra, f"HTTP {s} with Retry-After")
            elif s == 429:
                self._pause(d, 300, "HTTP 429")
        elif s == 503 and ra:
            self._pause(d, ra, "HTTP 503 with Retry-After")
        elif 200 <= s < 300:
            self.blocked[d] = 0
        return response