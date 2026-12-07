"""Step 6 and 10 (baseline): supervised learning with TF-IDF + logistic regression, and its evaluation.

Run from D:\\transformer project with the .venv active:
  python train_baseline.py

It reads (only reads) the newest datasets\\classification_<time>\\ folder made by make_dataset.py
and the settings in config_classification.yaml (section "baseline").

  - Trains on train.csv only.
  - Scores validation.csv and test.csv. The test set is scored once, after training.
  - Writes a NEW folder  models\\baseline_<date_time>\\  with:
      report.md                 settings, sizes, results, best and worst classes, top confusions
      metrics.json              accuracy, precision, recall and F1 (macro and weighted) for validation and test
      per_class_metrics_test.csv   precision, recall, F1 and support for every class
      confusion_matrix_test.csv
      predictions_test.csv
      model.joblib              the trained model
      config_used.yaml          a copy of the config
Existing files and folders are never overwritten.
"""
import argparse
import json
import shutil
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

CONFIG_PATH = Path("config_classification.yaml")


def newest_dataset(root="datasets"):
    folders = sorted(Path(root).glob("classification_*"))
    if not folders:
        raise SystemExit("No datasets\\classification_* folder found. Run make_dataset.py first.")
    return folders[-1]


def load_dataset(folder):
    parts = {}
    for name in ("train", "validation", "test"):
        p = folder / f"{name}.csv"
        if not p.exists():
            raise SystemExit(f"File not found: {p}")
        d = pd.read_csv(p)
        if d["text"].isna().any():
            d["text"] = d["text"].fillna("")
        parts[name] = d
    label_map = json.loads((folder / "label_map.json").read_text(encoding="utf-8"))
    names = [label_map[str(i)]["label"] for i in range(len(label_map))]
    return parts, names


def evaluate(y_true, y_pred, names, averages=("macro", "weighted")):
    """Accuracy, precision, recall, F1 overall (given averages) and for every class."""
    from sklearn.metrics import (accuracy_score, confusion_matrix,
                                 precision_recall_fscore_support)
    k = len(names)
    labels = list(range(k))
    out = {"accuracy": float(accuracy_score(y_true, y_pred)), "samples": int(len(y_true))}
    for avg in averages:
        p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average=avg,
                                                     zero_division=0)
        out[avg] = {"precision": float(p), "recall": float(r), "f1": float(f)}
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    per_class = pd.DataFrame({"label_id": labels, "label": names, "precision": p, "recall": r,
                              "f1": f, "support": s})
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    return out, per_class, cm


def top_confusions(cm, names, n=10):
    off = cm.copy()
    np.fill_diagonal(off, 0)
    flat = np.argsort(off, axis=None)[::-1][:n]
    rows = []
    for idx in flat:
        i, j = divmod(int(idx), off.shape[1])
        if off[i, j] > 0:
            rows.append((names[i], names[j], int(off[i, j])))
    return rows


def md_table(df, cols, fmt=3):
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in df[cols].itertuples(index=False):
        lines.append("| " + " | ".join(f"{v:.{fmt}f}" if isinstance(v, float) else str(v) for v in r) + " |")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="", help="a datasets\\classification_<time> folder (default: newest)")
    ap.add_argument("--config", default=str(CONFIG_PATH))
    args = ap.parse_args()
    t0 = time.time()
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    b, ev = cfg["baseline"], cfg["evaluation"]
    folder = Path(args.dataset) if args.dataset else newest_dataset(cfg["data"]["output_root"])
    parts, names = load_dataset(folder)
    tr, va, te = parts["train"], parts["validation"], parts["test"]
    print(f"Dataset: {folder} | train {len(tr):,} | validation {len(va):,} | test {len(te):,} | classes {len(names)}")

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True, sublinear_tf=True, max_features=int(b["max_features"]),
                                  ngram_range=tuple(b["ngram_range"]), min_df=int(b["min_df"]))),
        ("clf", LogisticRegression(C=float(b["C"]), max_iter=int(b["max_iter"]))),
    ])
    print("Training (this can take several minutes) ...", flush=True)
    pipe.fit(tr["text"], tr["label_id"])
    n_iter = int(np.max(pipe.named_steps["clf"].n_iter_))
    print(f"Training done in {time.time() - t0:.0f} s, iterations used: {n_iter}")

    results = {}
    for name, d in (("validation", va), ("test", te)):
        pred = pipe.predict(d["text"])
        results[name] = evaluate(d["label_id"].to_numpy(), pred, names, ev["averages"]) + (pred,)

    stamp = f"baseline_{datetime.now():%Y%m%d_%H%M%S}"
    out, n = Path("models") / stamp, 1
    while out.exists():
        n += 1
        out = Path("models") / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)

    import joblib
    joblib.dump(pipe, out / "model.joblib")
    shutil.copy(args.config, out / "config_used.yaml")
    metrics = {"dataset": str(folder), "train_seconds": round(time.time() - t0, 1), "iterations": n_iter,
               "validation": results["validation"][0], "test": results["test"][0]}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    m_test, per_class, cm, pred_test = results["test"]
    per_class.to_csv(out / "per_class_metrics_test.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(cm, index=names, columns=names).to_csv(out / "confusion_matrix_test.csv", encoding="utf-8-sig")
    pd.DataFrame({"article_id": te["article_id"], "true_label": te["label"],
                  "predicted_label": [names[i] for i in pred_test],
                  "correct": te["label_id"].to_numpy() == pred_test}).to_csv(
        out / "predictions_test.csv", index=False, encoding="utf-8-sig")

    mv = results["validation"][0]
    lines = ["# Step 6 report: baseline (TF-IDF + logistic regression)", "",
             f"- Created: {datetime.now():%Y-%m-%d %H:%M}",
             f"- Dataset: {folder}",
             f"- Articles: train {len(tr):,}, validation {len(va):,}, test {len(te):,}; {len(names)} classes",
             f"- Settings: TF-IDF with up to {b['max_features']:,} words and word pairs {tuple(b['ngram_range'])}, "
             f"words in at least {b['min_df']} articles, sublinear term frequency; logistic regression with C = {b['C']}, "
             f"max_iter = {b['max_iter']} (used {n_iter}). Loss: multinomial cross-entropy (log loss).",
             f"- Training time: {metrics['train_seconds']} s", "",
             "## Results", "",
             "| Set | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for nm in ("validation", "test"):
        r = results[nm][0]
        lines.append(f"| {nm} | {r['accuracy']:.3f} | {r['macro']['precision']:.3f} | {r['macro']['recall']:.3f} | "
                     f"{r['macro']['f1']:.3f} | {r['weighted']['f1']:.3f} |")
    lines += ["", "The model was fitted on the training set only. The test set was scored once, after training.",
              "The labels are KMeans cluster names, not human labels (see the step 5 report), so these scores show "
              "how well the model reproduces the clustering from the article text.", "",
              "## Every class on the test set", ""]
    lines += md_table(per_class.sort_values("f1", ascending=False), ["label", "precision", "recall", "f1", "support"])
    lines += ["", "## Most frequent mistakes on the test set (true class -> predicted class, articles)", ""]
    lines += [f"- {a} -> {b_}: {c}" for a, b_, c in top_confusions(cm, names)]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"\nValidation: accuracy {mv['accuracy']:.3f}, macro F1 {mv['macro']['f1']:.3f}")
    print(f"Test:       accuracy {m_test['accuracy']:.3f}, macro precision {m_test['macro']['precision']:.3f}, "
          f"macro recall {m_test['macro']['recall']:.3f}, macro F1 {m_test['macro']['f1']:.3f}, "
          f"weighted F1 {m_test['weighted']['f1']:.3f}")
    worst = per_class.sort_values("f1").head(5)
    print("Lowest F1 classes:", "; ".join(f"{r.label} {r.f1:.2f}" for r in worst.itertuples()))
    print("\nSaved in:", out.resolve())


if __name__ == "__main__":
    main()
    