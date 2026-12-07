"""Manual quality check of the clustering. Nothing is changed or deleted.

Run from D:\\transformer project with the .venv active:
  python review_sample.py make              make a random sample of 100 clean articles to check
  python review_sample.py make --n 200      a bigger sample
  python review_sample.py score <file>      count your answers and write the result

How it works:
  1. "make" picks random articles from articles_clean_final.csv (seed 42) and writes
     review_sample_<time>.csv in the newest final_export folder.
  2. Open that file in Excel. For every row fill two columns with 1 or 0:
       fits_cluster  1 = the article fits its cluster_name, 0 = it does not
       is_news       1 = a normal news article, 0 = a programme page, podcast page, deal post, etc.
  3. Save it as CSV (the same name or a new one) and run "score".
  "score" prints the share of 1s with a 95% confidence interval and writes review_score_<time>.md.
Existing files are never overwritten.
"""
import argparse
import glob
import math
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

RUN_DEFAULT = Path("features") / "run_20261203_212825"
SEED = 42


def newest_export(run):
    folders = sorted(Path(run).glob("final_export_*"))
    if not folders:
        raise SystemExit("No final_export_* folder found. Run export_final.py first.")
    return folders[-1]


def wilson(k, n, z=1.96):
    """95% Wilson confidence interval for k successes out of n."""
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def make_sample(clean, n):
    n = min(n, len(clean))
    s = clean.sample(n=n, random_state=SEED).sort_values("cluster").reset_index(drop=True)
    out = pd.DataFrame({
        "article_id": s["article_id"], "cluster": s["cluster"], "cluster_name": s["cluster_name"],
        "domain": s["domain"], "title": s["title"],
        "text_start": s["text"].fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str[:300],
        "fits_cluster": "", "is_news": "",
    })
    return out


def score(df):
    """df has fits_cluster and is_news filled with 0/1. Returns a dict of results."""
    res = {"rows": int(len(df))}
    for col in ("fits_cluster", "is_news"):
        v = pd.to_numeric(df[col], errors="coerce")
        bad = int(v.isna().sum() + (~v.dropna().isin([0, 1])).sum())
        if bad:
            raise SystemExit(f"Column {col}: {bad} rows are empty or not 0/1. Fill every row. "
                             f"Nothing was written.")
        k = int(v.sum())
        lo, hi = wilson(k, len(v))
        res[col] = {"yes": k, "no": int(len(v) - k), "share": k / len(v), "low": lo, "high": hi}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["make", "score"])
    ap.add_argument("file", nargs="?", default="", help="for score: the filled review CSV")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--export", default="", help="a final_export folder (default: the newest)")
    args = ap.parse_args()
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"

    if args.mode == "make":
        export = Path(args.export) if args.export else newest_export(RUN_DEFAULT)
        clean = pd.read_csv(export / "articles_clean_final.csv")
        sample = make_sample(clean, args.n)
        path = export / f"review_sample_{stamp}.csv"
        if path.exists():
            raise SystemExit(f"{path.name} already exists. Wait a second and run again.")
        sample.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"Wrote {len(sample)} articles: {path.resolve()}")
        print("Open it in Excel, fill fits_cluster and is_news with 1 or 0 in every row,")
        print("save as CSV, then run:  python review_sample.py score <that file>")
        return

    if not args.file:
        raise SystemExit("Give the filled CSV: python review_sample.py score <file>")
    df = pd.read_csv(args.file, encoding="utf-8-sig")
    res = score(df)
    fc, nw = res["fits_cluster"], res["is_news"]
    path = Path(args.file).with_name(f"review_score_{stamp}.md")
    if path.exists():
        raise SystemExit(f"{path.name} already exists. Nothing was overwritten.")
    wrong = df[pd.to_numeric(df["fits_cluster"]) == 0][["cluster_name", "domain", "title"]]
    lines = [f"# Manual check of {res['rows']} random clean articles", "",
             f"- Article fits its cluster: {fc['yes']} of {res['rows']} = {fc['share']:.0%} "
             f"(95% interval {fc['low']:.0%} to {fc['high']:.0%})",
             f"- Article is a normal news article: {nw['yes']} of {res['rows']} = {nw['share']:.0%} "
             f"(95% interval {nw['low']:.0%} to {nw['high']:.0%})", "",
             "Articles that did not fit their cluster:", ""]
    lines += [f"- [{r.cluster_name}] {r.domain}: {str(r.title)[:100]}" for r in wrong.itertuples(index=False)]
    lines += ["", "The sample is random (seed 42) and judged by one person, so the numbers are a rough guide."]
    path.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print("\nSaved:", path.resolve())


if __name__ == "__main__":
    main()
    