"""Summarize article descriptions with the Gemini API and write a project report.

Run (from D:\\transformer project, with the .venv active):
  python summarize_descriptions.py --limit 50     small test, then look at the samples
  python summarize_descriptions.py                all remaining articles (safe to stop and resume)
  python summarize_descriptions.py --report       only write the report, no API calls

Rules:
  - The API key is read from .env (GEMINI_API_KEY). It is never printed.
  - Only articles with is_usable = true and not flagged near-duplicate are summarized.
  - Results go into a NEW table, article_summaries. Existing tables are never changed.
  - Every number in the report comes from the database.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
MIN_DESC_WORDS = 5       # shorter descriptions are skipped
MAX_DESC_WORDS = 150     # longer descriptions are cut to this many words
MAX_SUMMARY_WORDS = 40   # a longer summary is treated as invalid
REPORT_DIR = Path("reports") / "summarization_api"

# Publisher home country (NOT the topic of the article). Unlisted domains show as "Not mapped".
COUNTRY = {
    "sciencedaily.com": "USA", "cnbc.com": "USA", "techcrunch.com": "USA",
    "cbsnews.com": "USA", "theverge.com": "USA", "npr.org": "USA", "arstechnica.com": "USA",
    "bbc.com": "United Kingdom", "bbc.co.uk": "United Kingdom",
    "theguardian.com": "United Kingdom", "news.sky.com": "United Kingdom",
    "tribune.com.pk": "Pakistan", "dawn.com": "Pakistan", "epaper.dawn.com": "Pakistan",
    "abc.net.au": "Australia", "france24.com": "France", "dw.com": "Germany",
    "aljazeera.com": "Qatar", "thehindu.com": "India", "timesofindia.indiatimes.com": "India",
}


class StopRun(Exception):
    """Stop the run cleanly. Everything saved so far stays saved."""


# ---------- small pure helpers (tested without a database) ----------
def count_words(text):
    return len((text or "").split())


def build_prompt(items):
    """items = [(local_id, title, description), ...]"""
    lines = [
        "You write very short, simple news summaries.",
        "For each numbered item below, rewrite its description as ONE simple English sentence "
        "of at most 25 words.",
        "Use only facts that are in the item. Do not add anything new. "
        "The title is only for context. If the item is not in English, translate it.",
        'Reply with ONLY a JSON array, one object per item, like [{"id": 1, "summary": "..."}]. '
        "No other text.",
        "",
    ]
    for local_id, title, desc in items:
        lines.append(f"Item {local_id}")
        lines.append(f"Title: {(title or '').strip()}")
        lines.append(f"Description: {desc}")
        lines.append("")
    return "\n".join(lines)


def parse_reply(text, expected_ids):
    """Return {id: summary} for valid items. Reasoning text before the JSON is ignored.
    Raises ValueError if no JSON array of objects is found."""
    text = text or ""
    decoder = json.JSONDecoder()
    starts = [m.start() for m in re.finditer(r"\[\s*\{", text)]
    data = None
    for pos in reversed(starts):
        try:
            candidate, _ = decoder.raw_decode(text, pos)
        except ValueError:
            continue
        if isinstance(candidate, list):
            data = candidate
            break
    if data is None:
        raise ValueError("no JSON array in the reply")
    good = {}
    for obj in data:
        if not isinstance(obj, dict):
            continue
        try:
            item_id = int(obj.get("id"))
        except (TypeError, ValueError):
            continue
        summary = obj.get("summary")
        if item_id not in expected_ids or not isinstance(summary, str):
            continue
        summary = re.sub(r"\s+", " ", summary).strip()
        if summary and count_words(summary) <= MAX_SUMMARY_WORDS:
            good[item_id] = summary
    return good


def retry_delay_seconds(body):
    m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', body or "")
    return float(m.group(1)) + 1 if m else 60.0


def is_daily_quota(body):
    return "PerDay" in (body or "") or "per day" in (body or "").lower()


def country_of(domain):
    d = (domain or "").lower()
    if d.startswith("www."):
        d = d[4:]
    return COUNTRY.get(d, "Not mapped")


# ---------- API ----------
def call_api(session, key, model, prompt):
    url = f"{API_BASE}/models/{model}:generateContent"
    headers = {"x-goog-api-key": key}
    config = {"temperature": 0.2, "maxOutputTokens": 8192}
    if model.startswith("gemini"):
        config["responseMimeType"] = "application/json"
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": config}
    for attempt in range(6):
        try:
            r = session.post(url, headers=headers, json=body, timeout=120)
        except requests.RequestException as exc:
            wait = min(30 * 2 ** attempt, 300)
            print(f"  network problem ({type(exc).__name__}); waiting {wait}s", flush=True)
            time.sleep(wait)
            continue
        if r.status_code == 200:
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts if not p.get("thought"))
            except (KeyError, IndexError, ValueError):
                return ""  # blocked or empty reply; the items will be marked failed
        if r.status_code == 429:
            if is_daily_quota(r.text):
                raise StopRun("Daily limit reached. Nothing is lost. Run the same command again "
                              "tomorrow and it will continue.")
            wait = retry_delay_seconds(r.text)
            print(f"  per-minute limit; waiting {wait:.0f}s", flush=True)
            time.sleep(wait)
            continue
        if r.status_code in (500, 502, 503, 504):
            wait = min(30 * 2 ** attempt, 300)
            print(f"  server busy (HTTP {r.status_code}); waiting {wait}s", flush=True)
            time.sleep(wait)
            continue
        raise StopRun(f"HTTP {r.status_code} from the API: {r.text[:300]}")
    raise StopRun("The API kept failing. Try again later or use --model with another model.")


# ---------- database ----------
def ensure_table(c):
    row = c.execute(
        "SELECT data_type FROM information_schema.columns WHERE table_schema='public' "
        "AND table_name='articles' AND column_name='article_id'").fetchone()
    if not row:
        raise StopRun("public.articles has no article_id column. Nothing was changed.")
    has = c.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
        "AND table_name='articles_cleaned' AND column_name='article_id'").fetchone()
    if not has:
        cols = [r[0] for r in c.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' "
            "AND table_name='articles_cleaned' ORDER BY ordinal_position").fetchall()]
        raise StopRun(f"articles_cleaned has no article_id column. Its columns: {cols}")
    c.execute(
        f"CREATE TABLE IF NOT EXISTS public.article_summaries ("
        f"article_id {row[0]} PRIMARY KEY, summary TEXT, model TEXT, "
        f"status TEXT NOT NULL, reason TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now())")


def fetch_pending(c, n, retry_failed, last_id):
    where_retry = "(s.article_id IS NULL OR s.status = 'failed')" if retry_failed \
        else "s.article_id IS NULL"
    sql = ("SELECT a.article_id, a.title, a.description, a.domain FROM public.articles a "
           "JOIN public.articles_cleaned c ON c.article_id = a.article_id "
           "LEFT JOIN public.article_summaries s ON s.article_id = a.article_id "
           "WHERE COALESCE(c.is_usable, false) AND NOT COALESCE(c.flag_near_duplicate, false) "
           f"AND {where_retry} ")
    params = []
    if last_id is not None:
        sql += "AND a.article_id > %s "
        params.append(last_id)
    sql += "ORDER BY a.article_id LIMIT %s"
    params.append(n)
    return c.execute(sql, params).fetchall()


def save_rows(c, rows):
    """rows = [(article_id, summary, model, status, reason)]"""
    for r in rows:
        c.execute(
            "INSERT INTO public.article_summaries (article_id, summary, model, status, reason) "
            "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (article_id) DO UPDATE SET "
            "summary=EXCLUDED.summary, model=EXCLUDED.model, status=EXCLUDED.status, "
            "reason=EXCLUDED.reason, created_at=now()", r)


def run_summaries(args):
    from dotenv import load_dotenv
    from src.database.db import connect
    load_dotenv()
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise StopRun("GEMINI_API_KEY is missing in .env")
    with connect() as c:
        ensure_table(c)
    session = requests.Session()
    counts = {"done": 0, "failed": 0, "skipped": 0}
    shown = []
    last_id, handled, last_call = None, 0, 0.0
    gap = 60.0 / max(args.rpm, 0.1)
    try:
        while True:
            n = args.batch if not args.limit else min(args.batch, args.limit - handled)
            if n <= 0:
                break
            with connect() as c:
                rows = fetch_pending(c, n, args.retry_failed, last_id)
            if not rows:
                break
            last_id = rows[-1][0]
            handled += len(rows)
            out, todo, meta = [], [], {}
            for article_id, title, desc, domain in rows:
                w = count_words(desc)
                if w < MIN_DESC_WORDS:
                    out.append((article_id, None, args.model, "skipped",
                                "no description" if w == 0 else "description too short"))
                    counts["skipped"] += 1
                    continue
                if w > MAX_DESC_WORDS:
                    desc = " ".join(desc.split()[:MAX_DESC_WORDS])
                local = len(todo) + 1
                todo.append((local, title, desc))
                meta[local] = (article_id, title, desc, domain)
            if todo:
                wait = gap - (time.time() - last_call)
                if wait > 0:
                    time.sleep(wait)
                last_call = time.time()
                reply = call_api(session, key, args.model, build_prompt(todo))
                try:
                    good = parse_reply(reply, set(meta))
                    fail_reason = "model gave no valid summary for this item"
                except ValueError:
                    good, fail_reason = {}, "model reply was not valid JSON"
                for local, (article_id, title, desc, domain) in meta.items():
                    if local in good:
                        out.append((article_id, good[local], args.model, "done", None))
                        counts["done"] += 1
                        if len(shown) < 8:
                            shown.append((domain, title, desc, good[local]))
                    else:
                        out.append((article_id, None, args.model, "failed", fail_reason))
                        counts["failed"] += 1
            with connect() as c:
                save_rows(c, out)
            print(f"handled {handled:,} | done {counts['done']:,} | failed {counts['failed']:,} "
                  f"| skipped {counts['skipped']:,}", flush=True)
    except KeyboardInterrupt:
        print("\nStopped by you. Everything saved so far is kept. Run again to continue.")
    except StopRun as exc:
        print(f"\nSTOPPED: {exc}")
    print(f"\nThis run: done {counts['done']:,}, failed {counts['failed']:,}, "
          f"skipped {counts['skipped']:,}")
    if shown:
        print("\nSamples from this run (read them, they are AI-written):")
        for domain, title, desc, summ in shown:
            print(f"- [{domain}] {title}\n    DESCRIPTION: {desc}\n    SUMMARY:     {summ}")


# ---------- report ----------
def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for r in rows:
        out.append("| " + " | ".join(f"{x:,}" if isinstance(x, int) else str(x) for x in r) + " |")
    return "\n".join(out)


def build_report():
    from src.database.db import connect
    data = {"created_at": datetime.now().isoformat(timespec="seconds")}
    with connect() as c:
        data["raw_rows"] = c.execute("SELECT count(*) FROM public.articles").fetchone()[0]
        data["by_extraction_status"] = c.execute(
            "SELECT COALESCE(extraction_status,'(empty)'), count(*) FROM public.articles "
            "GROUP BY 1 ORDER BY 2 DESC").fetchall()
        data["by_duplicate_status"] = c.execute(
            "SELECT COALESCE(duplicate_status,'(empty)'), count(*) FROM public.articles "
            "GROUP BY 1 ORDER BY 2 DESC").fetchall()
        cl = c.execute(
            "SELECT count(*), count(*) FILTER (WHERE is_usable IS TRUE), "
            "count(*) FILTER (WHERE is_usable IS NOT TRUE) FROM public.articles_cleaned").fetchone()
        data["cleaned_rows"], data["usable"], data["not_usable"] = cl
        flag_cols = [r[0] for r in c.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' "
            "AND table_name='articles_cleaned' AND column_name LIKE 'flag\\_%' "
            "ORDER BY column_name").fetchall()]
        data["flags"] = []
        if flag_cols:
            sel = ", ".join(f'count(*) FILTER (WHERE "{f}" IS TRUE)' for f in flag_cols)
            vals = c.execute(f"SELECT {sel} FROM public.articles_cleaned").fetchone()
            data["flags"] = list(zip(flag_cols, vals))
        data["usable_by_domain"] = c.execute(
            "SELECT a.domain, count(*) FROM public.articles a JOIN public.articles_cleaned c "
            "ON c.article_id = a.article_id WHERE c.is_usable IS TRUE GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()
        data["eligible"] = c.execute(
            "SELECT count(*) FROM public.articles_cleaned WHERE is_usable IS TRUE "
            "AND flag_near_duplicate IS NOT TRUE").fetchone()[0]
        exists = c.execute("SELECT to_regclass('public.article_summaries')").fetchone()[0]
        data["summaries_started"] = bool(exists)
        data["summary_status"], data["summary_reasons"], data["summary_models"] = [], [], []
        data["avg_summary_words"], data["samples"] = None, []
        if exists:
            data["summary_status"] = c.execute(
                "SELECT status, count(*) FROM public.article_summaries GROUP BY 1 ORDER BY 2 DESC"
            ).fetchall()
            data["summary_reasons"] = c.execute(
                "SELECT status, COALESCE(reason,''), count(*) FROM public.article_summaries "
                "WHERE status <> 'done' GROUP BY 1,2 ORDER BY 3 DESC").fetchall()
            data["summary_models"] = c.execute(
                "SELECT COALESCE(model,''), count(*) FROM public.article_summaries "
                "WHERE status = 'done' GROUP BY 1 ORDER BY 2 DESC").fetchall()
            avg = c.execute(
                "SELECT avg(array_length(regexp_split_to_array(trim(summary), '\\s+'), 1)) "
                "FROM public.article_summaries WHERE status = 'done'").fetchone()[0]
            data["avg_summary_words"] = round(float(avg), 1) if avg is not None else None
            data["samples"] = c.execute(
                "SELECT a.article_id, a.domain, a.title, a.description, s.summary "
                "FROM public.article_summaries s JOIN public.articles a "
                "ON a.article_id = s.article_id WHERE s.status = 'done' "
                "ORDER BY random() LIMIT 50").fetchall()
    country = {}
    for dom, n in data["usable_by_domain"]:
        country[country_of(dom)] = country.get(country_of(dom), 0) + n
    data["usable_by_country"] = sorted(country.items(), key=lambda x: -x[1])
    return data


def write_report():
    d = build_report()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    done = dict(d["summary_status"]).get("done", 0)
    lines = [
        "# Scraping and summarization report",
        f"Created: {d['created_at']}. All numbers come from the database.", "",
        "## Scraping",
        f"- Rows stored in `articles`: **{d['raw_rows']:,}** (includes failed, incomplete and excluded rows).", "",
        md_table(["extraction_status", "rows"], d["by_extraction_status"]), "",
        md_table(["duplicate_status", "rows"], d["by_duplicate_status"]), "",
        "## Cleaning (nothing was deleted; rows are only marked)",
        f"- Rows checked: **{d['cleaned_rows']:,}**",
        f"- Usable: **{d['usable']:,}**",
        f"- Not usable: **{d['not_usable']:,}** (one row can have several reasons)", "",
        md_table(["flag", "rows"], d["flags"]), "",
        "## Usable articles by publisher country (home country of the publisher, not the news topic)",
        md_table(["country", "usable articles"], d["usable_by_country"]), "",
        md_table(["website", "usable articles"], d["usable_by_domain"]), "",
        "## Summaries (AI-generated, not checked by a person)",
        f"- Eligible for summarizing (usable and not a near-duplicate): **{d['eligible']:,}**",
    ]
    if d["summaries_started"]:
        lines += [f"- Summaries done: **{done:,}**",
                  f"- Average summary length: {d['avg_summary_words']} words", "",
                  md_table(["status", "rows"], d["summary_status"]), ""]
        if d["summary_reasons"]:
            lines += [md_table(["status", "reason", "rows"], d["summary_reasons"]), ""]
        lines += [md_table(["model", "summaries"], d["summary_models"]), ""]
    else:
        lines += ["- Summarization has not been run yet.", ""]
    lines += ["## Notes",
              "- Summaries were written by an AI model from the article description. "
              "They can contain mistakes. Check the samples file before using them.",
              "- Description text was sent to the Google Gemini API.",
              "- Some usable articles are not English (for example many France24 pages)."]
    (REPORT_DIR / "report.md").write_text("\n".join(lines), encoding="utf-8")
    d_json = {k: v for k, v in d.items() if k != "samples"}
    (REPORT_DIR / "report.json").write_text(
        json.dumps(d_json, indent=2, default=str), encoding="utf-8")
    with open(REPORT_DIR / "report.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["section", "name", "value"])
        w.writerow(["scraping", "rows_in_articles", d["raw_rows"]])
        for k, v in d["by_extraction_status"]:
            w.writerow(["extraction_status", k, v])
        for k, v in d["by_duplicate_status"]:
            w.writerow(["duplicate_status", k, v])
        w.writerow(["cleaning", "usable", d["usable"]])
        w.writerow(["cleaning", "not_usable", d["not_usable"]])
        for k, v in d["flags"]:
            w.writerow(["flag", k, v])
        for k, v in d["usable_by_country"]:
            w.writerow(["usable_by_country", k, v])
        for k, v in d["usable_by_domain"]:
            w.writerow(["usable_by_domain", k, v])
        w.writerow(["summaries", "eligible", d["eligible"]])
        for k, v in d["summary_status"]:
            w.writerow(["summary_status", k, v])
    if d["samples"]:
        with open(REPORT_DIR / "samples.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["article_id", "domain", "title", "description", "summary"])
            w.writerows(d["samples"])
    print("Report files:")
    for name in ("report.md", "report.json", "report.csv", "samples.csv"):
        p = REPORT_DIR / name
        if p.exists():
            print("  ", p.resolve())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-3.5-flash-lite")
    ap.add_argument("--batch", type=int, default=25, help="descriptions per API request")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many articles (test)")
    ap.add_argument("--rpm", type=float, default=8, help="max API requests per minute")
    ap.add_argument("--retry-failed", action="store_true", help="try failed rows again")
    ap.add_argument("--report", action="store_true", help="only write the report")
    args = ap.parse_args()
    try:
        if not args.report:
            run_summaries(args)
        write_report()
    except StopRun as exc:
        sys.exit(f"STOP: {exc}")


if __name__ == "__main__":
    main()

    