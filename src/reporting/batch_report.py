"""Batch and final reports (JSON, CSV, Markdown). Every number comes from database queries."""
import json
from datetime import datetime

import pandas as pd

from src.common.config import ROOT
from src.database.db import connect
from src.scraper.progress import counted_clause, snapshot


def _f(x):
    return round(float(x), 2) if x is not None else None


def _dict(conn, sql, params=()):
    return {str(k): v for k, v in conn.execute(sql, params).fetchall()}


def _write_files(folder, name, title, data):
    out = ROOT / folder
    out.mkdir(parents=True, exist_ok=True)
    base = out / name
    with open(f"{base}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    rows = []
    for k, v in data.items():
        if isinstance(v, dict):
            for kk, vv in v.items():
                rows.append((k, kk, json.dumps(vv, default=str) if isinstance(vv, (dict, list)) else vv))
        elif isinstance(v, list):
            rows.append((k, "", json.dumps(v, default=str)))
        else:
            rows.append(("summary", k, v))
    pd.DataFrame(rows, columns=["section", "key", "value"]).to_csv(f"{base}.csv", index=False, encoding="utf-8-sig")
    lines = [f"# {title}", ""]
    for k, v in data.items():
        if isinstance(v, dict):
            lines += ["", f"## {k}", ""] + ([f"- {kk}: {vv}" for kk, vv in v.items()] or ["- (none)"])
        elif isinstance(v, list):
            lines += ["", f"## {k}", ""] + [f"- {x}" for x in v]
        else:
            lines.append(f"- {k}: {v}")
    with open(f"{base}.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return [f"{base}.json", f"{base}.csv", f"{base}.md"]


def write_batch_report(cfg, batch_id, target):
    with connect() as conn:
        b = conn.execute("SELECT status, started_at, ended_at, entries_claimed, new_urls_since_last_batch "
                         "FROM scraping_batches WHERE batch_id=%s", (batch_id,)).fetchone()
        a = conn.execute(
            "SELECT count(*) FILTER (WHERE extraction_status='success'), "
            "count(*) FILTER (WHERE extraction_status='success' AND duplicate_status='unique'), "
            "count(*) FILTER (WHERE duplicate_status='exact_duplicate'), "
            "count(*) FILTER (WHERE duplicate_status='near_duplicate'), "
            "count(*) FILTER (WHERE extraction_status='incomplete'), "
            "avg(word_count) FILTER (WHERE extraction_status='success'), avg(fetch_seconds) "
            "FROM articles WHERE batch_id=%s", (batch_id,)).fetchone()
        failed_events = conn.execute("SELECT count(*) FROM failed_articles WHERE batch_id=%s", (batch_id,)).fetchone()[0]
        data = {
            "batch_id": batch_id, "batch_status": b[0], "started_at": b[1], "ended_at": b[2],
            "duration_seconds": _f((b[2] - b[1]).total_seconds()) if b[2] else None,
            "new_urls_discovered_since_previous_batch": b[4], "urls_attempted": b[3],
            "successful_articles_stored": a[0], "of_which_unique": a[1],
            "exact_duplicates": a[2], "near_duplicates": a[3], "incomplete_articles": a[4],
            "failed_attempts_logged": failed_events,
            "average_word_count_successful": _f(a[5]),
            "average_scraping_seconds_download_plus_extraction": _f(a[6]),
            "current_total_counted_successful": snapshot(conn, cfg)["counted"], "target": target,
            "url_status_after_batch": _dict(conn, "SELECT queue_status, count(*) FROM rss_entries "
                                            "WHERE batch_id=%s GROUP BY 1 ORDER BY 2 DESC", (batch_id,)),
            "failure_resulting_status": _dict(conn, "SELECT resulting_status, count(*) FROM failed_articles "
                                              "WHERE batch_id=%s GROUP BY 1", (batch_id,)),
            "extraction_methods": _dict(conn, "SELECT coalesce(extraction_method,'none'), count(*) FROM articles "
                                        "WHERE batch_id=%s GROUP BY 1 ORDER BY 2 DESC", (batch_id,)),
            "source_counts": _dict(conn, "SELECT coalesce(source_name,'(unknown)'), count(*) FROM articles "
                                   "WHERE batch_id=%s AND extraction_status='success' GROUP BY 1 ORDER BY 2 DESC",
                                   (batch_id,)),
            "domain_counts": _dict(conn, "SELECT domain, count(*) FROM articles WHERE batch_id=%s AND "
                                   "extraction_status='success' GROUP BY 1 ORDER BY 2 DESC", (batch_id,)),
            "http_error_counts": _dict(conn, "SELECT coalesce(http_status::text,'network/other'), count(*) "
                                       "FROM failed_articles WHERE batch_id=%s GROUP BY 1 ORDER BY 2 DESC",
                                       (batch_id,)),
            "retry_attempt_distribution": _dict(conn, "SELECT attempt_count, count(*) FROM rss_entries "
                                                "WHERE batch_id=%s GROUP BY 1 ORDER BY 1", (batch_id,)),
        }
    return _write_files("reports/batch_reports", f"batch_{batch_id:05d}", f"Batch {batch_id} report", data)


def write_final_report(cfg, target):
    tables = ["rss_feeds", "rss_entries", "articles", "scraping_batches", "failed_articles",
              "duplicate_groups", "scraping_logs", "domain_pauses"]
    with connect() as conn:
        snap = snapshot(conn, cfg)
        cc = counted_clause(cfg)
        one = lambda sql: conn.execute(sql).fetchone()[0]
        db_structure = {}
        for t in tables:
            cols = conn.execute("SELECT column_name, data_type FROM information_schema.columns "
                                "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position", (t,)).fetchall()
            db_structure[t] = {"rows": one(f"SELECT count(*) FROM {t}"), "columns": [f"{c} ({d})" for c, d in cols]}
        hours = one("SELECT coalesce(sum(extract(epoch FROM (ended_at - started_at))),0)/3600.0 FROM scraping_batches "
                    "WHERE ended_at IS NOT NULL")
        data = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "target": target, "counted_successful_articles": snap["counted"],
            "target_reached": snap["counted"] >= target,
            "shortfall": max(0, target - snap["counted"]),
            "rss_feeds_checked": one("SELECT count(*) FROM rss_feeds WHERE last_checked_at IS NOT NULL"),
            "rss_feeds_returning_entries": one("SELECT count(*) FROM rss_feeds WHERE last_entry_count > 0"),
            "rss_entries_collected": one("SELECT count(*) FROM rss_entries"),
            "unique_urls_discovered": one("SELECT count(DISTINCT url_hash) FROM rss_entries WHERE url_hash IS NOT NULL"),
            "scraping_attempts_total": one("SELECT coalesce(sum(attempt_count),0) FROM rss_entries"),
            "batches_run": one("SELECT count(*) FROM scraping_batches"),
            "successful_articles_all": one("SELECT count(*) FROM articles WHERE extraction_status='success'"),
            "incomplete_articles": snap["incomplete"], "failed_urls": snap["failed"],
            "retryable_urls_waiting": snap["retryable"], "pending_urls": snap["pending"],
            "excluded_urls": snap["excluded"],
            "exact_duplicates": snap["exact_dups"], "near_duplicates": snap["near_dups"],
            "duplicate_groups_rows": one("SELECT count(*) FROM duplicate_groups"),
            "average_word_count": _f(one(f"SELECT avg(word_count) FROM articles WHERE {cc}")),
            "average_scraping_seconds": _f(one("SELECT avg(fetch_seconds) FROM articles")),
            "total_batch_hours": _f(hours),
            "counted_articles_per_batch_hour": _f(snap["counted"] / hours) if hours and hours > 0 else None,
            "source_distribution_top30": _dict(conn, f"SELECT coalesce(source_name,'(unknown)'), count(*) FROM articles "
                                               f"WHERE {cc} GROUP BY 1 ORDER BY 2 DESC LIMIT 30"),
            "domain_distribution_top30": _dict(conn, f"SELECT domain, count(*) FROM articles WHERE {cc} "
                                               f"GROUP BY 1 ORDER BY 2 DESC LIMIT 30"),
            "http_error_counts": _dict(conn, "SELECT coalesce(http_status::text,'network/other'), count(*) "
                                       "FROM failed_articles GROUP BY 1 ORDER BY 2 DESC"),
            "extraction_methods": _dict(conn, "SELECT coalesce(extraction_method,'none'), count(*) FROM articles "
                                        "GROUP BY 1 ORDER BY 2 DESC"),
            "paused_domains": _dict(conn, "SELECT domain, reason FROM domain_pauses ORDER BY paused_until DESC"),
            "database_structure": db_structure,
            "known_limitations": [
                "Article supply depends on how many new items the permitted RSS feeds publish.",
                "Google News feeds are excluded (robots.txt disallows them).",
                "JavaScript-only pages are not rendered; no browser fallback is enabled.",
                "Paywalled or blocked pages are recorded as incomplete/failed and not bypassed.",
                "Publication time may be date-only when the page gives only a date; missing values stay NULL.",
                "Near-duplicate detection uses SimHash with threshold <= 3 bits (index is exact up to 3).",
                "Scraping time = download latency + extraction time per article.",
            ],
        }
    return _write_files("reports/final_report", "final_report", "Final scraping report", data)