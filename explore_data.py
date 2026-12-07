"""Data exploration. Reads new_project_data/cleaned_articles.csv (never changes it).

    python explore_data.py
Keeps usable, non-near-duplicate rows. Writes reports/eda/eda_report.md and review_samples.md.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

COLS = ["article_id", "title", "content", "domain", "published_at", "word_count_clean",
        "original_url", "is_usable", "flag_near_duplicate"]


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return out + ["| " + " | ".join(str(x).replace("|", "/") for x in r) + " |" for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="new_project_data/cleaned_articles.csv")
    ap.add_argument("--out", default="reports/eda")
    args = ap.parse_args()

    meta, titles, edge, samples = [], Counter(), defaultdict(Counter), []
    for chunk in pd.read_csv(args.input, usecols=COLS, chunksize=5000, dtype=str, keep_default_na=False):
        df = chunk[(chunk.is_usable == "t") & (chunk.flag_near_duplicate == "f")]
        if df.empty:
            continue
        meta.append(df[["domain", "published_at", "word_count_clean"]].copy())
        titles.update(df.title.str.lower().str.strip())
        for domain, content in zip(df.domain, df.content):
            lines = content.split("\n")
            # lines near the start or end that repeat across articles are often leftover boilerplate
            edge[domain].update({x for x in lines[:3] + lines[-3:] if len(x) <= 300})
        samples.append(df.sample(min(len(df), 200), random_state=42))
    if not meta:
        raise SystemExit("No usable rows found. Check the input file.")

    data = pd.concat(meta, ignore_index=True)
    words = data.word_count_clean.astype(int)
    dates = pd.to_datetime(data.published_at, errors="coerce", utc=True, format="mixed")
    total = len(data)
    pct = lambda n: f"{100 * n / total:.1f}%"

    lines = ["# Data exploration report", "", f"Articles analysed (usable, near-duplicates removed): {total:,}",
             "", "## Article length (words)", ""]
    q = words.quantile([0, .25, .5, .75, .95, 1])
    lines += table(["min", "25%", "median", "75%", "95%", "max"], [[int(v) for v in q]])
    lines += ["", f"- Over 380 words: {pct((words > 380).sum())} (rough guide only: these may exceed 512 tokens)",
              f"- Over 3,000 words (check these): {int((words > 3000).sum()):,}", "", "## Sources", ""]
    lines += table(["domain", "articles", "share", "median words"],
                   [[d, f"{len(g):,}", pct(len(g)), int(g.word_count_clean.astype(int).median())]
                    for d, g in sorted(data.groupby("domain"), key=lambda x: -len(x[1]))])
    lines += ["", "## Publication years", "",
              f"- Earliest: {dates.min()}", f"- Latest: {dates.max()}",
              f"- Missing or unreadable dates: {int(dates.isna().sum()):,}", ""]
    lines += table(["year", "articles"], [[int(y), f"{n:,}"] for y, n in
                                          dates.dt.year.value_counts().sort_index().items()])
    repeated = {t: n for t, n in titles.items() if n > 1}
    lines += ["", "## Repeated titles", "",
              f"- Titles used more than once: {len(repeated):,} (covering {sum(repeated.values()):,} articles)", ""]
    lines += table(["title", "count"], sorted(repeated.items(), key=lambda x: -x[1])[:15])

    suspects = []
    sizes = data.domain.value_counts()
    for domain, counter in edge.items():
        for line, n in counter.most_common(8):
            if n >= 20 and n / sizes[domain] >= 0.02:
                suspects.append((domain, n, f"{100 * n / sizes[domain]:.1f}%", line))
    lines += ["", "## Repeated lines (possible leftover boilerplate)", ""]
    lines += table(["domain", "articles", "share of domain", "line"], sorted(suspects, key=lambda x: -x[1])) \
        if suspects else ["None found above the threshold (20 articles and 2% of a domain)."]

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "eda_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    pool = pd.concat(samples, ignore_index=True)
    per = max(1, 30 // pool.domain.nunique())
    picked = pd.concat([g.sample(min(len(g), per), random_state=7) for _, g in pool.groupby("domain")])
    if len(picked) < 30:
        rest = pool.drop(picked.index)
        picked = pd.concat([picked, rest.sample(min(len(rest), 30 - len(picked)), random_state=7)])
    review = ["# Articles to read by hand", "",
              "For each: is it real news? Is the text complete? Any ads or menu text left?", ""]
    for i, r in enumerate(picked.itertuples(), 1):
        review += [f"## {i}. {r.title}", f"{r.domain} | {r.word_count_clean} words | id {r.article_id}",
                   r.original_url, "", r.content.replace("\n", "\n\n"), "", "Verdict (OK / problem): ", "", "---", ""]
    (out / "review_samples.md").write_text("\n".join(review), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nSaved: {out / 'eda_report.md'} and {out / 'review_samples.md'} ({len(picked)} samples)")


if __name__ == "__main__":
    main()
    