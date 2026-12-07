"""Preprocessing: public.articles (raw, never changed) -> public.articles_cleaned.

Run from the project folder (the one containing .env):
    python preprocess.py --dry-run     # compute and report, write nothing to the database
    python preprocess.py               # create articles_cleaned
    python preprocess.py --replace     # rebuild; the old table is renamed to a backup, not deleted

Cleaning is deliberately light so the text stays suitable for transformer models:
case, punctuation, numbers and stop words are kept. Every raw row gets one cleaned row;
problems are marked with flag columns and nothing is deleted.
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from dotenv import find_dotenv, load_dotenv

TAG = re.compile(r"</?(?:a|p|br|div|span|em|strong|b|i|u|ul|ol|li|h[1-6]|img|figure|figcaption|"
                 r"blockquote|table|tr|td|th|script|style|iframe|sup|sub)(?:\s[^<>]*)?/?>", re.I)
INVISIBLE = re.compile(r"[​‎‏⁠﻿­]")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# A line is removed only if the WHOLE line matches, so sentences that merely mention these words stay.
BOILERPLATE = [re.compile(p, re.I) for p in (
    r"advertisement", r"story continues below( this)?( advertisement| ad)?\.?",
    r"(read more|read also|also read|see also|related|related stories|more on this story)\s*:?",
    r"(read more|read also|also read|see also)\s*:\s*[^.!?]{0,150}",
    r"(sign up|subscribe) (for|to) (our|the) [^.!?]{0,100}(newsletter|email|alerts?)[.!]?",
    r"(follow|like) us on [\w ,/&]{0,80}[.!]?",
    r"share (this )?(article|story)( on [\w ]+)?",
    r"(click|tap) here to [^.!?]{0,100}[.!]?",
    r"(copyright\s*)?(©|\(c\))\s*\d{4}[^!?]{0,150}", r"all rights reserved\.?",
)]
PAYWALL = re.compile(r"subscribe to (continue|read)|to continue reading|sign in to continue|"
                     r"create a free account to continue", re.I)


def clean_inline(value):
    """Cleans a single-line field. Missing stays None; nothing is invented."""
    if value is None:
        return None
    value = TAG.sub(" ", html.unescape(value))
    value = CONTROL.sub(" ", INVISIBLE.sub("", unicodedata.normalize("NFKC", value)))
    return re.sub(r"\s+", " ", value).strip() or None


def clean_body(text):
    """Returns (clean_text or None, number_of_lines_removed). Paragraph breaks are kept."""
    if not text:
        return None, 0
    text = html.unescape(text).replace("\r\n", "\n").replace("\r", "\n")
    kept, removed, previous = [], 0, None
    for raw in text.split("\n"):
        line = clean_inline(raw)
        if line is None:
            continue
        is_repeat = line == previous and len(line.split()) >= 5
        if is_repeat or any(p.fullmatch(line) for p in BOILERPLATE):
            removed += 1
            continue
        kept.append(line)
        previous = line
    return ("\n".join(kept) or None), removed


def mostly_non_latin(text):
    """Rough script check only. It does NOT detect other Latin-script languages (e.g. French)."""
    letters = [c for c in text[:5000] if c.isalpha()]
    if not letters:
        return False
    return sum(ord(c) < 0x250 for c in letters) / len(letters) < 0.8


def process(row, min_words, seen, now):
    title = clean_inline(row["title"])
    body, removed = clean_body(row["content"])
    words = len(body.split()) if body else 0
    digest = hashlib.sha256(re.sub(r"\s+", " ", body).lower().encode()).hexdigest() if body else None
    published = row["published_at"]
    flags = {
        "flag_not_successful": row["extraction_status"] != "success",
        "flag_missing_title": title is None,
        "flag_missing_content": body is None,
        "flag_too_short": words < min_words,
        "flag_missing_author": clean_inline(row["author"]) is None,
        "flag_missing_date": published is None,
        "flag_future_date": published is not None and published > now + timedelta(days=2),
        "flag_mostly_non_latin": bool(body) and mostly_non_latin(body),
        "flag_possible_paywall": bool(body) and words < 400 and bool(PAYWALL.search(body)),
        "flag_possible_live_blog": bool(re.search(r"\b(live updates?|as it happened)\b|\blive:|[–—-] live$",
                                                  title or "", re.I)),
        "flag_near_duplicate": row["duplicate_status"] == "near_duplicate",
        "flag_exact_duplicate": row["duplicate_status"] in ("exact_duplicate", "url_duplicate"),
    }
    blocking = ["flag_not_successful", "flag_missing_title", "flag_missing_content", "flag_too_short",
                "flag_mostly_non_latin", "flag_possible_paywall", "flag_exact_duplicate"]
    # Texts can become identical only after cleaning. The first USABLE copy is the one kept.
    duplicate_of = None
    if digest and not any(flags[f] for f in blocking):
        if digest in seen:
            duplicate_of = seen[digest]
            flags["flag_exact_duplicate"] = True
        else:
            seen[digest] = row["article_id"]
    reasons = [f[5:] for f in blocking if flags[f]]
    return {
        "article_id": row["article_id"], "title": title, "content": body,
        "author": clean_inline(row["author"]), "description": clean_inline(row["description"]),
        "source_name": clean_inline(row["source_name"]), "domain": row["domain"],
        "original_url": row["original_url"], "published_at": published, "scraped_at": row["scraped_at"],
        "word_count_raw": row["word_count"], "word_count_clean": words,
        "boilerplate_lines_removed": removed, "clean_content_hash": digest,
        "cleaned_duplicate_of": duplicate_of, **flags,
        "is_usable": not reasons, "exclusion_reasons": ";".join(reasons) or None,
    }


TYPES = {"article_id": "BIGINT PRIMARY KEY", "published_at": "TIMESTAMPTZ", "scraped_at": "TIMESTAMPTZ",
         "word_count_raw": "INTEGER", "word_count_clean": "INTEGER", "boilerplate_lines_removed": "INTEGER",
         "cleaned_duplicate_of": "BIGINT"}
RAW_COLUMNS = ("article_id, title, content, author, description, source_name, domain, original_url, "
               "published_at, scraped_at, word_count, extraction_status, duplicate_status")


def column_type(name):
    if name in TYPES:
        return TYPES[name]
    return "BOOLEAN NOT NULL" if name.startswith(("flag_", "is_")) else "TEXT"


def connect():
    load_dotenv(find_dotenv(usecwd=True))
    if not os.getenv("DB_PASSWORD") or not os.getenv("DB_NAME") or not os.getenv("DB_USER"):
        raise SystemExit("DB settings missing. Run this from the project folder that contains .env.")
    return psycopg.connect(host=os.getenv("DB_HOST", "localhost"), port=os.getenv("DB_PORT", "5432"),
                           dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
                           password=os.getenv("DB_PASSWORD"), connect_timeout=10)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--min-words", type=int, default=150)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--report-dir", default="reports/preprocessing")
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    stats, reasons, usable_domains, seen = Counter(), Counter(), Counter(), {}
    words_usable = 0

    with connect() as conn:        # one transaction: it all succeeds or nothing changes
        exists = conn.execute("SELECT to_regclass('public.articles_cleaned') IS NOT NULL").fetchone()[0]
        if exists and not args.dry_run:
            if not args.replace:
                raise SystemExit("articles_cleaned already exists. Use --replace (the old one is kept as a backup).")
            backup = f"articles_cleaned_backup_{datetime.now():%Y%m%d_%H%M%S}"
            conn.execute(f"ALTER TABLE public.articles_cleaned RENAME TO {backup}")
            # the primary key index keeps its old name, so rename it too
            conn.execute(f"ALTER INDEX IF EXISTS public.articles_cleaned_pkey RENAME TO {backup}_pkey")
            print("Old table kept as", backup)

        insert, created, buffer = None, False, []
        with conn.cursor(name="raw_reader") as reader, conn.cursor() as writer:
            reader.itersize = 500
            reader.execute(f"SELECT {RAW_COLUMNS} FROM public.articles ORDER BY article_id")
            names = None
            for values in reader:
                names = names or [d.name for d in reader.description]
                rec = process(dict(zip(names, values)), args.min_words, seen, now)
                stats["rows"] += 1
                stats.update(k for k, v in rec.items() if k.startswith("flag_") and v)
                stats["rows_with_boilerplate_removed"] += rec["boilerplate_lines_removed"] > 0
                if rec["is_usable"]:
                    stats["usable"] += 1
                    words_usable += rec["word_count_clean"]
                    usable_domains[rec["domain"]] += 1
                else:
                    reasons.update(rec["exclusion_reasons"].split(";"))
                if args.dry_run:
                    continue
                if not created:
                    cols = list(rec)
                    writer.execute("CREATE TABLE public.articles_cleaned (" +
                                   ", ".join(f"{c} {column_type(c)}" for c in cols) + ")")
                    insert = (f"INSERT INTO public.articles_cleaned ({', '.join(cols)}) VALUES "
                              f"({', '.join(['%s'] * len(cols))})")
                    created = True
                buffer.append(list(rec.values()))
                if len(buffer) >= 500:
                    writer.executemany(insert, buffer)
                    buffer.clear()
                    print(f"  processed {stats['rows']:,}", flush=True)
            if buffer:
                writer.executemany(insert, buffer)
        if stats["rows"] == 0:
            raise SystemExit("public.articles is empty. Check DB_NAME in .env. Nothing was changed.")
        if not args.dry_run:
            saved = conn.execute("SELECT count(*) FROM public.articles_cleaned").fetchone()[0]
            if saved != stats["rows"]:
                raise SystemExit(f"Count mismatch ({saved} vs {stats['rows']}). Rolled back.")

    report = {
        "created_at": datetime.now().isoformat(timespec="seconds"), "dry_run": args.dry_run,
        "min_words": args.min_words, "raw_rows": stats["rows"], "usable_rows": stats["usable"],
        "not_usable_rows": stats["rows"] - stats["usable"],
        "average_words_usable": round(words_usable / stats["usable"], 1) if stats["usable"] else None,
        "rows_with_boilerplate_removed": stats["rows_with_boilerplate_removed"],
        "exclusion_reasons (a row can have several)": dict(reasons.most_common()),
        "flag_counts": {k: v for k, v in sorted(stats.items()) if k.startswith("flag_")},
        "usable_by_domain": dict(usable_domains.most_common()),
    }
    out = Path(args.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = "dry_run_report" if args.dry_run else "preprocessing_report"
    (out / f"{name}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = ["# Preprocessing report", ""]
    for key, value in report.items():
        if isinstance(value, dict):
            lines += ["", f"## {key}", ""] + [f"- {k}: {v}" for k, v in value.items()]
        else:
            lines.append(f"- {key}: {value}")
    (out / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("DRY RUN: database unchanged." if args.dry_run else "DONE: articles_cleaned created.")


if __name__ == "__main__":
    sys.exit(main())
    