"""Charts for the report. Reads the final export, writes PNG pictures. Nothing is changed.

Run from D:\\transformer project with the .venv active:
  python make_charts.py
(needs matplotlib:  pip install matplotlib)

Writes a NEW folder  <final_export folder>\\charts_<date_time>\\  with:
  1_cluster_sizes.png    clean articles per cluster
  2_websites.png         articles per website, clean and flagged
  3_flag_reasons.png     why articles were flagged
  4_years.png            clean articles per publication year
Existing files are never overwritten.
"""
import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd

RUN_DEFAULT = Path("features") / "run_20261203_212825"
BLUE, GREY, ORANGE = "#2a6fb0", "#9aa5b1", "#d9822b"


def newest_export(run):
    folders = sorted(Path(run).glob("final_export_*"))
    if not folders:
        raise SystemExit("No final_export_* folder found. Run export_final.py first.")
    return folders[-1]


def make_all(df, out_dir, plt):
    """df = articles_final.csv. Returns the list of written files."""
    written = []

    def save(fig, name):
        path = out_dir / name
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        written.append(path)

    clean = df[df["is_clean"] & df["cluster"].notna()]
    s = clean["cluster_name"].value_counts().sort_values()
    fig, ax = plt.subplots(figsize=(9, 10))
    ax.barh(s.index, s.values, color=BLUE)
    ax.set_title(f"Clean articles per cluster (total {len(clean):,})")
    ax.set_xlabel("Articles")
    save(fig, "1_cluster_sizes.png")

    by = df.assign(state=df["is_clean"].map({True: "clean", False: "flagged"}))
    t = by.groupby(["domain", "state"]).size().unstack(fill_value=0)
    for c in ("clean", "flagged"):
        if c not in t:
            t[c] = 0
    t = t.assign(total=t["clean"] + t["flagged"]).sort_values("total").tail(15)
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(t.index, t["clean"], color=BLUE, label="clean")
    ax.barh(t.index, t["flagged"], left=t["clean"], color=ORANGE, label="flagged (not deleted)")
    ax.set_title("Articles per website")
    ax.set_xlabel("Articles")
    ax.legend()
    save(fig, "2_websites.png")

    f = df[df["flag_round"].notna()]["flag_reason"].value_counts().head(12).sort_values()
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(f.index, f.values, color=ORANGE)
    ax.set_title(f"Why articles were flagged (total {int(df['flag_round'].notna().sum()):,})")
    ax.set_xlabel("Articles")
    save(fig, "3_flag_reasons.png")

    year = pd.to_datetime(clean["published_at"], errors="coerce", utc=True).dt.year.dropna().astype(int)
    y = year.value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(y.index.astype(str), y.values, color=BLUE)
    ax.set_title("Clean articles per publication year (dates in the sources can be wrong)")
    ax.set_ylabel("Articles")
    ax.tick_params(axis="x", rotation=60)
    save(fig, "4_years.png")
    return written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", default="", help="a final_export folder (default: the newest)")
    args = ap.parse_args()
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        raise SystemExit("matplotlib is not installed. Run:  pip install matplotlib")
    export = Path(args.export) if args.export else newest_export(RUN_DEFAULT)
    df = pd.read_csv(export / "articles_final.csv", usecols=[
        "domain", "published_at", "cluster", "cluster_name", "flag_round", "flag_reason", "is_clean"])
    out = export / f"charts_{datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=False)
    for p in make_all(df, out, plt):
        print("Saved:", p.resolve())


if __name__ == "__main__":
    main()
    