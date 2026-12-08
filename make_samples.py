"""Make small sample CSV files for GitHub. Nothing is changed or deleted.

Run from D:\\transformer project with the .venv active:
  python make_samples.py

The big CSV files stay out of GitHub (size, and they hold scraped article text). This script writes a folder
  samples\\
with the first 6 rows of the large files and the small result tables in full:
  articles_clean_final_sample.csv      6 clean articles with cluster and cluster_name (k = 15)
  cluster_summary_k15.csv              all 15 clusters
  train_sample.csv, validation_sample.csv, test_sample.csv   6 rows each of the 15-category dataset
  class_counts_k15.csv                 articles per class and split
  baseline_per_class_test.csv          baseline, every class
  transformer_per_class_test.csv       transformer, every class
  transformer_confusion_matrix_test.csv
  transformer_predictions_test_sample.csv   6 predictions
  cluster_summary_k40.csv              the earlier 40-cluster version, all clusters
  README.md                            what each file is
Long article text is cut to 200 characters. Existing files are never overwritten (they are skipped).
"""
from pathlib import Path

import pandas as pd

RUN = Path("features") / "run_20261203_212825"
OUT = Path("samples")
TEXT_CHARS = 200
ROWS = 6


def newest(pattern, must_have=None):
    found = sorted(Path(".").glob(pattern))
    if must_have:
        found = [p for p in found if (p / must_have).exists()]
    return found[-1] if found else None


def cut_text(df):
    df = df.copy()
    if "text" in df:
        df["text"] = df["text"].fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str[:TEXT_CHARS]
    return df


def write(df, name, note, notes):
    path = OUT / name
    if path.exists():
        print(f"Skipped (exists): {name}")
        return
    df.to_csv(path, index=False, encoding="utf-8-sig")
    notes.append(f"- `{name}`: {note}")
    print(f"Wrote {name} ({len(df)} rows)")


def main():
    OUT.mkdir(exist_ok=True)
    notes = []
    exp15 = newest(str(RUN / "final_export_k15_*").replace("\\", "/"), "articles_clean_final.csv")
    if exp15:
        d = pd.read_csv(exp15 / "articles_clean_final.csv",
                        usecols=["article_id", "domain", "title", "published_at", "cluster", "cluster_name", "text"])
        write(cut_text(d.sample(ROWS, random_state=42)), "articles_clean_final_sample.csv",
              f"{ROWS} random clean articles with their cluster (k = 15); text cut to {TEXT_CHARS} characters", notes)
        write(pd.read_csv(exp15 / "cluster_summary.csv"), "cluster_summary_k15.csv",
              "the 15 clusters: name, size, top websites", notes)
    else:
        print("No final_export_k15_* folder found: skipped the k = 15 export files.")
    ds = newest("datasets_15/classification_*", "train.csv")
    if ds:
        for part in ("train", "validation", "test"):
            write(cut_text(pd.read_csv(ds / f"{part}.csv").sample(ROWS, random_state=42)), f"{part}_sample.csv",
                  f"{ROWS} random rows of the {part} set (model input in `text`, cut to {TEXT_CHARS} characters)", notes)
        write(pd.read_csv(ds / "class_counts.csv"), "class_counts_k15.csv",
              "articles per class in train, validation and test", notes)
    else:
        print("No datasets_15\\classification_* folder found: skipped the dataset files.")
    base = newest("models/baseline_*", "per_class_metrics_test.csv")
    base_dirs = sorted(Path("models").glob("baseline_*"))
    # the newest baseline is the 15-class one
    base = base_dirs[-1] if base_dirs and (base_dirs[-1] / "per_class_metrics_test.csv").exists() else base
    if base:
        write(pd.read_csv(base / "per_class_metrics_test.csv"), "baseline_per_class_test.csv",
              f"baseline (TF-IDF + logistic regression), precision / recall / F1 per class, from {base.name}", notes)
    tr_dirs = [p for p in sorted(Path("models").glob("transformer_*")) if (p / "per_class_metrics_test.csv").exists()]
    if tr_dirs:
        tr = tr_dirs[-1]
        write(pd.read_csv(tr / "per_class_metrics_test.csv"), "transformer_per_class_test.csv",
              f"transformer, precision / recall / F1 per class on the test set, from {tr.name}", notes)
        write(pd.read_csv(tr / "confusion_matrix_test.csv"), "transformer_confusion_matrix_test.csv",
              "confusion matrix on the test set (rows = true class, columns = predicted class)", notes)
        write(pd.read_csv(tr / "predictions_test.csv").sample(ROWS, random_state=42),
              "transformer_predictions_test_sample.csv", f"{ROWS} random test predictions", notes)
    old = RUN / "final_export_20261205_184820" / "cluster_summary.csv"
    if old.exists():
        write(pd.read_csv(old), "cluster_summary_k40.csv", "the earlier 40-cluster version: name, size, top websites", notes)
    if notes:
        readme = OUT / "README.md"
        if not readme.exists():
            readme.write_text("# Sample files\n\nThe full CSV files are not in the repository (size, and they contain "
                              "scraped article text). These are small samples and result tables.\n\n" + "\n".join(notes) + "\n",
                              encoding="utf-8")
    print("\nSaved in:", OUT.resolve())


if __name__ == "__main__":
    main()
    