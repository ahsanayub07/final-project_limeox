"""Builds article -> summary pairs from new_project_data/cleaned_articles.csv (input is never changed).

    python prepare_summarization.py
Outputs in summarization_data/: train.csv, validation.csv, test.csv, report.txt, removed_lines.csv
The reference summary is the article's 'description' field. Nothing is generated or invented.
"""
import argparse
import csv
import hashlib
import html
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

COLS = ["article_id", "title", "content", "description", "domain", "published_at",
        "original_url", "is_usable", "flag_near_duplicate"]
ENGLISH = set("the of and to in is that for was with it on as are be has have this from at".split())


def rows(path):
    for chunk in pd.read_csv(path, usecols=COLS, chunksize=5000, dtype=str, keep_default_na=False):
        yield from chunk[(chunk.is_usable == "t") & (chunk.flag_near_duplicate == "f")].itertuples(index=False)


def words(text):
    return re.findall(r"[^\W\d_]+", text.lower())


def english(text):
    w = words(text)
    return bool(w) and sum(x in ENGLISH for x in w) / len(w) >= 0.12


def norm(text):
    return " ".join(words(text))


def desc_key(text):
    return " ".join(text.lower().split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="new_project_data/cleaned_articles.csv")
    ap.add_argument("--out", default="summarization_data")
    ap.add_argument("--repeat-share", type=float, default=0.02)
    ap.add_argument("--repeat-min", type=int, default=100)
    ap.add_argument("--keep-copied", action="store_true",
                    help="keep summaries that are copied word for word from the article")
    a = ap.parse_args()

    # Pass 1: find lines (and descriptions) that repeat across many articles of one website
    line_counts, sizes, desc_counts = defaultdict(Counter), Counter(), Counter()
    for r in rows(a.input):
        sizes[r.domain] += 1
        line_counts[r.domain].update({x.strip() for x in r.content.split("\n") if 0 < len(x.strip()) <= 300})
        desc_counts[desc_key(r.description)] += 1
    junk = {d: {line: n for line, n in c.items() if n >= a.repeat_min and n / sizes[d] >= a.repeat_share}
            for d, c in line_counts.items()}
    del line_counts

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "removed_lines.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["domain", "articles_with_line", "removed_line"])
        for d, found in junk.items():
            w.writerows((d, n, line) for line, n in sorted(found.items(), key=lambda x: -x[1]))

    # Pass 2: clean, filter, split
    files = {s: open(out / f"{s}.csv", "w", newline="", encoding="utf-8") for s in ("train", "validation", "test")}
    writers = {s: csv.writer(f) for s, f in files.items()}
    for w in writers.values():
        w.writerow(["article_id", "domain", "published_at", "original_url", "title", "article", "summary"])
    stats, splits, domains, seen = Counter(), Counter(), Counter(), set()
    for r in rows(a.input):
        stats["input (usable, not near-duplicate)"] += 1
        kept = [x.strip() for x in r.content.split("\n")
                if x.strip() and x.strip() not in junk[r.domain]
                and not re.fullmatch(r"COMMENTS(\s*\(\d+\))?", x.strip())]
        article = "\n".join(kept)
        summary = re.sub(r"\s+", " ", re.sub(r"<[^<>]+>", " ", html.unescape(r.description))).strip()
        n_art, n_sum = len(article.split()), len(summary.split())
        if not english(article):
            reason = "likely not English or not normal text"
        elif n_art < 150:
            reason = "article under 150 words after removing repeated lines"
        elif n_art > 3000:
            reason = "article over 3000 words"
        elif not summary:
            reason = "no description"
        elif not 8 <= n_sum <= 80:
            reason = "description not 8-80 words"
        elif summary.endswith(("...", "…", "[…]", "[...]")):
            reason = "description is cut off"
        elif desc_counts[desc_key(r.description)] > 1:
            reason = "same description used by several articles"
        elif not english(summary) and not summary.isascii():
            reason = "description likely not English"
        elif not a.keep_copied and f" {norm(summary)} " in f" {norm(article)} ":
            reason = "description copied word for word from article"
        else:
            reason = None
        if reason is None:
            digest = hashlib.sha256(norm(article).encode()).digest()
            if digest in seen:
                reason = "duplicate article after cleaning"
            seen.add(digest)
        if reason:
            stats["removed: " + reason] += 1
            continue
        # same title -> same split, so recurring or repeated stories cannot leak between splits
        bucket = int(hashlib.sha256((desc_key(r.title) or r.article_id).encode()).hexdigest(), 16) % 10
        split = "test" if bucket == 0 else "validation" if bucket == 1 else "train"
        writers[split].writerow([r.article_id, r.domain, r.published_at, r.original_url, r.title, article, summary])
        splits[split] += 1
        domains[r.domain] += 1
    for f in files.values():
        f.close()

    total = sum(splits.values())
    report = [f"{k}: {v:,}" for k, v in stats.items()] + ["", f"FINAL PAIRS: {total:,}"]
    report += [f"  {s}: {splits[s]:,}" for s in files] + ["", "Pairs by website:"]
    report += [f"  {d}: {n:,} of {sizes[d]:,}" for d, n in domains.most_common()]
    report += ["", f"Repeated lines removed: {sum(map(len, junk.values()))} different lines (see removed_lines.csv)"]
    (out / "report.txt").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
    