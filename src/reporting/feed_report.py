"""Writes feed reports as JSON, CSV and Markdown. Every number comes from the real results."""
import json
from collections import Counter
from datetime import datetime
from urllib.parse import urlparse

import pandas as pd

from src.common.config import ROOT


def summarize_feed(result: dict) -> dict:
    entries = result["entries"]
    domains, google = Counter(), 0
    for e in entries:
        if e["link"]:
            d = urlparse(e["link"]).netloc.lower()
            domains[d] += 1
            if d.endswith("news.google.com"):
                google += 1
    return {
        "feed_name": result["feed_name"], "feed_type": result["feed_type"],
        "feed_url": result["feed_url"], "robots": result["robots"],
        "http_status": result["http_status"], "retry_after": result["retry_after"],
        "elapsed_seconds": result["elapsed_seconds"], "error": result["error"],
        "entries": len(entries),
        "with_link": sum(1 for e in entries if e["link"]),
        "with_title": sum(1 for e in entries if e["title"]),
        "with_published": sum(1 for e in entries if e["published_at"]),
        "with_description": sum(1 for e in entries if e["description"]),
        "with_source": sum(1 for e in entries if e["source_name"]),
        "google_news_links": google,
        "new_entries": result.get("new_entries"),
        "top_domains": dict(domains.most_common(5)),
        "status": "ok" if entries and not result["error"] else "problem",
    }


def write_report(results: list, mode: str) -> dict:
    rows = [summarize_feed(r) for r in results]
    all_domains = Counter()
    for r in results:
        for e in r["entries"]:
            if e["link"]:
                all_domains[urlparse(e["link"]).netloc.lower()] += 1
    unique_links = len({e["link"] for r in results for e in r["entries"] if e["link"]})
    new_total = sum(r["new_entries"] for r in rows if r["new_entries"] is not None) \
        if any(r["new_entries"] is not None for r in rows) else None
    summary = {
        "mode": mode,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "feeds_tested": len(rows),
        "feeds_ok": sum(1 for r in rows if r["status"] == "ok"),
        "feeds_with_problems": sum(1 for r in rows if r["status"] == "problem"),
        "total_entries_seen": sum(r["entries"] for r in rows),
        "unique_links_seen": unique_links,
        "google_news_links": sum(r["google_news_links"] for r in rows),
        "new_entries_saved": new_total,
        "distinct_link_domains": len(all_domains),
        "top_link_domains": dict(all_domains.most_common(15)),
    }

    out = ROOT / "reports" / "feed_reports"
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = out / f"{mode}_{stamp}"

    with open(f"{base}.json", "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "feeds": rows}, f, indent=2, ensure_ascii=False)

    df = pd.DataFrame(rows)
    df["top_domains"] = df["top_domains"].apply(lambda d: "; ".join(f"{k}={v}" for k, v in d.items()))
    df.to_csv(f"{base}.csv", index=False, encoding="utf-8-sig")

    lines = [f"# Feed report ({mode})", "", f"Created: {summary['created_at']}", "", "## Summary", ""]
    for k, v in summary.items():
        if k not in ("mode", "created_at", "top_link_domains"):
            lines.append(f"- {k}: {v}")
    lines += ["", "## Top link domains", ""]
    lines += [f"- {d}: {n}" for d, n in summary["top_link_domains"].items()]
    lines += ["", "## Per feed", "",
              "| Feed | Type | HTTP | Robots | Entries | Google links | New | Seconds | Status | Error |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['feed_name']} | {r['feed_type']} | {r['http_status']} | {r['robots']} | "
                     f"{r['entries']} | {r['google_news_links']} | {r['new_entries']} | "
                     f"{r['elapsed_seconds']} | {r['status']} | {r['error'] or ''} |")
    with open(f"{base}.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    summary["report_files"] = [str(base) + ext for ext in (".json", ".csv", ".md")]
    return summary