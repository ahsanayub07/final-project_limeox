"""Flag articles that belong to clearly non-news, format-driven clusters. Nothing is deleted.

Run from D:\\transformer project with the .venv active:
  python flag_non_news.py                    uses the newest clustering folder and k = 40
  python flag_non_news.py --k 40 --clustering features\\run_X\\clustering_Y

IMPORTANT: cluster numbers are only valid for ONE clustering run and ONE k. The default list
below was read by a person from cluster_report_k40.md of run clustering_20261203_214510.
If you cluster again, read the new report and change --clusters.

An article is flagged only when BOTH are true:
  - its cluster is in the list, and
  - its website is the most common website of that cluster.
So the few real news articles that landed in such a cluster from other websites stay.

Output (a NEW file next to the labels): non_news_flags_k<K>.csv and non_news_flags_k<K>.md
"""
import argparse
import glob
from pathlib import Path

import pandas as pd

DEFAULT_REASONS = {
    27: "ABC Gardening programme pages",
    28: "ABC Gardening programme pages",
    14: "ABC Gardening programme pages",
    29: "ABC Gardening programme pages",
    2: "French-language France24 pages",
    18: "TechCrunch Equity podcast pages",
    36: "Crunch Report / CCTV script pages",
}


def newest_clustering():
    runs = sorted(glob.glob(str(Path("features") / "run_*")))
    if not runs:
        raise SystemExit("No features\\run_* folder found.")
    folders = sorted(Path(runs[-1]).glob("clustering_*"))
    if not folders:
        raise SystemExit("No clustering_* folder found. Run cluster_articles.py first.")
    return folders[-1]


def build_flags(labels, meta, reasons):
    """labels: DataFrame(article_id, cluster). meta: DataFrame(article_id, domain, title, ...).
    Returns a DataFrame of flagged rows and a per-cluster summary DataFrame."""
    df = meta.merge(labels, on="article_id", how="inner")
    if len(df) != len(meta) or len(df) != len(labels):
        raise SystemExit("labels and articles_meta do not match row for row. Nothing was written.")
    flagged, summary = [], []
    for cluster, reason in reasons.items():
        sub = df[df["cluster"] == cluster]
        if sub.empty:
            summary.append({"cluster": cluster, "cluster_size": 0, "dominant_website": "",
                            "flagged": 0, "kept": 0, "reason": reason + " (cluster not found)"})
            continue
        dom = sub["domain"].value_counts().index[0]
        hit = sub[sub["domain"] == dom].copy()
        hit["reason"] = reason
        flagged.append(hit[["article_id", "domain", "title", "cluster", "reason"]])
        summary.append({"cluster": cluster, "cluster_size": int(len(sub)), "dominant_website": dom,
                        "flagged": int(len(hit)), "kept": int(len(sub) - len(hit)), "reason": reason})
    out = pd.concat(flagged, ignore_index=True) if flagged else pd.DataFrame(
        columns=["article_id", "domain", "title", "cluster", "reason"])
    return out, pd.DataFrame(summary)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clustering", default="", help="clustering folder (default: the newest)")
    ap.add_argument("--k", type=int, default=40)
    ap.add_argument("--clusters", default="",
                    help="comma-separated cluster numbers to flag (default: the built-in list)")
    args = ap.parse_args()
    folder = Path(args.clustering) if args.clustering else newest_clustering()
    labels = pd.read_csv(folder / f"labels_k{args.k}.csv")
    meta = pd.read_csv(folder.parent / "articles_meta.csv")
    if args.clusters:
        reasons = {int(c): "manually chosen cluster" for c in args.clusters.split(",") if c.strip()}
    else:
        reasons = DEFAULT_REASONS
    flags, summary = build_flags(labels, meta, reasons)

    csv_path = folder / f"non_news_flags_k{args.k}.csv"
    md_path = folder / f"non_news_flags_k{args.k}.md"
    if csv_path.exists() or md_path.exists():
        raise SystemExit(f"{csv_path.name} already exists. Move or rename it first. "
                         f"Nothing was overwritten.")
    flags.to_csv(csv_path, index=False, encoding="utf-8-sig")
    total = len(meta)
    lines = [f"# Non-news flags, k = {args.k}", "",
             f"- Clustering folder: {folder}",
             f"- Articles in the features: {total:,}",
             f"- Flagged: {len(flags):,} ({len(flags) / total:.1%})",
             f"- Not flagged: {total - len(flags):,}", "",
             "| cluster | cluster size | website flagged | flagged | kept | reason |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in summary.itertuples(index=False):
        lines.append(f"| {r.cluster} | {r.cluster_size:,} | {r.dominant_website} | "
                     f"{r.flagged:,} | {r.kept:,} | {r.reason} |")
    lines += ["", "Flagged by reason:", ""]
    for reason, n in flags["reason"].value_counts().items():
        lines.append(f"- {reason}: {n:,}")
    lines += ["", "Flagged by website:", ""]
    for dom, n in flags["domain"].value_counts().items():
        lines.append(f"- {dom}: {n:,}")
    lines += ["", "Nothing was deleted. The cluster numbers are only valid for this one clustering run.",
              "The flags come from reading the cluster reports. They are a judgement, not a proof."]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Flagged {len(flags):,} of {total:,} articles ({len(flags) / total:.1%}).")
    print(summary.to_string(index=False))
    print("\nSaved:", csv_path.resolve())
    print("Saved:", md_path.resolve())


if __name__ == "__main__":
    main()
    