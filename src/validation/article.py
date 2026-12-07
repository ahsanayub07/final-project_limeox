"""Decides whether an extracted article is complete enough to count as successful."""
import re
from urllib.parse import urlsplit

ERROR_TITLES = ["page not found", "404 not found", "403 forbidden", "access denied", "just a moment",
                "attention required", "are you a robot", "service unavailable", "something went wrong"]
ERROR_BODY = ["enable javascript", "verify you are human", "captcha", "access denied",
              "subscribe to continue reading", "subscribe to read", "to continue reading",
              "sign in to continue", "create a free account to continue", "cookies are disabled",
              "unusual traffic"]


def validate_article(rec: dict, min_words: int, min_title_len: int):
    """Returns ('success', None) or ('incomplete', 'reason; reason')."""
    problems = []
    parts = urlsplit(rec.get("url") or "")
    if parts.scheme not in ("http", "https") or not parts.netloc:
        problems.append("invalid URL")
    title = (rec.get("title") or "").strip()
    if len(title) < min_title_len:
        problems.append("title missing or too short")
    content = (rec.get("content") or "").strip()
    words = len(content.split())
    if not content:
        problems.append("no article body extracted")
    elif words < min_words:
        problems.append(f"body too short ({words} words, minimum {min_words})")
    low_title = title.lower()
    if any(p in low_title for p in ERROR_TITLES):
        problems.append("title looks like an error or block page")
    if content and words < 400:
        low_body = content.lower()
        hit = next((p for p in ERROR_BODY if p in low_body), None)
        if hit:
            problems.append(f"body looks like an error/paywall/block page ('{hit}')")
    return ("incomplete", "; ".join(problems)) if problems else ("success", None)