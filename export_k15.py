"""Export the k = 15 clustering with hand-written cluster names. Nothing is changed or deleted.

Run from D:\\transformer project with the .venv active, after cluster_articles_v2.py made labels_k15.csv:
  python export_k15.py --names names_k15.yaml

names_k15.yaml has one line per cluster:   0: "Some name"   ...   14: "Another name"

It reads (only reads):
  features\\run_20261203_212825\\final_export_20261205_184820\\articles_final.csv   (all articles, flags, texts)
  the newest features\\run_20261203_212825\\clustering_*_embeddings folder that has labels_k15.csv
It writes a NEW folder  features\\run_20261203_212825\\final_export_k15_<date_time>\\  with:
  articles_clean_final.csv   the clean articles with cluster and cluster_name (input of make_dataset_15.py)
  cluster_summary.csv        cluster number, name, articles, top websites
  final_report.md            short report
The clustering must cover exactly the clean articles (the ones that were not flagged); otherwise nothing is written.
Existing files and folders are never overwritten.
"""
import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

RUN_DEFAULT = Path("features") / "run_20261203_212825"
FINAL_DEFAULT = "final_export_20261205_184820"


def newest_clustering(run, k):
    folders = [p for p in sorted(Path(run).glob("clustering_*_embeddings")) if (p / f"labels_k{k}.csv").exists()]
    if not folders:
        raise SystemExit(f"No clustering_*_embeddings folder with labels_k{k}.csv found in {run}.")
    return folders[-1]


def build(final, labels, names, k):
    """final: articles_final.csv as DataFrame. labels: article_id + cluster. names: dict cluster -> name."""
    if sorted(names) != list(range(k)):
        raise SystemExit(f"The names file must name every cluster 0..{k - 1} exactly once. Nothing was written.")
    clean = final[final["flag_round"].isna()].copy()
    if set(labels["article_id"]) != set(clean["article_id"]) or len(labels) != len(clean):
        raise SystemExit(f"The clustering has {len(labels):,} articles but there are {len(clean):,} clean ones, "
                         f"or they differ. Was the clustering run with --exclude-flags exclude_flagged_all.csv? "
                         f"Nothing was written.")
    clean = clean.drop(columns=["cluster", "cluster_name"], errors="ignore").merge(labels[["article_id", "cluster"]],
                                                                                    on="article_id", how="left")
    clean["cluster"] = clean["cluster"].astype(int)
    clean["cluster_name"] = clean["cluster"].map(names)
    clean["is_clean"] = True
    rows = []
    for c, sub in clean.groupby("cluster"):
        tops = sub["domain"].value_counts().head(3)
        rows.append({"cluster": int(c), "cluster_name": names[int(c)], "articles": int(len(sub)),
                     "top_websites": "; ".join(f"{d} {v / len(sub):.0%}" for d, v in tops.items())})
    summary = pd.DataFrame(rows).sort_values("articles", ascending=False).reset_index(drop=True)
    return clean, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", required=True, help="YAML file: cluster number -> name")
    ap.add_argument("--run", default=str(RUN_DEFAULT))
    ap.add_argument("--final", default=FINAL_DEFAULT, help="final_export folder with articles_final.csv")
    ap.add_argument("--clustering", default="", help="clustering folder name (default: newest with labels_k15.csv)")
    ap.add_argument("--k", type=int, default=15)
    args = ap.parse_args()
    run = Path(args.run)
    folder = run / args.clustering if args.clustering else newest_clustering(run, args.k)
    names = {int(c): str(n) for c, n in yaml.safe_load(Path(args.names).read_text(encoding="utf-8")).items()}
    final = pd.read_csv(run / args.final / "articles_final.csv")
    labels = pd.read_csv(folder / f"labels_k{args.k}.csv")
    clean, summary = build(final, labels, names, args.k)

    stamp = f"final_export_k{args.k}_{datetime.now():%Y%m%d_%H%M%S}"
    out, n = run / stamp, 1
    while out.exists():
        n += 1
        out = run / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)
    clean.to_csv(out / "articles_clean_final.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(out / "cluster_summary.csv", index=False, encoding="utf-8-sig")
    lines = [f"# Final export, KMeans k = {args.k}", "",
             f"- Clustering used: {folder}",
             f"- Clean articles clustered: {len(clean):,} (the same articles as the 40-cluster version; "
             f"{int(final['flag_round'].notna().sum()):,} flagged articles were left out and not deleted)",
             f"- Smallest cluster {int(summary['articles'].min()):,}, largest {int(summary['articles'].max()):,}", "",
             "| cluster | name | articles | top websites |", "| --- | --- | --- | --- |"]
    lines += [f"| {r.cluster} | {r.cluster_name} | {r.articles:,} | {r.top_websites} |" for r in summary.itertuples(index=False)]
    lines += ["", "Cluster names were written by hand from the top words and sample titles of cluster_report_k"
              f"{args.k}.md. The clusters come from KMeans on sentence embeddings and are a rough grouping, not a ground truth."]
    (out / "final_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Clean articles clustered: {len(clean):,} | clusters: {len(summary)}")
    print(summary[["cluster", "cluster_name", "articles"]].to_string(index=False))
    print("\nSaved in:", out.resolve())


if __name__ == "__main__":
    main()
    