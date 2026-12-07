"""Steps 7, 8 and 10: fine-tune an encoder transformer to predict an article's category.

Run on Google Colab with a GPU (Runtime -> Change runtime type -> T4 GPU). Needs in the
working folder:  train_transformer.py, config_classification.yaml, and the dataset folder
(train.csv, validation.csv, test.csv, label_map.json) made by make_dataset.py.

  python train_transformer.py --dataset dataset --limit 600 --epochs 1     smoke test (about 1 minute)
  python train_transformer.py --dataset dataset                            the real run

What it does:
  - The model is the encoder named in the config (model.name, default distilroberta-base) with a
    classification layer on top. Input = the article text (title + start of the article).
  - Trains on train.csv. After every epoch it scores validation.csv and keeps the epoch with the
    best validation macro F1. test.csv is scored once, at the end, with that best model.
  - All settings come from the config file (epochs, batch size, learning rate, loss, ...).
  - Writes a NEW folder  models/transformer_<date_time>/  with report.md, metrics.json,
    training_log.csv, per_class_metrics_test.csv, confusion_matrix_test.csv, predictions_test.csv,
    config_used.yaml and best_model/ (the trained model, large: you do not need to download it).
Existing files and folders are never overwritten.
"""
import argparse
import json
import random
import shutil
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


# ----- data and metrics (no torch needed) -------------------------------------------------

def load_dataset(folder, limit=0, seed=42):
    parts = {}
    for name in ("train", "validation", "test"):
        p = Path(folder) / f"{name}.csv"
        if not p.exists():
            raise SystemExit(f"File not found: {p}")
        d = pd.read_csv(p)
        d["text"] = d["text"].fillna("")
        if limit:
            n = limit if name == "train" else max(50, limit // 5)
            d = d.sample(n=min(n, len(d)), random_state=seed).reset_index(drop=True)
        parts[name] = d
    label_map = json.loads((Path(folder) / "label_map.json").read_text(encoding="utf-8"))
    names = [label_map[str(i)]["label"] for i in range(len(label_map))]
    return parts, names


def evaluate(y_true, y_pred, names, averages=("macro", "weighted")):
    """Accuracy, precision, recall, F1 overall and for every class (same as train_baseline.py)."""
    from sklearn.metrics import (accuracy_score, confusion_matrix,
                                 precision_recall_fscore_support)
    labels = list(range(len(names)))
    out = {"accuracy": float(accuracy_score(y_true, y_pred)), "samples": int(len(y_true))}
    for avg in averages:
        p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average=avg,
                                                     zero_division=0)
        out[avg] = {"precision": float(p), "recall": float(r), "f1": float(f)}
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    per_class = pd.DataFrame({"label_id": labels, "label": names, "precision": p, "recall": r,
                              "f1": f, "support": s})
    return out, per_class, confusion_matrix(y_true, y_pred, labels=labels)


def top_confusions(cm, names, n=10):
    off = cm.copy()
    np.fill_diagonal(off, 0)
    rows = []
    for idx in np.argsort(off, axis=None)[::-1][:n]:
        i, j = divmod(int(idx), off.shape[1])
        if off[i, j] > 0:
            rows.append((names[i], names[j], int(off[i, j])))
    return rows


def md_table(df, cols, fmt=3):
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in df[cols].itertuples(index=False):
        lines.append("| " + " | ".join(f"{v:.{fmt}f}" if isinstance(v, float) else str(v) for v in r) + " |")
    return lines


def write_outputs(out, cfg, config_path, parts, names, history, val_res, test_res, pred_test,
                  baseline, seconds, device, smoke, best_epoch):
    """Writes every result file into the new folder. Pure pandas, no torch."""
    m, t = cfg["model"], cfg["training"]
    shutil.copy(config_path, out / "config_used.yaml")
    pd.DataFrame(history).to_csv(out / "training_log.csv", index=False)
    mv, _, _ = val_res
    mt, per_class, cm = test_res
    te = parts["test"]
    metrics = {"model": m["name"], "device": device, "smoke_test": bool(smoke), "best_epoch": best_epoch,
               "train_seconds": round(seconds, 1), "validation": mv, "test": mt}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    per_class.to_csv(out / "per_class_metrics_test.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(cm, index=names, columns=names).to_csv(out / "confusion_matrix_test.csv", encoding="utf-8-sig")
    pd.DataFrame({"article_id": te["article_id"], "true_label": te["label"],
                  "predicted_label": [names[i] for i in pred_test],
                  "correct": te["label_id"].to_numpy() == pred_test}).to_csv(
        out / "predictions_test.csv", index=False, encoding="utf-8-sig")

    lines = ["# Step 7, 8 and 10 report: transformer classifier" + (" (SMOKE TEST, not a real result)" if smoke else ""), "",
             f"- Created: {datetime.now():%Y-%m-%d %H:%M}",
             f"- Model: {m['name']} (encoder) with a classification layer, {len(names)} classes, "
             f"max input length {m['max_length']} tokens",
             f"- Articles: train {len(parts['train']):,}, validation {len(parts['validation']):,}, test {len(te):,}",
             f"- Training: {t['epochs']} epochs, batch size {t['batch_size']}, learning rate {t['learning_rate']}, "
             f"weight decay {t['weight_decay']}, warmup {t['warmup_ratio']}, optimizer {t['optimizer']}, "
             f"loss {t['loss']}, class weights {t['class_weights']}, fp16 {t['fp16']}, seed {t['seed']}",
             f"- Device: {device}; time {seconds / 60:.1f} minutes; best epoch (by validation macro F1): {best_epoch}", "",
             "## Training log", ""]
    lines += md_table(pd.DataFrame(history), ["epoch", "train_loss", "val_loss", "val_accuracy", "val_macro_f1"])
    lines += ["", "## Results", "",
              "| Model | Set | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    rows = [(m["name"], "validation", mv), (m["name"], "test", mt)]
    if baseline:
        rows = [("TF-IDF + logistic regression", "validation", baseline["validation"]),
                ("TF-IDF + logistic regression", "test", baseline["test"])] + rows
    for model, split, r in rows:
        lines.append(f"| {model} | {split} | {r['accuracy']:.3f} | {r['macro']['precision']:.3f} | "
                     f"{r['macro']['recall']:.3f} | {r['macro']['f1']:.3f} | {r['weighted']['f1']:.3f} |")
    lines += ["", "The model was fitted on the training set only, the best epoch was chosen on the validation set, "
              "and the test set was scored once at the end.",
              "The labels are KMeans cluster names, not human labels, so the scores show how well the model "
              "reproduces the clustering from the article text.", "",
              "## Every class on the test set", ""]
    lines += md_table(per_class.sort_values("f1", ascending=False), ["label", "precision", "recall", "f1", "support"])
    lines += ["", "## Most frequent mistakes on the test set (true class -> predicted class, articles)", ""]
    lines += [f"- {a} -> {b}: {c}" for a, b, c in top_confusions(cm, names)]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")


# ----- training (needs torch and transformers) ---------------------------------------------

def run_training(cfg, parts, names, out, epochs_override=0):
    import torch
    from torch.utils.data import DataLoader
    from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                              DataCollatorWithPadding, get_linear_schedule_with_warmup)
    try:
        from torch.amp import GradScaler, autocast
        scaler_kw, ac = {"device": "cuda"}, lambda on: autocast("cuda", enabled=on)
    except ImportError:   # older torch
        from torch.cuda.amp import GradScaler, autocast
        scaler_kw, ac = {}, lambda on: autocast(enabled=on)

    m, t, ev = cfg["model"], cfg["training"], cfg["evaluation"]
    epochs = epochs_override or int(t["epochs"])
    seed = int(t["seed"])
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        print("WARNING: no GPU found. Training on a CPU is very slow. In Colab: Runtime -> Change runtime type -> T4 GPU.")
    use_amp = bool(t["fp16"]) and device == "cuda"

    tok = AutoTokenizer.from_pretrained(m["name"])
    model = AutoModelForSequenceClassification.from_pretrained(
        m["name"], num_labels=len(names), id2label=dict(enumerate(names)),
        label2id={n: i for i, n in enumerate(names)}).to(device)

    def make(d):
        ids = tok(d["text"].tolist(), truncation=True, max_length=int(m["max_length"]))["input_ids"]
        return [{"input_ids": x, "labels": int(y)} for x, y in zip(ids, d["label_id"])]

    t0 = time.time()
    print("Tokenizing ...", flush=True)
    data = {k: make(v) for k, v in parts.items()}
    coll = DataCollatorWithPadding(tok)
    bs = int(t["batch_size"])
    g = torch.Generator()
    g.manual_seed(seed)
    train_dl = DataLoader(data["train"], batch_size=bs, shuffle=True, collate_fn=coll, generator=g)
    val_dl = DataLoader(data["validation"], batch_size=bs * 2, collate_fn=coll)
    test_dl = DataLoader(data["test"], batch_size=bs * 2, collate_fn=coll)

    if t["class_weights"]:
        counts = np.bincount(parts["train"]["label_id"], minlength=len(names)).astype(float)
        w = torch.tensor(counts.sum() / (len(names) * np.maximum(counts, 1)), dtype=torch.float, device=device)
    else:
        w = None
    if str(t["loss"]) != "cross_entropy" or str(t["optimizer"]) != "adamw":
        raise SystemExit("Only loss: cross_entropy and optimizer: adamw are supported by this script.")
    loss_fn = torch.nn.CrossEntropyLoss(weight=w)
    plain = torch.nn.CrossEntropyLoss()

    no_decay = ("bias", "LayerNorm.weight")
    groups = [{"params": [p for n, p in model.named_parameters() if not any(x in n for x in no_decay)],
               "weight_decay": float(t["weight_decay"])},
              {"params": [p for n, p in model.named_parameters() if any(x in n for x in no_decay)],
               "weight_decay": 0.0}]
    opt = torch.optim.AdamW(groups, lr=float(t["learning_rate"]))
    total = epochs * len(train_dl)
    sched = get_linear_schedule_with_warmup(opt, int(total * float(t["warmup_ratio"])), total)
    scaler = GradScaler(enabled=use_amp, **scaler_kw)

    def predict(dl):
        model.eval()
        preds, losses, n = [], 0.0, 0
        with torch.no_grad():
            for b in dl:
                b = {k: v.to(device) for k, v in b.items()}
                with ac(use_amp):
                    logits = model(input_ids=b["input_ids"], attention_mask=b["attention_mask"]).logits
                losses += float(plain(logits.float(), b["labels"])) * len(b["labels"])
                n += len(b["labels"])
                preds.append(logits.argmax(-1).cpu().numpy())
        return np.concatenate(preds), losses / max(n, 1)

    history, best_f1, best_epoch = [], -1.0, 0
    for epoch in range(1, epochs + 1):
        model.train()
        run, steps = 0.0, 0
        for i, b in enumerate(train_dl, 1):
            b = {k: v.to(device) for k, v in b.items()}
            with ac(use_amp):
                logits = model(input_ids=b["input_ids"], attention_mask=b["attention_mask"]).logits
            loss = loss_fn(logits.float(), b["labels"])
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            opt.zero_grad(set_to_none=True)
            run += float(loss)
            steps += 1
            if i % 100 == 0 or i == len(train_dl):
                print(f"epoch {epoch}/{epochs} step {i}/{len(train_dl)} loss {run / steps:.4f} "
                      f"({(time.time() - t0) / 60:.1f} min)", flush=True)
        pv, vloss = predict(val_dl)
        mv, _, _ = evaluate(parts["validation"]["label_id"].to_numpy(), pv, names, ev["averages"])
        history.append({"epoch": epoch, "train_loss": run / max(steps, 1), "val_loss": vloss,
                        "val_accuracy": mv["accuracy"], "val_macro_f1": mv["macro"]["f1"]})
        print(f"  validation: loss {vloss:.4f}, accuracy {mv['accuracy']:.3f}, macro F1 {mv['macro']['f1']:.3f}", flush=True)
        if mv["macro"]["f1"] > best_f1:
            best_f1, best_epoch = mv["macro"]["f1"], epoch
            model.save_pretrained(out / "best_model")
            tok.save_pretrained(out / "best_model")

    model = AutoModelForSequenceClassification.from_pretrained(out / "best_model").to(device)
    pv, _ = predict(val_dl)
    pt, _ = predict(test_dl)
    val_res = evaluate(parts["validation"]["label_id"].to_numpy(), pv, names, ev["averages"])
    test_res = evaluate(parts["test"]["label_id"].to_numpy(), pt, names, ev["averages"])
    return history, val_res, test_res, pt, time.time() - t0, device, best_epoch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="dataset", help="folder with train.csv, validation.csv, test.csv, label_map.json")
    ap.add_argument("--config", default="config_classification.yaml")
    ap.add_argument("--baseline", default="baseline_metrics.json", help="metrics.json of the baseline (optional)")
    ap.add_argument("--limit", type=int, default=0, help="smoke test: use only this many training articles")
    ap.add_argument("--epochs", type=int, default=0, help="override the number of epochs (smoke test)")
    args = ap.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    parts, names = load_dataset(args.dataset, args.limit, int(cfg["training"]["seed"]))
    print(f"Dataset: train {len(parts['train']):,} | validation {len(parts['validation']):,} | "
          f"test {len(parts['test']):,} | classes {len(names)}")
    baseline = None
    if Path(args.baseline).exists():
        baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    smoke = bool(args.limit)

    stamp = f"transformer_{datetime.now():%Y%m%d_%H%M%S}" + ("_smoke" if smoke else "")
    out, n = Path("models") / stamp, 1
    while out.exists():
        n += 1
        out = Path("models") / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)

    history, val_res, test_res, pred_test, seconds, device, best_epoch = run_training(cfg, parts, names, out, args.epochs)
    if args.epochs:
        cfg["training"]["epochs"] = args.epochs
    write_outputs(out, cfg, args.config, parts, names, history, val_res, test_res, pred_test,
                  baseline if not smoke else None, seconds, device, smoke, best_epoch)
    mt = test_res[0]
    print(f"\nTest: accuracy {mt['accuracy']:.3f}, macro precision {mt['macro']['precision']:.3f}, "
          f"macro recall {mt['macro']['recall']:.3f}, macro F1 {mt['macro']['f1']:.3f}, "
          f"weighted F1 {mt['weighted']['f1']:.3f}")
    print("Saved in:", out.resolve())


if __name__ == "__main__":
    main()
    