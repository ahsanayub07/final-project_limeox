"""Command line entry point.  Usage:  python -m src.cli <command>
Commands: check-feeds | init-db | discover | stats
"""
import argparse
import sys
import time
from collections import Counter
from urllib.parse import urlparse

import requests

from src.common.config import load_config
from src.reporting.feed_report import write_report
from src.rss.collector import RobotsChecker, fetch_feed
from src.rss.feeds import load_feeds


def _session(cfg):
    s = requests.Session()
    s.headers.update({
        "User-Agent": cfg["scraper"]["user_agent"],
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
    })
    return s


def _rss_settings(cfg):
    d = {"connect_timeout": 10, "read_timeout": 30, "delay_between_feeds": 2, "max_entries_per_feed": 200}
    d.update(cfg.get("rss") or {})
    return d


def _fetch_all(cfg, include_disabled, conn=None):
    from src.rss import store  # imported here so check-feeds never needs the database

    if "your-email@example.com" in cfg["scraper"]["user_agent"]:
        print("WARNING: user_agent in config.yaml still has the placeholder email.")
    feeds = load_feeds(cfg, include_disabled)
    rss = _rss_settings(cfg)
    session = _session(cfg)
    robots = RobotsChecker(session, cfg["scraper"]["user_agent"], (rss["connect_timeout"], rss["read_timeout"]))
    max_blocked = cfg["scraper"].get("pause_after_blocked_responses", 3)
    blocked, results = Counter(), []

    for i, feed in enumerate(feeds, 1):
        host = urlparse(feed["url"]).netloc
        if blocked[host] >= max_blocked:
            result = {"feed_name": feed["name"], "feed_url": feed["url"], "feed_type": feed["type"],
                      "robots": None, "http_status": None, "retry_after": None, "elapsed_seconds": 0,
                      "error": f"skipped: {host} returned 403/429 {blocked[host]} times", "bozo": None, "entries": []}
        else:
            result = fetch_feed(feed, session, robots, rss)
            if result["http_status"] in (403, 429):
                blocked[host] += 1
        if conn is not None:
            feed_id = store.upsert_feed(conn, result)
            result["new_entries"] = store.insert_entries(conn, feed_id, feed["url"], result["entries"])
            conn.commit()
        results.append(result)
        print(f"[{i:>2}/{len(feeds)}] {feed['name'][:38]:<38} http={result['http_status']} "
              f"robots={result['robots']} entries={len(result['entries'])} "
              f"new={result.get('new_entries', '-')} {result['error'] or ''}")
        if i < len(feeds):
            time.sleep(rss["delay_between_feeds"])
    return results


def cmd_check_feeds(cfg):
    results = _fetch_all(cfg, include_disabled=True)
    print_summary(write_report(results, "feedcheck"))


def cmd_discover(cfg):
    from src.database.db import connect
    with connect() as conn:
        results = _fetch_all(cfg, include_disabled=False, conn=conn)
    print_summary(write_report(results, "discover"))


def cmd_init_db(cfg):
    from src.database.db import connect, run_sql_file
    run_sql_file("sql/001_rss_tables.sql")
    with connect() as conn:
        rows = conn.execute("SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema='public' ORDER BY 1").fetchall()
    print("Tables in database:", [r[0] for r in rows])


def cmd_stats(cfg):
    from src.database.db import connect
    with connect() as conn:
        print("Feeds in database:   ", conn.execute("SELECT count(*) FROM rss_feeds").fetchone()[0])
        print("RSS entries stored:  ", conn.execute("SELECT count(*) FROM rss_entries").fetchone()[0])
        print("Entries by status:   ", conn.execute(
            "SELECT queue_status, count(*) FROM rss_entries GROUP BY 1 ORDER BY 2 DESC").fetchall())
        print("Top 10 link domains: ")
        for d, n in conn.execute("SELECT substring(entry_link from '://([^/]+)') AS d, count(*) "
                                 "FROM rss_entries GROUP BY 1 ORDER BY 2 DESC LIMIT 10").fetchall():
            print(f"   {d}: {n}")


def print_summary(s):
    print("\n===== SUMMARY =====")
    for k, v in s.items():
        if k not in ("top_link_domains", "report_files"):
            print(f"{k}: {v}")
    print("Report files:")
    for f in s["report_files"]:
        print("  ", f)


def cmd_init_db_all(cfg):
    from src.database.db import connect, run_sql_file
    run_sql_file("sql/001_rss_tables.sql")
    run_sql_file("sql/002_articles.sql")
    with connect() as conn:
        rows = conn.execute("SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema='public' ORDER BY 1").fetchall()
    print("Tables in database:", [r[0] for r in rows])


def cmd_prepare(cfg):
    from src.scraper.queue import prepare_queue
    print(prepare_queue(cfg))


def cmd_status(cfg):
    from src.scraper.progress import print_status
    print_status(cfg)


def cmd_verify(cfg):
    from src.reporting.verify import run
    run(cfg)


def cmd_final_report(cfg, args):
    from src.reporting.batch_report import write_final_report
    target = args.target or cfg["project"]["target_article_count"]
    print("Final report files:")
    for f in write_final_report(cfg, target):
        print("  ", f)


def cmd_scrape(cfg, args):
    from src.scraper.orchestrator import run_collection
    batch_size = args.batch_size or cfg["batch"]["size"]
    refresh, wait, max_batches = (not args.no_refresh), (not args.no_wait), args.max_batches
    if args.pilot:      # pilot: one batch, at most 50 URLs, no feed refresh, no waiting
        batch_size, max_batches, refresh, wait = min(batch_size, 50), 1, False, False
    target = args.target or cfg["project"]["target_article_count"]
    return run_collection(cfg, target, max_batches, batch_size, refresh, wait)


def main():
    parser = argparse.ArgumentParser(description="News scraping project")
    parser.add_argument("command", choices=["check-feeds", "init-db", "discover", "stats", "prepare",
                                            "scrape", "status", "verify", "final-report"])
    parser.add_argument("--target", type=int, help="total counted successful articles to reach")
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--max-batches", type=int)
    parser.add_argument("--pilot", action="store_true", help="one batch of at most 50 URLs")
    parser.add_argument("--no-refresh", action="store_true", help="do not refresh RSS feeds")
    parser.add_argument("--no-wait", action="store_true", help="stop when the queue is empty")
    args = parser.parse_args()
    cfg = load_config()
    if args.command == "scrape":
        return cmd_scrape(cfg, args)
    if args.command == "final-report":
        return cmd_final_report(cfg, args)
    {"check-feeds": cmd_check_feeds, "init-db": cmd_init_db_all, "discover": cmd_discover,
     "stats": cmd_stats, "prepare": cmd_prepare, "status": cmd_status, "verify": cmd_verify}[args.command](cfg)


if __name__ == "__main__":
    sys.exit(main())