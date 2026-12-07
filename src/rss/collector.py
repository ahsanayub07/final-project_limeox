"""Downloads RSS feeds politely and turns entries into plain dictionaries."""
import calendar
import time
from datetime import datetime, timezone
from urllib import robotparser
from urllib.parse import urlparse

import feedparser
import requests


class RobotsChecker:
    """Reads each website's robots.txt once and answers: may we fetch this URL?"""

    def __init__(self, session, user_agent: str, timeout):
        self.session = session
        self.token = user_agent.split("/")[0].strip() or "*"
        self.timeout = timeout
        self.cache = {}

    def _load(self, base: str):
        try:
            r = self.session.get(base + "/robots.txt", timeout=self.timeout)
        except requests.RequestException:
            return ("unknown", None)
        if r.status_code == 200:
            rp = robotparser.RobotFileParser()
            rp.parse(r.text.splitlines())
            return ("parsed", rp)
        if r.status_code in (401, 403):
            return ("disallowed", None)
        if 400 <= r.status_code < 500:
            return ("allowed", None)       # no robots.txt means no stated restrictions
        return ("unknown", None)           # server error: be careful and do not fetch

    def check(self, url: str) -> str:
        parts = urlparse(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self.cache:
            self.cache[base] = self._load(base)
        state, parser = self.cache[base]
        if state == "parsed":
            return "allowed" if parser.can_fetch(self.token, url) else "disallowed"
        return state


def _to_datetime(struct):
    if not struct:
        return None
    return datetime.fromtimestamp(calendar.timegm(struct), tz=timezone.utc)


def entry_to_dict(entry, feed: dict) -> dict:
    """Keeps only what the feed really provides. Missing values stay None (never invented)."""
    src = entry.get("source") or {}
    link = (entry.get("link") or "").strip() or None
    return {
        "title": entry.get("title") or None,
        "link": link,
        "source_name": src.get("title") or feed.get("source") or None,
        "source_url": src.get("href") or None,
        "published_at": _to_datetime(entry.get("published_parsed")),
        "description": entry.get("summary") or None,
    }


def fetch_feed(feed: dict, session, robots: RobotsChecker, rss: dict) -> dict:
    result = {
        "feed_name": feed["name"], "feed_url": feed["url"], "feed_type": feed["type"],
        "robots": None, "http_status": None, "retry_after": None,
        "elapsed_seconds": None, "error": None, "bozo": None, "entries": [],
    }
    start = time.monotonic()
    try:
        result["robots"] = robots.check(feed["url"])
        if result["robots"] != "allowed":
            result["error"] = f"skipped: robots.txt result = {result['robots']}"
            return result
        resp = session.get(feed["url"], timeout=(rss["connect_timeout"], rss["read_timeout"]))
        result["http_status"] = resp.status_code
        result["retry_after"] = resp.headers.get("Retry-After")
        if resp.status_code != 200:
            result["error"] = f"HTTP {resp.status_code}"
            return result
        parsed = feedparser.parse(resp.content)
        result["bozo"] = bool(parsed.bozo)
        result["entries"] = [entry_to_dict(e, feed) for e in parsed.entries[: rss["max_entries_per_feed"]]]
        if not result["entries"]:
            result["error"] = "feed downloaded but contains no entries"
    except requests.RequestException as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - start, 2)
    return result