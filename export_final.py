"""Final export: every article with its cluster, a cluster name and its flag. Nothing is deleted.

Run from D:\\transformer project with the .venv active:
  python export_final.py

It reads (only reads):
  features\\run_20261203_212825\\articles_meta.csv, texts.csv
  ...\\clustering_20261205_035718_embeddings\\labels_k40.csv      (the final clustering, k = 40)
  ...\\clustering_20261205_032711_embeddings\\non_news_flags_combined_k40.csv   (flags of rounds 1 and 2)
It adds round 3: BBC rows of cluster 25 (radio programmes) and France24 rows of cluster 30.

It writes a NEW folder  <features run>\\final_export_<date_time>\\  with:
  articles_final.csv        ALL articles of the features file, with cluster, cluster_name,
                            flag_round (1, 2, 3 or empty), flag_reason, is_clean
  articles_clean_final.csv  only the clustered articles that are not flagged
  cluster_summary.csv       one row per cluster: name, size, flagged, clean, top websites
  final_report.md           the same in words
Existing files and folders are never overwritten. The database is not touched.

Cluster names were written by a person from the top terms and samples of
cluster_report_k40.md of clustering_20261205_035718_embeddings. They are only valid for that run.
"""
import argparse
import glob
from datetime import datetime
from pathlib import Path

import pandas as pd

RUN_DEFAULT = "run_20261203_212825"
CLUSTERING = "clustering_20261205_035718_embeddings"
FLAGS_FOLDER = "clustering_20261205_032711_embeddings"
NOT_CLUSTERED = "(not clustered: flagged in round 1 or 2)"

CLUSTER_NAMES = {
    0: "Inflation, Fed and bonds",
    1: "Apps and social media",
    2: "Jim Cramer stock advice (CNBC)",
    3: "AI and big tech companies",
    4: "Pakistan: cities, provinces and ties",
    5: "Phones and consumer gadgets",
    6: "Crime and police",
    7: "Thanksgiving and holidays (US local)",
    8: "Animals, species and ancient humans",
    9: "Oil and fuel prices",
    10: "Courts and US law",
    11: "Middle East attacks and militants",
    12: "Video games",
    13: "Football and world sport",
    14: "Startups, founders and venture capital",
    15: "Pakistan government and politics",
    16: "Economy, prices and taxes",
    17: "Brain and mental health research",
    18: "Big money and deals",
    19: "Data, security and crypto",
    20: "Celebrity and family news",
    21: "Shopping deals and product sales",
    22: "US elections and Congress",
    23: "US sports results",
    24: "Plants, bacteria and chemistry research",
    25: "Music and arts",
    26: "Cell and gene research",
    27: "Africa news",
    28: "Film, TV and streaming",
    29: "Accidents and deaths",
    30: "France and French news",
    31: "Robots, quantum and new technology",
    32: "Weather and climate",
    33: "Daily stock movers (CNBC)",
    34: "Health research (cancer, heart, disease)",
    35: "Nvidia and chips",
    36: "Stock market and earnings",
    37: "War and geopolitics (Trump, Iran, Ukraine)",
    38: "Local US city news",
    39: "Space and NASA",
}

# Round 3: cluster -> (website, reason). Only rows of that website in that cluster are flagged.
ROUND3 = {
    25: ("bbc.com", "BBC radio programme pages"),
    30: ("france24.com", "France24 programme / topic pages"),
}


def newest_run():
    runs = sorted(glob.glob(str(Path("features") / "run_*")))
    if not runs:
        raise SystemExit("No features\\run_* folder found.")
    return Path(runs[-1])


def build(meta, texts, labels, prev_flags, names, round3):
    """Returns (articles DataFrame, cluster summary DataFrame). Raises SystemExit on any mismatch."""
    for name, d in (("articles_meta", meta), ("labels", labels), ("flags", prev_flags)):
        if d["article_id"].duplicated().any():
            raise SystemExit(f"Duplicate article_id in {name}. Nothing was written.")
    ids = set(meta["article_id"])
    if set(texts["article_id"]) != ids or len(texts) != len(meta):
        raise SystemExit("texts.csv and articles_meta.csv do not match. Nothing was written.")
    if not set(labels["article_id"]) <= ids or not set(prev_flags["article_id"]) <= ids:
        raise SystemExit("Labels or flags contain article ids that are not in articles_meta.csv. "
                         "Nothing was written.")
    if set(labels["article_id"]) & set(prev_flags["article_id"]):
        raise SystemExit("Some articles are both clustered and flagged in round 1 or 2. "
                         "Wrong clustering folder? Nothing was written.")
    if len(labels) + len(prev_flags) != len(meta):
        raise SystemExit(f"{len(labels):,} clustered + {len(prev_flags):,} flagged is not "
                         f"{len(meta):,} articles. Nothing was written.")

    df = meta.merge(texts[["article_id", "text"]], on="article_id", how="left")
    df = df.merge(labels[["article_id", "cluster"]], on="article_id", how="left")
    df["flag_round"] = df["article_id"].map(prev_flags.set_index("article_id")["round"])
    df["flag_reason"] = df["article_id"].map(prev_flags.set_index("article_id")["reason"])
    for cluster, (domain, reason) in round3.items():
        m = (df["cluster"] == cluster) & (df["domain"] == domain) & df["flag_round"].isna()
        df.loc[m, "flag_round"] = 3
        df.loc[m, "flag_reason"] = reason
    df["cluster"] = df["cluster"].astype("Int64")
    df["flag_round"] = df["flag_round"].astype("Int64")
    df["cluster_name"] = df["cluster"].map(lambda c: NOT_CLUSTERED if pd.isna(c)
                                           else names.get(int(c), f"cluster {int(c)}"))
    df["is_clean"] = df["flag_round"].isna()
    cols = ["article_id", "domain", "title", "published_at", "word_count", "text_source",
            "cluster", "cluster_name", "flag_round", "flag_reason", "is_clean", "text"]
    df = df[cols]

    rows = []
    cl = df[df["cluster"].notna()]
    for c, sub in cl.groupby("cluster"):
        tops = sub["domain"].value_counts().head(3)
        rows.append({"cluster": int(c), "cluster_name": names.get(int(c), f"cluster {int(c)}"),
                     "articles": int(len(sub)), "flagged_round3": int((sub["flag_round"] == 3).sum()),
                     "clean": int(sub["is_clean"].sum()),
                     "top_websites": "; ".join(f"{d} {v / len(sub):.0%}" for d, v in tops.items())})
    summary = pd.DataFrame(rows).sort_values("articles", ascending=False).reset_index(drop=True)
    return df, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="", help="features folder (default: features\\" + RUN_DEFAULT + ")")
    ap.add_argument("--clustering", default=CLUSTERING, help="clustering folder name inside the run")
    ap.add_argument("--flags", default="", help="combined flags CSV of rounds 1 and 2")
    ap.add_argument("--k", type=int, default=40)
    args = ap.parse_args()
    run = Path(args.run) if args.run else Path("features") / RUN_DEFAULT
    folder = run / args.clustering
    flags_path = Path(args.flags) if args.flags else (
        run / FLAGS_FOLDER / f"non_news_flags_combined_k{args.k}.csv")
    for p in (run / "articles_meta.csv", run / "texts.csv", folder / f"labels_k{args.k}.csv", flags_path):
        if not p.exists():
            raise SystemExit(f"File not found: {p}")
    names = CLUSTER_NAMES if (args.clustering == CLUSTERING and args.k == 40) else {}
    round3 = ROUND3 if names else {}
    if not names:
        print("WARNING: this is not the clustering the names and round-3 flags were written for. "
              "Clusters are called 'cluster N' and no round-3 flags are added.")

    meta = pd.read_csv(run / "articles_meta.csv")
    texts = pd.read_csv(run / "texts.csv")
    labels = pd.read_csv(folder / f"labels_k{args.k}.csv")
    prev = pd.read_csv(flags_path)
    df, summary = build(meta, texts, labels, prev, names, round3)

    stamp = f"final_export_{datetime.now():%Y%m%d_%H%M%S}"
    out, n = run / stamp, 1
    while out.exists():
        n += 1
        out = run / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)

    df.to_csv(out / "articles_final.csv", index=False, encoding="utf-8-sig")
    clean = df[df["is_clean"] & df["cluster"].notna()]
    clean.to_csv(out / "articles_clean_final.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(out / "cluster_summary.csv", index=False, encoding="utf-8-sig")

    by_round = df["flag_round"].value_counts().to_dict()
    lines = [f"# Final export, k = {args.k}", "",
             f"- Clustering used: {folder}",
             f"- Articles in the features file: {len(df):,}",
             f"- Flagged in round 1: {by_round.get(1, 0):,}",
             f"- Flagged in round 2: {by_round.get(2, 0):,}",
             f"- Flagged in round 3: {by_round.get(3, 0):,}",
             f"- Clustered and not flagged (articles_clean_final.csv): {len(clean):,}", "",
             "| cluster | name | articles | flagged round 3 | clean | top websites |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in summary.itertuples(index=False):
        lines.append(f"| {r.cluster} | {r.cluster_name} | {r.articles:,} | {r.flagged_round3:,} | "
                     f"{r.clean:,} | {r.top_websites} |")
    lines += ["", "Nothing was deleted: flagged articles stay in articles_final.csv with flag_round and flag_reason.",
              "Cluster names were written by hand from the top terms and sample titles; the clusters come "
              "from KMeans on sentence embeddings and are a rough grouping, not a ground truth.",
              "Flags are judgements from reading cluster reports, so a few real news articles may be flagged "
              "and a few format pages may remain.",
              "The features file does not contain all 62,000 collected articles: near-duplicates, "
              "unusable rows and BBC Audio pages were left out earlier."]
    (out / "final_report.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"Articles: {len(df):,} | flagged r1/r2/r3: {by_round.get(1, 0):,}/{by_round.get(2, 0):,}/"
          f"{by_round.get(3, 0):,} | clustered and clean: {len(clean):,}")
    print(summary[["cluster", "cluster_name", "articles", "flagged_round3", "clean"]].to_string(index=False))
    print("\nSaved in:", out.resolve())


if __name__ == "__main__":
    main()
    