"""Multithreaded scraper: ONE worker thread per website, many websites in parallel.

Each website still gets one request at a time with a delay, so speed comes from using many
websites at once, not from hitting any one harder. Uses your existing queue, extractor,
validation, duplicate detection and database code.

    python threaded_scrape.py --max-urls 100        # small test
    python threaded_scrape.py --threads 12 --loop   # keep going, refresh feeds when empty
"""
import argparse
import random
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

import psycopg
import requests
from w3lib.encoding import html_to_unicode

from src.common.config import get_db_settings, load_config
from src.common.helpers import collection_settings
from src.extractors.article import extract_article
from src.reporting.batch_report import write_batch_report
from src.scraper.middlewares import retry_after_seconds
from src.scraper.pipelines import PostgresPipeline
from src.scraper.progress import snapshot
from src.scraper.queue import ELIGIBLE, finalize_batch, prepare_queue, recover
from src.validation.article import validate_article

LOCK_KEY = 727001          # same lock as the Scrapy command, so both can never run together
MAX_BYTES = 5 * 1024 * 1024
STOP = threading.Event()
SAVE_LOCK = threading.Lock()   # one save at a time, so two identical articles cannot both be "unique"
COUNT_LOCK = threading.Lock()


class Skip(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Hosts:
    """Per-host robots.txt, delay and one-request-at-a-time lock, shared by all threads."""

    def __init__(self, cfg):
        sc = cfg["scraper"]
        self.ua = sc["user_agent"]
        self.token = self.ua.split("/")[0]
        self.dmin, self.dmax = sc["download_delay_min"], sc["download_delay_max"]
        self.timeout = (max(sc.get("connect_timeout", 3), 5), sc.get("download_timeout", 10))
        self.guard = threading.Lock()
        self.hosts = {}

    def state(self, url):
        p = urlsplit(url)
        with self.guard:
            return self.hosts.setdefault(f"{p.scheme}://{p.netloc}",
                                         {"lock": threading.Lock(), "next": 0.0, "robots": None})

    def _raw_get(self, session, url, st, delay):
        """Caller holds st['lock']."""
        if STOP.wait(max(0.0, st["next"] - time.monotonic())):
            raise Skip("stop", "stopping")
        try:
            r = session.get(url, timeout=self.timeout, allow_redirects=False, stream=True)
            body, start = bytearray(), time.monotonic()
            for chunk in r.iter_content(65536):
                body.extend(chunk)
                if len(body) > MAX_BYTES or time.monotonic() - start > 30:
                    r.close()
                    raise requests.RequestException("page too large or too slow")
            return r, bytes(body)
        finally:
            st["next"] = time.monotonic() + delay

    def _robots(self, session, url, st):
        if st["robots"] is None:
            p = urlsplit(url)
            target = f"{p.scheme}://{p.netloc}/robots.txt"
            for _ in range(4):
                r, body = self._raw_get(session, target, st, self.dmin)
                if r.status_code not in (301, 302, 303, 307, 308):
                    break
                target = urljoin(target, r.headers.get("Location", ""))
            rp = robotparser.RobotFileParser()
            if r.status_code == 200:
                rp.parse(body.decode("utf-8", "replace").splitlines())
            elif r.status_code in (401, 403):
                rp.disallow_all = True
                rp.modified()
            elif 400 <= r.status_code < 500 and r.status_code != 429:
                rp.allow_all = True
            else:
                raise requests.RequestException(f"robots.txt HTTP {r.status_code}")
            st["robots"] = rp
        return st["robots"]

    def fetch(self, session, url):
        for _ in range(6):                     # every redirect is checked and rate limited too
            st = self.state(url)
            with st["lock"]:
                rp = self._robots(session, url, st)
                if not rp.can_fetch(self.token, url):
                    raise Skip("excluded", "blocked by robots.txt (respected)")
                delay = max(random.uniform(self.dmin, self.dmax), float(rp.crawl_delay(self.token) or 0))
                r, body = self._raw_get(session, url, st, delay)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                url = urljoin(url, r.headers["Location"])
                continue
            return url, r, body
        raise Skip("failed", "too many redirects")


def claim_one(conn, domain, batch_id, maxa):
    cur = conn.execute(
        f"""UPDATE rss_entries SET queue_status='processing', batch_id=%(b)s, attempt_count=attempt_count+1,
              locked_at=now(), updated_at=now()
            WHERE entry_id = (SELECT entry_id FROM rss_entries WHERE ({ELIGIBLE}) AND domain=%(d)s
              ORDER BY attempt_count, published_at DESC NULLS LAST, entry_id LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING entry_id, entry_link, feed_url, discovered_at, title, source_name, published_at,
              description, domain, url_hash, attempt_count""",
        {"b": batch_id, "d": domain, "maxa": maxa})
    row = cur.fetchone()
    return dict(zip([c.name for c in cur.description], row)) if row else None


def release(conn, entry_id):
    conn.execute("UPDATE rss_entries SET queue_status='pending', attempt_count=GREATEST(attempt_count-1,0) "
                 "WHERE entry_id=%s AND queue_status='processing'", (entry_id,))


def pause_domain(conn, domain, seconds, reason):
    until = datetime.now(timezone.utc) + timedelta(seconds=min(seconds, 6 * 3600))
    conn.execute("INSERT INTO domain_pauses (domain, paused_until, reason) VALUES (%s,%s,%s) "
                 "ON CONFLICT (domain) DO UPDATE SET paused_until=GREATEST(domain_pauses.paused_until, "
                 "EXCLUDED.paused_until), reason=EXCLUDED.reason", (domain, until, reason))
    print(f"PAUSED {domain}: {reason}", flush=True)


def worker(domain, cfg, hosts, slots, batch_id, budget):
    coll, v = collection_settings(cfg), cfg["validation"]
    limit = cfg["scraper"].get("pause_after_blocked_responses", 3)
    pause_s = cfg["scraper"].get("pause_minutes", 30) * 60
    blocked = errors = 0
    session = requests.Session()
    session.headers["User-Agent"] = hosts.ua
    pipe = PostgresPipeline()
    pipe.open_spider()
    try:
        with psycopg.connect(**get_db_settings(), autocommit=True) as conn:
            while not STOP.is_set():
                with COUNT_LOCK:
                    if budget["left"] <= 0:
                        return
                    entry = claim_one(conn, domain, batch_id, coll["max_batch_attempts"])
                    if not entry:
                        return
                    budget["left"] -= 1
                    budget["claimed"] += 1

                def save(item):
                    with SAVE_LOCK:
                        pipe.process_item(item)

                def fail(status, http, message, minutes=None):
                    save({"kind": "failure", "entry": entry, "batch_id": batch_id, "queue_status": status,
                          "http_status": http, "error": message,
                          "retry_minutes": minutes or coll["retry_base_minutes"]})

                code, pause = None, None
                try:
                    with slots:                       # caps total active threads (protects RAM)
                        started = time.monotonic()
                        final_url, r, body = hosts.fetch(session, entry["entry_link"])
                        code, errors = r.status_code, 0
                        if code == 200:
                            blocked = 0
                            ctype = r.headers.get("Content-Type", "")
                            text = html_to_unicode(ctype, body)[1] if "html" in ctype.lower() else ""
                            ex = extract_article(text or "<html></html>", final_url, v["min_word_count"])
                            status, notes = validate_article(
                                {"url": entry["entry_link"], "title": ex["title"], "content": ex["content"]},
                                v["min_word_count"], v["min_title_length"])
                            save({"kind": "article", "entry": entry, "batch_id": batch_id, "http_status": code,
                                  "title": ex["title"], "content": ex["content"], "author": ex["author"],
                                  "description": ex["description"] or entry["description"],
                                  "canonical_url": ex["canonical_url"],
                                  "source_name": entry["source_name"] or ex["site_name"],
                                  "published_at": ex["published_meta"] or entry["published_at"]
                                  or ex["published_extracted"],
                                  "word_count": ex["word_count"], "extraction_status": status,
                                  "extraction_method": ex["extraction_method"], "notes": notes,
                                  "fetch_seconds": round(time.monotonic() - started, 3)})
                    if code != 200:
                        wait = retry_after_seconds(r.headers.get("Retry-After"))
                        if code in (403, 429):
                            blocked += 1
                        if blocked >= limit:
                            pause = (max(pause_s, wait or 0), f"{blocked} blocked responses (HTTP {code})")
                        elif code in (429, 503) and (wait or code == 429):
                            pause = (wait or 300, f"HTTP {code}")
                        retry = code in (408, 429) or code >= 500
                        fail("retryable" if retry else "failed", code, f"HTTP {code}")
                except Skip as exc:
                    if exc.status == "stop":
                        release(conn, entry["entry_id"])
                        return
                    fail(exc.status, code, str(exc))
                except requests.RequestException as exc:
                    errors += 1
                    fail("retryable", None, f"{type(exc).__name__}: {exc}")
                    if errors >= limit:
                        pause = (pause_s, f"{errors} connection errors in a row")
                except Exception as exc:
                    fail("failed", code, f"{type(exc).__name__}: {exc}")
                if pause:
                    pause_domain(conn, domain, *pause)
                    return
    except Exception as exc:
        print(f"worker {domain} stopped: {type(exc).__name__}: {exc}", flush=True)
    finally:
        pipe.close_spider()


def run_round(cfg, conn, hosts, args, budget):
    maxa = collection_settings(cfg)["max_batch_attempts"]
    domains = [r[0] for r in conn.execute(
        f"SELECT domain FROM rss_entries WHERE {ELIGIBLE} GROUP BY domain ORDER BY count(*) DESC",
        {"maxa": maxa}).fetchall()]
    if not domains or budget["left"] <= 0:
        return 0
    batch_id = conn.execute("INSERT INTO scraping_batches (batch_size) VALUES (0) RETURNING batch_id").fetchone()[0]
    before, start = budget["claimed"], time.monotonic()
    first = snapshot(conn, cfg)["counted"]
    print(f"Batch {batch_id}: {len(domains)} websites, up to {args.threads} active at once")
    slots = threading.Semaphore(args.threads)
    threads = [threading.Thread(target=worker, args=(d, cfg, hosts, slots, batch_id, budget), daemon=True)
               for d in domains]
    interrupted = False
    try:
        for t in threads:
            t.start()
        last = 0.0
        while any(t.is_alive() for t in threads):
            time.sleep(0.5)
            if time.monotonic() - last >= 10:
                last = time.monotonic()
                s = snapshot(conn, cfg)
                rate = (s["counted"] - first) / max(last - start, 1) * 3600
                print(f"Success {s['counted']:,} | Pending {s['pending']:,} | Failed {s['failed']:,} | "
                      f"Active sites {sum(t.is_alive() for t in threads)} | {rate:,.0f} articles/hour", flush=True)
                if s["counted"] >= args.target:
                    STOP.set()
    except KeyboardInterrupt:
        interrupted = True
        print("\nStopping safely, please wait...")
        STOP.set()
    for t in threads:
        t.join(timeout=60)
    claimed = budget["claimed"] - before
    conn.execute("UPDATE scraping_batches SET batch_size=%s, entries_claimed=%s WHERE batch_id=%s",
                 (claimed, claimed, batch_id))
    finalize_batch(conn, cfg, batch_id, "interrupted" if interrupted else "completed",
                   "threaded run", burn_attempt=False)
    write_batch_report(cfg, batch_id, args.target)
    s = snapshot(conn, cfg)
    print(f"Batch {batch_id} done: {claimed} URLs, +{s['counted'] - first} counted articles in "
          f"{time.monotonic() - start:.0f}s. Total {s['counted']:,}")
    if interrupted:
        raise KeyboardInterrupt
    return claimed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--target", type=int, default=50000)
    ap.add_argument("--max-urls", type=int, default=10**9)
    ap.add_argument("--loop", action="store_true", help="refresh feeds and continue when the queue is empty")
    args = ap.parse_args()
    cfg = load_config()
    hosts = Hosts(cfg)
    budget = {"left": args.max_urls, "claimed": 0}
    with psycopg.connect(**get_db_settings(), autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
            raise SystemExit("Another scraper is already running. Stop it first.")
        recover(conn)
        prepare_queue(cfg)
        try:
            while not STOP.is_set() and budget["left"] > 0:
                if snapshot(conn, cfg)["counted"] >= args.target:
                    print("TARGET REACHED")
                    break
                run_round(cfg, conn, hosts, args, budget)
                if not args.loop or STOP.is_set() or budget["left"] <= 0:
                    break
                print("Queue finished. Refreshing feeds in 10 minutes (Ctrl+C to stop)...")
                time.sleep(600)
                from src.scraper.orchestrator import refresh_feeds
                refresh_feeds(cfg)
                prepare_queue(cfg)
                hosts = Hosts(cfg)            # re-read robots.txt
        except KeyboardInterrupt:
            STOP.set()
            print("Stopped. Run the same command to resume.")


if __name__ == "__main__":
    sys.exit(main())
    