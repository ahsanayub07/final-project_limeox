"""Round 2 of flagging non-news articles, on an EMBEDDINGS clustering. Nothing is deleted.

Run from D:\\transformer project with the .venv active:
  python flag_non_news_v2.py --previous <path to non_news_flags_k40.csv from round 1>

What it does:
  1. Reads labels_k40.csv of the newest *_embeddings clustering folder.
  2. Flags articles of the clusters in ROUND2_REASONS, but only the rows of that cluster's
     most common website (the other websites' rows stay).
  3. With --french (default on) also flags articles whose TITLE looks French.
  4. Writes, next to the labels:
       non_news_flags_round2_k<K>.csv / .md      only the NEW flags (with 15 random French samples)
       non_news_flags_combined_k<K>.csv          round 1 + round 2, one row per article
     Use the combined file with:  python cluster_articles_v2.py --features embeddings --exclude-flags <combined csv>
Existing files are never overwritten.

The cluster numbers below were read by a person from cluster_report_k40.md of the run
clustering_20261205_032711_embeddings. For any other clustering run, read its report and use
--clusters with your own numbers.
"""
import argparse
import glob
import re
from pathlib import Path

import pandas as pd

ROUND2_REASONS = {
    36: "BBC radio programme pages",
    33: "ABC 'Coming Up' programme previews",
    13: "CNBC CCTV script pages",
    1: "ABC Gardening programme pages",
    12: "BBC local radio programme pages (Derby County)",
}

FRENCH_WORDS = set("le la les des du de en et un une pour dans sur avec que qui au aux se ne "
                   "pas plus par ses ce cette est sont mais nous vous".split())
ENGLISH_WORDS = set("the of and to in is that for with on as are was it this by from has have "
                    "be at an".split())
ELISION_RE = re.compile(r"\b[dlnsjmtc]['\u2019]\w", re.IGNORECASE)
WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def french_score(title):
    """(french_hits, english_hits) for one title. Elisions like d' and l' count double."""
    t = str(title or "").lower()
    words = WORD_RE.findall(t)
    fr = sum(1 for w in words if w in FRENCH_WORDS) + 2 * len(ELISION_RE.findall(t))
    en = sum(1 for w in words if w in ENGLISH_WORDS)
    return fr, en


def looks_french(title):
    fr, en = french_score(title)
    return fr >= 3 and en <= 1


def newest_embeddings_clustering():
    runs = sorted(glob.glob(str(Path("features") / "run_*")))
    if not runs:
        raise SystemExit("No features\\run_* folder found.")
    folders = sorted(Path(runs[-1]).glob("clustering_*_embeddings*"))
    if not folders:
        raise SystemExit("No clustering_*_embeddings folder found.")
    return folders[-1]


def build_round2(labels, meta, reasons, french):
    """labels: DataFrame(article_id, cluster) of the articles that were clustered.
    meta: DataFrame(article_id, domain, title, ...) of ALL articles in the features."""
    df = labels.merge(meta[["article_id", "domain", "title"]], on="article_id", how="left")
    if df["domain"].isna().any() or len(df) != len(labels):
        raise SystemExit("Some labelled articles are missing in articles_meta.csv. "
                         "Nothing was written.")
    parts, summary = [], []
    for cluster, reason in reasons.items():
        sub = df[df["cluster"] == cluster]
        if sub.empty:
            summary.append({"cluster": cluster, "cluster_size": 0, "website_flagged": "",
                            "flagged": 0, "kept": 0, "reason": reason + " (cluster not found)"})
            continue
        dom = sub["domain"].value_counts().index[0]
        hit = sub[sub["domain"] == dom].copy()
        hit["reason"] = reason
        parts.append(hit)
        summary.append({"cluster": cluster, "cluster_size": int(len(sub)), "website_flagged": dom,
                        "flagged": int(len(hit)), "kept": int(len(sub) - len(hit)), "reason": reason})
    if french:
        fm = df["title"].map(looks_french)
        hit = df[fm].copy()
        hit["reason"] = "French-language title"
        parts.append(hit)
        summary.append({"cluster": "any", "cluster_size": int(len(df)), "website_flagged": "all",
                        "flagged": int(len(hit)), "kept": 0, "reason": "French-language title"})
    cols = ["article_id", "domain", "title", "cluster", "reason"]
    flags = pd.concat(parts, ignore_index=True)[cols] if parts else pd.DataFrame(columns=cols)
    flags = flags.drop_duplicates("article_id", keep="first").reset_index(drop=True)
    return flags, pd.DataFrame(summary)


def combine(previous, new):
    previous = previous.copy()
    previous["round"] = 1
    new = new[~new["article_id"].isin(set(previous["article_id"]))].copy()
    new["round"] = 2
    return pd.concat([previous, new], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clustering", default="", help="an *_embeddings clustering folder (default: newest)")
    ap.add_argument("--previous", required=True, help="round 1 flags CSV (non_news_flags_k40.csv)")
    ap.add_argument("--k", type=int, default=40)
    ap.add_argument("--clusters", default="", help="your own comma-separated cluster numbers to flag")
    ap.add_argument("--no-french", action="store_true", help="do not flag French titles")
    args = ap.parse_args()
    folder = Path(args.clustering) if args.clustering else newest_embeddings_clustering()
    labels = pd.read_csv(folder / f"labels_k{args.k}.csv")
    meta = pd.read_csv(folder.parent / "articles_meta.csv")
    previous = pd.read_csv(args.previous)
    reasons = ({int(c): "manually chosen cluster" for c in args.clusters.split(",") if c.strip()}
               if args.clusters else ROUND2_REASONS)

    flags, summary = build_round2(labels, meta, reasons, french=not args.no_french)
    combined = combine(previous, flags)

    p_new = folder / f"non_news_flags_round2_k{args.k}.csv"
    p_md = folder / f"non_news_flags_round2_k{args.k}.md"
    p_all = folder / f"non_news_flags_combined_k{args.k}.csv"
    for p in (p_new, p_md, p_all):
        if p.exists():
            raise SystemExit(f"{p.name} already exists. Move or rename it first. Nothing was overwritten.")

    flags.to_csv(p_new, index=False, encoding="utf-8-sig")
    combined.to_csv(p_all, index=False, encoding="utf-8-sig")
    total_meta = len(meta)
    fr_rows = flags[flags["reason"] == "French-language title"]
    sample = fr_rows.sample(min(15, len(fr_rows)), random_state=1) if len(fr_rows) else fr_rows
    lines = [f"# Round 2 flags, k = {args.k}", "",
             f"- Clustering folder: {folder}",
             f"- Articles in the clustering: {len(labels):,}",
             f"- New flags in round 2: {len(flags):,}",
             f"- Round 1 flags: {len(previous):,}",
             f"- Combined (one row per article): {len(combined):,}",
             f"- Articles in the features file: {total_meta:,}",
             f"- Left for the next clustering: {total_meta - len(combined):,}", "",
             "| cluster | cluster size | website flagged | flagged | kept | reason |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in summary.itertuples(index=False):
        lines.append(f"| {r.cluster} | {r.cluster_size:,} | {r.website_flagged} | {r.flagged:,} | "
                     f"{r.kept:,} | {r.reason} |")
    lines += ["", "New flags by website:", ""]
    lines += [f"- {d}: {n:,}" for d, n in flags["domain"].value_counts().items()]
    lines += ["", "15 random flagged French titles (check them by eye):", ""]
    lines += [f"- [{r.domain}] {str(r.title)[:110]}" for r in sample.itertuples(index=False)]
    lines += ["", "Nothing was deleted. The French rule is a guess from the title words and can be wrong.",
              "The cluster flags are a judgement from reading the cluster reports."]
    p_md.write_text("\n".join(lines), encoding="utf-8")

    print(f"Round 2: {len(flags):,} new flags | combined: {len(combined):,} | "
          f"left for clustering: {total_meta - len(combined):,}")
    print(summary.to_string(index=False))
    print("\nBy website:\n" + flags["domain"].value_counts().to_string())
    print("\n15 random French-title flags (check them by eye):")
    for r in sample.itertuples(index=False):
        print(f"  [{r.domain}] {str(r.title)[:100]}")
    print("\nSaved:", p_all.resolve())
    print("Saved:", p_md.resolve())


if __name__ == "__main__":
    main()
    