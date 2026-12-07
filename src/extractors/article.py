"""Extracts article text and metadata from HTML. Trafilatura first, BeautifulSoup paragraphs as a fallback.
Missing values stay None. Nothing is invented."""
import json
from datetime import timezone
from datetime import datetime
from urllib.parse import urljoin

import trafilatura
from parsel import Selector

DATE_XPATHS = [
    '//meta[@property="article:published_time"]/@content',
    '//meta[@property="og:article:published_time"]/@content',
    '//meta[@name="article:published_time"]/@content',
    '//meta[@itemprop="datePublished"]/@content',
    '//meta[@name="pubdate"]/@content',
    '//meta[@name="date"]/@content',
    '//meta[@name="DC.date.issued"]/@content',
    '//time[@itemprop="datePublished"]/@datetime',
]


def parse_datetime(value):
    """Parses a date string. A date without timezone is treated as UTC."""
    if not value or not isinstance(value, str):
        return None
    value = value.strip()
    dt = None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            from dateutil import parser as dtparser
            dt = dtparser.parse(value)
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _first(sel, xpaths):
    for x in xpaths:
        try:
            v = sel.xpath(x).get()
        except Exception:
            continue
        if v and v.strip():
            return v.strip()
    return None


def _bs4_fallback(html: str) -> str:
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
            tag.decompose()
        node = soup.find("article") or soup.find("main") or soup.body
        if node is None:
            return ""
        paras = [p.get_text(" ", strip=True) for p in node.find_all("p")]
        return "\n".join(p for p in paras if len(p.split()) >= 8)
    except Exception:
        return ""


def extract_article(html: str, url: str, min_words: int = 150) -> dict:
    tr = {}
    try:
        raw = trafilatura.extract(html, url=url, output_format="json", with_metadata=True,
                                  include_comments=False)
        if raw:
            tr = json.loads(raw)
    except Exception:
        tr = {}
    text = (tr.get("text") or tr.get("raw_text") or "").strip()
    method = "trafilatura" if text else None
    if len(text.split()) < min_words:
        fb = _bs4_fallback(html).strip()
        if len(fb.split()) > len(text.split()):
            text, method = fb, "bs4_paragraphs"
    try:
        sel = Selector(text=html)
    except Exception:
        sel = Selector(text="<html></html>")
    title = (tr.get("title") or _first(sel, ['//meta[@property="og:title"]/@content', 'normalize-space(//h1[1])',
                                             'normalize-space(//title)']))
    author = tr.get("author") or _first(sel, ['//meta[@name="author"]/@content'])
    description = (tr.get("description") or tr.get("excerpt") or
                   _first(sel, ['//meta[@property="og:description"]/@content',
                                '//meta[@name="description"]/@content']))
    canonical = _first(sel, ['//link[@rel="canonical"]/@href'])
    return {
        "title": title or None,
        "content": text or None,
        "author": author or None,
        "description": description or None,
        "canonical_url": urljoin(url, canonical) if canonical else None,
        "site_name": tr.get("sitename") or _first(sel, ['//meta[@property="og:site_name"]/@content']),
        "published_meta": parse_datetime(_first(sel, DATE_XPATHS)),
        "published_extracted": parse_datetime(tr.get("date")),
        "word_count": len(text.split()) if text else None,
        "extraction_method": method or "none",
    }