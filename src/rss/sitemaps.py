"""Sitemap discovery. Run alone:  python -m src.rss.sitemaps [--domain HOST] [--max-urls N]"""
import argparse
import gzip
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib import robotparser
from urllib.parse import urlsplit

import requests
import yaml

from src.common.config import ROOT, load_config
from src.database.db import connect
from src.extractors.article import parse_datetime

DDL = """CREATE TABLE IF NOT EXISTS sitemap_files (
  sitemap_url TEXT PRIMARY KEY, lastmod TEXT, fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(), url_count INTEGER)"""


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def _parse(content):
    if content[:2] == b"\x1f\x8b":
        content = gzip.decompress(content)
    root = ET.fromstring(content)
    items = []
    for node in root:
        loc = lm = None
        for ch in node:
            t = _tag(ch)
            if t == "loc" and ch.text:
                loc = ch.text.strip()
            elif t == "lastmod" and ch.text:
                lm = ch.text.strip()
        if loc:
            items.append((loc, lm))
    return _tag(root), items


def _sort_key(item):
    d = parse_datetime(item[1])
    return d.timestamp() if d else 0


def discover_domain(conn, session, ua, host, st, max_urls=None):
    base = f"https://{host}"
    root_host = host[4:] if host.startswith("www.") else host
    cap = max_urls or st["max_new_urls_per_domain_per_run"]
    try:
        r = session.get(base + "/robots.txt", timeout=st["timeout_seconds"])
    except requests.RequestException as e:
        return 0, f"robots.txt unreachable ({type(e).__name__})"
    if r.status_code != 200:
        return 0, f"robots.txt HTTP {r.status_code}; skipped (cannot confirm permission)"
    rp = robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    token = ua.split("/")[0]
    delay = max(float(st["delay_seconds"]), float(rp.crawl_delay(token) or 0))
    queue = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", r.text)
    if not queue:
        return 0, "no Sitemap lines in robots.txt"
    new_total, fetched, seen = 0, 0, set()
    while queue and fetched < st["max_sitemap_files_per_domain_per_run"] and new_total < cap:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        if not rp.can_fetch(token, url):
            continue
        time.sleep(delay)
        try:
            resp = session.get(url, timeout=st["timeout_seconds"])
            fetched += 1
            if resp.status_code != 200:
                continue
            kind, items = _parse(resp.content)
        except Exception:
            continue
        if kind == "sitemapindex":
            items.sort(key=_sort_key, reverse=True)
            fresh = []
            for loc, lm in items:
                row = conn.execute("SELECT lastmod, fetched_at FROM sitemap_files WHERE sitemap_url=%s", (loc,)).fetchone()
                age = (datetime.now(timezone.utc) - row[1]).total_seconds() if row else None
                if row and ((lm and row[0] == lm) or (not lm and age < 86400)):
                    continue
                fresh.append(loc)
            queue = fresh + queue
            continue
        items.sort(key=_sort_key, reverse=True)
        added = 0
        with conn.cursor() as cur:
            for loc, lm in items:
                if new_total >= cap:
                    break
                h = (urlsplit(loc).hostname or "").lower()
                if not (h == root_host or h.endswith("." + root_host)) or urlsplit(loc).scheme not in ("http", "https"):
                    continue
                cur.execute("INSERT INTO rss_entries (feed_url, entry_link, published_at) VALUES (%s,%s,%s) "
                            "ON CONFLICT (entry_link) DO NOTHING", (url, loc, parse_datetime(lm)))
                added += cur.rowcount
                new_total += cur.rowcount
        conn.execute("INSERT INTO sitemap_files (sitemap_url, lastmod, url_count) VALUES (%s,%s,%s) "
                     "ON CONFLICT (sitemap_url) DO UPDATE SET lastmod=EXCLUDED.lastmod, fetched_at=now(), "
                     "url_count=EXCLUDED.url_count", (url, None, len(items)))
        conn.commit()
    return new_total, f"{fetched} sitemap files fetched"


def discover_all(cfg, only_host=None, max_urls=None, verbose=True):
    with open(ROOT / "config" / "sitemaps.yaml", "r", encoding="utf-8") as f:
        sc = yaml.safe_load(f)
    st = sc["settings"]
    ua = cfg["scraper"]["user_agent"]
    session = requests.Session()
    session.headers["User-Agent"] = ua
    total = 0
    with connect() as conn:
        conn.execute(DDL)
        conn.commit()
        for d in sc["domains"]:
            if not d.get("enabled", True) or (only_host and d["host"] != only_host):
                continue
            n, note = discover_domain(conn, session, ua, d["host"], st, max_urls)
            conn.commit()
            total += n
            if verbose:
                print(f"sitemaps {d['host']:<26} new URLs: {n:<5} {note}")
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain")
    ap.add_argument("--max-urls", type=int)
    a = ap.parse_args()
    print("Total new URLs:", discover_all(load_config(), a.domain, a.max_urls))