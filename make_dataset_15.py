"""Steps 5 and 9: give every clean article its category label and split the data. Nothing is deleted.

Run from D:\\transformer project with the .venv active:
  python make_dataset_15.py

What it does:
  1. Reads the clean, clustered articles of the final export (articles_clean_final.csv).
  2. The label of an article is its cluster name (one cluster = one category, as in the task).
  3. Reads the start of each article's text from the database (read only) and builds the
     model input: title + the first part of the article. The AI summary is NOT used, because
     the clusters were made from title + summary.
  4. Splits the articles into train / validation / test (80 / 10 / 10 by default), keeping the
     class shares equal in every part. Articles with the same title, or the same article start,
     are always put in the SAME part, so no text repeats across train, validation and test.
  5. Writes a NEW folder  datasets\\classification_<date_time>\\  with train.csv, validation.csv,
     test.csv, label_map.json, class_counts.csv, split_report.md and a copy of the config.
All settings are in config_classification.yaml (created with defaults on the first run, and
never overwritten). Existing files and folders are never overwritten.
"""
import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

CONFIG_PATH = Path("config_classification_15.yaml")

DEFAULT_CONFIG = {
    "data": {
        "export_folder": "features\\run_20261203_212825\\final_export_20261205_184820",
        "content_chars": 1500,
        "min_input_words": 20,
        "min_class_size": 100,
        "output_root": "datasets_15",
        "input_mode": "summary_plus_content",
        "label_groups_file": "label_groups_15.yaml",
    },
    "split": {"train": 0.8, "validation": 0.1, "test": 0.1, "seed": 42},
    "baseline": {"model": "tfidf + logistic regression", "max_features": 100000,
                 "ngram_range": [1, 2], "min_df": 3, "C": 4.0, "max_iter": 300},
    "model": {"name": "distilroberta-base", "max_length": 384},
    "training": {"epochs": 4, "batch_size": 32, "learning_rate": 3.0e-5, "weight_decay": 0.01,
                 "warmup_ratio": 0.1, "optimizer": "adamw", "loss": "cross_entropy",
                 "class_weights": False, "fp16": True, "seed": 42},
    "evaluation": {"averages": ["macro", "weighted"], "per_class": True, "confusion_matrix": True},
}


def load_config(path=CONFIG_PATH):
    """Reads the config. Writes the default one first if the file does not exist."""
    created = False
    if not path.exists():
        path.write_text(yaml.safe_dump(DEFAULT_CONFIG, sort_keys=False, allow_unicode=True),
                        encoding="utf-8")
        created = True
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    for section, values in DEFAULT_CONFIG.items():
        if section not in cfg:
            raise SystemExit(f"{path} has no '{section}' section. Fix it or move the file away "
                             f"so a new one is made.")
        for key in values:
            if key not in cfg[section]:
                raise SystemExit(f"{path}: '{section}.{key}' is missing.")
    s = cfg["split"]
    if abs(s["train"] + s["validation"] + s["test"] - 1) > 1e-6:
        raise SystemExit("split.train + split.validation + split.test must be 1.")
    return cfg, created


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", str(t).lower()).strip()


def start_hash(text):
    t = re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()[:300]
    return hashlib.sha1(t.encode("utf-8")).hexdigest() if len(t) >= 100 else ""


def make_groups(titles, contents):
    """One group id per row. Rows that share a title or an article start end up in one group."""
    n = len(titles)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    seen = {}
    for i in range(n):
        keys = []
        t = norm_title(titles[i])
        if len(t) >= 3:
            keys.append(("t", t))
        h = start_hash(contents[i])
        if h:
            keys.append(("c", h))
        for k in keys:
            if k in seen:
                a, b = find(i), find(seen[k])
                if a != b:
                    parent[b] = a
            else:
                seen[k] = i
    return np.array([find(i) for i in range(n)])


def split_indices(y, groups, test_frac, val_frac, seed):
    """Train / validation / test row positions: stratified by class, never splitting a group."""
    from sklearn.model_selection import StratifiedGroupKFold
    idx = np.arange(len(y))
    k1 = round(1 / test_frac)
    rest, test = next(StratifiedGroupKFold(n_splits=k1, shuffle=True, random_state=seed)
                      .split(idx, y, groups))
    k2 = round((1 - test_frac) / val_frac)
    tr, va = next(StratifiedGroupKFold(n_splits=k2, shuffle=True, random_state=seed)
                  .split(rest, y[rest], groups[rest]))
    return rest[tr], rest[va], test


def fetch_content(ids, chars):
    """Reads the first `chars` characters of each article from the database (read only)."""
    from src.database.db import connect
    out = {}
    with connect() as c:
        for i in range(0, len(ids), 5000):
            chunk = [int(x) for x in ids[i:i + 5000]]
            cur = c.execute("SELECT article_id, left(content, %s) FROM public.articles "
                            "WHERE article_id = ANY(%s::bigint[])", (int(chars), chunk))
            for aid, text in cur.fetchall():
                out[int(aid)] = text
    return out


def build_dataset(clean, content, cfg):
    """clean: DataFrame from articles_clean_final.csv. content: dict article_id -> text start.
    Returns (data DataFrame with split column, label_map dict, info dict)."""
    d = clean.copy()
    d = d[d["cluster"].notna()].copy()
    d["cluster"] = d["cluster"].astype(int)
    pairs = d.groupby("cluster")["cluster_name"].nunique()
    if (pairs > 1).any():
        raise SystemExit("A cluster has more than one name. Wrong file? Nothing was written.")
    d["feature_text"] = d["text"].fillna("").astype(str)   # title + AI summary, as used for clustering
    groups_file = cfg["data"].get("label_groups_file", "")
    if groups_file:
        g = yaml.safe_load(Path(groups_file).read_text(encoding="utf-8"))["groups"]
        name_to_group = {}
        for gname, members in g.items():
            for m in members:
                if m in name_to_group:
                    raise SystemExit(f"'{m}' is listed twice in {groups_file}. Nothing was written.")
                name_to_group[m] = gname
        unknown = sorted(set(d["cluster_name"]) - set(name_to_group))
        if unknown:
            raise SystemExit(f"These cluster names are not in {groups_file}: {unknown}. Nothing was written.")
        order_g = {gname: i for i, gname in enumerate(g)}
        d["cluster_name"] = d["cluster_name"].map(name_to_group)
        d["cluster"] = d["cluster_name"].map(order_g)
    d["content"] = d["article_id"].map(content)
    info = {"rows_in": int(len(d)), "no_content": int(d["content"].isna().sum())}
    body = d["content"].fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    if cfg["data"].get("input_mode", "content") == "summary_plus_content":
        d["text"] = (d["feature_text"].str.strip() + ". " + body).str.strip(". ")
    else:
        d["text"] = (d["title"].fillna("").astype(str).str.strip() + ". " + body).str.strip(". ")
    short = d["text"].str.split().str.len() < cfg["data"]["min_input_words"]
    info["too_short_dropped"] = int(short.sum())
    d = d[~short].copy()

    counts = d["cluster"].value_counts()
    small = counts[counts < cfg["data"]["min_class_size"]].index
    info["small_classes_dropped"] = [int(c) for c in small]
    d = d[~d["cluster"].isin(small)].copy().reset_index(drop=True)

    order = sorted(d["cluster"].unique())
    label_id = {c: i for i, c in enumerate(order)}
    d["label_id"] = d["cluster"].map(label_id)
    d["label"] = d["cluster_name"]
    label_map = {int(label_id[c]): {"label": d.loc[d["cluster"] == c, "label"].iloc[0],
                                    "cluster": int(c)} for c in order}

    groups = make_groups(d["title"].tolist(), d["content"].fillna("").tolist())
    s = cfg["split"]
    tr, va, te = split_indices(d["label_id"].to_numpy(), groups, s["test"], s["validation"], s["seed"])
    d["split"] = ""
    d.loc[d.index[tr], "split"] = "train"
    d.loc[d.index[va], "split"] = "validation"
    d.loc[d.index[te], "split"] = "test"
    d["group"] = groups
    info["groups"] = int(len(set(groups)))
    info["largest_group"] = int(pd.Series(groups).value_counts().max())
    return d, label_map, info


def leakage_checks(d):
    """Counts of ids, groups, titles and article starts that appear in more than one part."""
    res = {}
    parts = {k: d[d["split"] == k] for k in ("train", "validation", "test")}
    pairs = [("train", "validation"), ("train", "test"), ("validation", "test")]
    keys = {
        "article_id": lambda p: set(p["article_id"]),
        "group": lambda p: set(p["group"]),
        "title": lambda p: {norm_title(t) for t in p["title"] if len(norm_title(t)) >= 3},
        "article start": lambda p: {h for h in (start_hash(x) for x in p["content"].fillna("")) if h},
    }
    for name, f in keys.items():
        sets = {k: f(p) for k, p in parts.items()}
        res[name] = sum(len(sets[a] & sets[b]) for a, b in pairs)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(CONFIG_PATH))
    args = ap.parse_args()
    cfg, created = load_config(Path(args.config))
    if created:
        print(f"Config file created: {args.config} (default settings). You can edit it, then run again "
              f"if you want other settings. Continuing with the defaults.")
    ef = str(cfg["data"]["export_folder"])
    if "*" in ef:   # a pattern such as features\\run_x\\final_export_k15_*: the newest match is used
        found = sorted(Path(".").glob(ef))
        if not found:
            raise SystemExit(f"No folder matches {ef}. Run export_k15.py first.")
        ef = str(found[-1])
    export = Path(ef)
    src = export / "articles_clean_final.csv"
    if not src.exists():
        raise SystemExit(f"File not found: {src}")
    clean = pd.read_csv(src)
    clean = clean[clean["is_clean"].astype(str).str.lower() == "true"]
    print(f"Clean clustered articles: {len(clean):,}. Reading article text from the database ...")
    content = fetch_content(clean["article_id"].tolist(), cfg["data"]["content_chars"])
    d, label_map, info = build_dataset(clean, content, cfg)
    checks = leakage_checks(d)
    if any(checks.values()):
        raise SystemExit(f"Overlap between train / validation / test found: {checks}. "
                         f"Nothing was written.")

    stamp = f"classification_{datetime.now():%Y%m%d_%H%M%S}"
    root = Path(cfg["data"]["output_root"])
    out, n = root / stamp, 1
    while out.exists():
        n += 1
        out = root / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)

    cols = ["article_id", "domain", "title", "text", "label", "label_id"]
    for part in ("train", "validation", "test"):
        d[d["split"] == part][cols].to_csv(out / f"{part}.csv", index=False, encoding="utf-8-sig")
    (out / "label_map.json").write_text(json.dumps(label_map, indent=2, ensure_ascii=False), encoding="utf-8")
    table = (d.pivot_table(index=["label_id", "label"], columns="split", values="article_id",
                           aggfunc="count", fill_value=0)
             .reindex(columns=["train", "validation", "test"], fill_value=0))
    table["total"] = table.sum(axis=1)
    table.reset_index().to_csv(out / "class_counts.csv", index=False, encoding="utf-8-sig")
    shutil.copy(args.config, out / "config_used.yaml")

    sizes = d["split"].value_counts()
    lines = ["# Step 5 and 9 report (15-category version): labels and data split", "",
             f"- Created: {datetime.now():%Y-%m-%d %H:%M}",
             f"- Source: {src}",
             f"- Clean clustered articles read: {info['rows_in']:,}",
             f"- Dropped, article start missing in the database: {info['no_content']:,} (kept with title only if long enough)",
             f"- Dropped, model input shorter than {cfg['data']['min_input_words']} words: {info['too_short_dropped']:,}",
             f"- Dropped, class smaller than {cfg['data']['min_class_size']} articles: {info['small_classes_dropped'] or 'none'}",
             f"- Articles in the dataset: {len(d):,} in {len(label_map)} classes", "",
             "## How the labels were made", "",
             (("Each article's label is a category made by merging hand-named KMeans clusters "
                 f"(embeddings of title + AI summary) into {len(label_map)} broader categories, as listed in "
                 f"{cfg['data'].get('label_groups_file')}. ") if cfg['data'].get('label_groups_file') else
                (f"Each article's label is the hand-written name of its KMeans cluster (embeddings of title + AI summary, "
                 f"k = {len(label_map)}). "))
             + ("The model input is the title + AI summary used for clustering, followed by the first "
                f"{cfg['data']['content_chars']} characters of the article. "
                if cfg['data'].get('input_mode') == 'summary_plus_content' else
                f"The model input is the title plus the first {cfg['data']['content_chars']} characters of the article. ")
             + "Because the clusters were made from the same title + summary, using it as input helps the model "
               "reproduce the labels.",
             "The labels are not human labels. A manual check of 100 random articles (done by Claude, not by a person) "
             "was made only for the earlier 40-cluster version (75% fitted their cluster name); no such check was made "
             "for this version. A model can at best copy the clustering, so test scores show how well it "
             "reproduces these labels, not a true topic accuracy.", "",
             "## Split", "",
             f"- Seed {cfg['split']['seed']}; shares {cfg['split']['train']} / {cfg['split']['validation']} / {cfg['split']['test']}.",
             f"- Train {sizes.get('train', 0):,}, validation {sizes.get('validation', 0):,}, test {sizes.get('test', 0):,}.",
             f"- Class shares are kept equal in every part (stratified). Articles with the same title or the same "
             f"article start are in one group ({info['groups']:,} groups, largest {info['largest_group']:,} articles) "
             f"and a group is never split.", "",
             "## Overlap check between train, validation and test", "",
             "| What | Items found in more than one part |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in checks.items()]
    lines += ["", "## Articles per class", "",
              "| id | class | train | validation | test | total |", "| --- | --- | --- | --- | --- | --- |"]
    for (lid, lab), r in table.iterrows():
        lines.append(f"| {lid} | {lab} | {r['train']:,} | {r['validation']:,} | {r['test']:,} | {r['total']:,} |")
    lines += ["", "All settings of this step are in config_used.yaml (a copy of the config file)."]
    (out / "split_report.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"\nDataset: {len(d):,} articles, {len(label_map)} classes")
    print(f"Train {sizes.get('train', 0):,} | validation {sizes.get('validation', 0):,} | test {sizes.get('test', 0):,}")
    print("Overlap check (all must be 0):", checks)
    print("Largest group:", info["largest_group"], "| groups:", f"{info['groups']:,}")
    print("\nSaved in:", out.resolve())


if __name__ == "__main__":
    main()
    