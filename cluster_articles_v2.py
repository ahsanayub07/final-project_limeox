"""Cluster news articles with KMeans on the features made by feature_engineering.py.

Run from D:\\transformer project with the .venv active:
  python cluster_articles_v2.py                         TF-IDF features, k = 20, 40, 60, 80
  python cluster_articles_v2.py --features embeddings   sentence-embedding features
  python cluster_articles_v2.py --features embeddings --exclude-flags <path to non_news_flags_k40.csv>
  python cluster_articles_v2.py --k 30,50 --run features\\run_20261203_212825

--exclude-flags leaves the flagged articles out of the clustering. They are not deleted.

For every k it writes (inside a NEW folder <features run>\\clustering_<date_time>\\):
  labels_k<K>.csv          article_id and its cluster number
  cluster_report_k<K>.md   each cluster: size, top terms, top websites, sample titles, warnings
  scan_summary.csv / .md   numbers to compare the different k values
Nothing in the database is read or changed. Old files are never overwritten.

How to read the result:
  - Silhouette is only a rough guide for text clusters. Always read the cluster reports.
  - A cluster marked WEBSITE-DOMINATED (one site is 90% or more) is often a template or a
    programme page and not a news topic.
"""
import argparse
import glob
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

DOMINANT_SHARE = 0.90
DOMINANT_MIN_SIZE = 100
SEED = 42


def newest_run():
    runs = sorted(glob.glob(str(Path("features") / "run_*")))
    if not runs:
        raise SystemExit("No features\\run_* folder found. Run feature_engineering.py first.")
    return Path(runs[-1])


def load_run(run, features="tfidf", exclude_path=""):
    import scipy.sparse as sp
    name = "features_embeddings.npy" if features == "embeddings" else "features_tfidf_svd.npy"
    path = run / name
    if not path.exists():
        raise SystemExit(f"{path} not found. For embeddings, put features_embeddings.npy "
                         f"in that folder first.")
    x = np.load(path)
    meta = pd.read_csv(run / "articles_meta.csv")
    tfidf = sp.load_npz(run / "tfidf_sparse.npz").tocsr()
    vocab = np.array(json.loads((run / "tfidf_vocabulary.json").read_text(encoding="utf-8")))
    if len(meta) != x.shape[0] or len(meta) != tfidf.shape[0]:
        raise SystemExit(f"Row mismatch: {len(meta)} rows in articles_meta.csv, "
                         f"{x.shape[0]} in {name}, {tfidf.shape[0]} in the TF-IDF matrix. "
                         f"Nothing was written.")
    excluded = 0
    if exclude_path:
        flags = pd.read_csv(exclude_path)
        keep = ~meta["article_id"].isin(set(flags["article_id"])).to_numpy()
        excluded = int((~keep).sum())
        x, tfidf = x[keep], tfidf[keep]
        meta = meta[keep].reset_index(drop=True)
    return x, meta, tfidf, vocab, excluded


def fit_kmeans(x, k):
    from sklearn.cluster import KMeans
    km = KMeans(n_clusters=k, n_init=3, random_state=SEED)
    return km.fit_predict(x), float(km.inertia_)


def quality(x, labels, sample, rng):
    from sklearn.metrics import davies_bouldin_score, silhouette_score
    n = x.shape[0]
    idx = rng.choice(n, size=min(sample, n), replace=False)
    if len(set(labels[idx])) < 2:
        return float("nan"), float("nan")
    return (float(silhouette_score(x[idx], labels[idx], metric="cosine")),
            float(davies_bouldin_score(x[idx], labels[idx])))


def cluster_table(meta, labels, tfidf, vocab, rng, terms=12, titles=4):
    rows = []
    n = len(labels)
    for c in sorted(set(labels)):
        idx = np.where(labels == c)[0]
        mean = np.asarray(tfidf[idx].mean(axis=0)).ravel()
        top = vocab[np.argsort(mean)[::-1][:terms]]
        doms = meta.iloc[idx]["domain"].value_counts()
        share = float(doms.iloc[0] / len(idx))
        sample = rng.choice(idx, size=min(titles, len(idx)), replace=False)
        warn = ""
        if share >= DOMINANT_SHARE and len(idx) >= DOMINANT_MIN_SIZE:
            warn = "WEBSITE-DOMINATED"
        rows.append({
            "cluster": int(c), "size": int(len(idx)), "share_of_all": len(idx) / n,
            "top_terms": ", ".join(top),
            "top_websites": "; ".join(f"{d} {v / len(idx):.0%}" for d, v in doms.head(3).items()),
            "top_website_share": share, "warning": warn,
            "sample_titles": [str(meta.iloc[i]["title"])[:110] for i in sample],
        })
    return rows


def write_cluster_report(path, k, rows, metrics, extra=()):
    rows = sorted(rows, key=lambda r: -r["size"])
    flagged = sum(1 for r in rows if r["warning"])
    lines = [f"# Cluster report: k = {k}", "",
             f"- Articles: {sum(r['size'] for r in rows):,}",
             f"- Silhouette (cosine, sample): {metrics['silhouette']:.3f}",
             f"- Davies-Bouldin (sample, lower is better): {metrics['davies_bouldin']:.3f}",
             f"- Smallest / largest cluster: {rows[-1]['size']:,} / {rows[0]['size']:,}",
             f"- Website-dominated clusters: {flagged}", *extra, ""]
    for r in rows:
        lines.append(f"## Cluster {r['cluster']}: {r['size']:,} articles ({r['share_of_all']:.1%})"
                     + (f"  [{r['warning']}]" if r["warning"] else ""))
        lines.append(f"- Top terms: {r['top_terms']}")
        lines.append(f"- Top websites: {r['top_websites']}")
        lines.append("- Sample titles:")
        lines += [f"    - {t}" for t in r["sample_titles"]]
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="", help="features folder (default: the newest)")
    ap.add_argument("--k", default="20,40,60,80", help="comma-separated numbers of clusters")
    ap.add_argument("--sample", type=int, default=10000, help="sample size for quality scores")
    ap.add_argument("--features", choices=["tfidf", "embeddings"], default="tfidf",
                    help="which feature file to cluster")
    ap.add_argument("--exclude-flags", default="",
                    help="CSV with an article_id column; those articles are left out (not deleted)")
    args = ap.parse_args()
    t0 = time.time()
    run = Path(args.run) if args.run else newest_run()
    ks = [int(v) for v in args.k.split(",") if v.strip()]
    lsa, meta, tfidf, vocab, excluded = load_run(run, args.features, args.exclude_flags)
    print(f"Features: {run} ({args.features}) | articles: {len(meta):,} | "
          f"dimensions: {lsa.shape[1]} | left out by flags: {excluded:,}")
    extra = [f"- Features: {args.features}",
             f"- Articles left out by flags (not deleted): {excluded:,}"]

    stamp = f"clustering_{datetime.now():%Y%m%d_%H%M%S}_{args.features}"
    out, n = run / stamp, 1
    while out.exists():
        n += 1
        out = run / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)

    rng = np.random.default_rng(SEED)
    summary = []
    for k in ks:
        t1 = time.time()
        labels, inertia = fit_kmeans(lsa, k)
        sil, dbi = quality(lsa, labels, args.sample, rng)
        rows = cluster_table(meta, labels, tfidf, vocab, rng)
        pd.DataFrame({"article_id": meta["article_id"], "cluster": labels}).to_csv(
            out / f"labels_k{k}.csv", index=False)
        write_cluster_report(out / f"cluster_report_k{k}.md", k, rows,
                             {"silhouette": sil, "davies_bouldin": dbi}, extra)
        sizes = [r["size"] for r in rows]
        summary.append({"k": k, "silhouette": round(sil, 4), "davies_bouldin": round(dbi, 4),
                        "inertia": round(inertia, 1), "smallest": min(sizes), "largest": max(sizes),
                        "website_dominated": sum(1 for r in rows if r["warning"]),
                        "seconds": round(time.time() - t1, 1)})
        print(f"k={k}: silhouette {sil:.3f}, Davies-Bouldin {dbi:.3f}, "
              f"smallest {min(sizes):,}, largest {max(sizes):,}, "
              f"website-dominated {summary[-1]['website_dominated']}, {summary[-1]['seconds']} s",
              flush=True)

    sdf = pd.DataFrame(summary)
    sdf.to_csv(out / "scan_summary.csv", index=False)
    md = ["# Scan summary", "", "| " + " | ".join(sdf.columns) + " |",
          "| " + " | ".join("---" for _ in sdf.columns) + " |"]
    md += ["| " + " | ".join(str(v) for v in row) + " |" for row in sdf.itertuples(index=False)]
    (out / "scan_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\nSaved in:", out.resolve())
    print(f"Total time: {time.time() - t0:.1f} s")
    print("Next: open cluster_report_k<K>.md and read the clusters. Do not trust the numbers alone.")


if __name__ == "__main__":
    main()
    