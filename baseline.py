"""Lead-3 baseline: the first three sentences of each article are its summary. Scored with ROUGE.

    python baseline.py                  # scores the validation set
    python baseline.py --split test     # only for the final comparison
"""
import argparse
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
from rouge_score import rouge_scorer


def lead(article, n=3):
    sentences = []
    for line in article.split("\n"):
        sentences += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[\"'“‘A-Z0-9])", line) if s.strip()]
        if len(sentences) >= n:
            break
    return " ".join(sentences[:n])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="validation", choices=["validation", "test"])
    ap.add_argument("--data", default="summarization_data")
    a = ap.parse_args()
    df = pd.read_csv(Path(a.data) / f"{a.split}.csv", dtype=str, keep_default_na=False)
    scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2", "rougeL"], use_stemmer=True)
    totals, by_domain, outputs = defaultdict(float), defaultdict(list), []
    for r in df.itertuples():
        prediction = lead(r.article)
        scores = scorer.score(r.summary, prediction)      # (reference, prediction)
        for name, s in scores.items():
            totals[name] += s.fmeasure
        by_domain[r.domain].append(scores["rouge1"].fmeasure)
        outputs.append((r.article_id, r.domain, r.summary, prediction, round(scores["rouge1"].fmeasure, 4)))
    n = len(df)
    report = [f"Lead-3 baseline on {a.split}: {n:,} articles (F1 scores x 100)"]
    report += [f"  {k}: {100 * v / n:.2f}" for k, v in totals.items()]
    report += ["", "ROUGE-1 by website:"]
    report += [f"  {d}: {100 * sum(v) / len(v):.2f}  ({len(v):,} articles)"
               for d, v in sorted(by_domain.items(), key=lambda x: -len(x[1]))]
    out = Path("reports/summarization")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"lead3_{a.split}.txt").write_text("\n".join(report), encoding="utf-8")
    results = pd.DataFrame(outputs, columns=["article_id", "domain", "reference", "lead3", "rouge1"])
    results.to_csv(out / f"lead3_{a.split}.csv", index=False, encoding="utf-8-sig")
    print("\n".join(report))
    print("\n=== 8 random examples: check that each REFERENCE is a real summary ===")
    for r in results.sample(min(8, n), random_state=1).itertuples():
        print(f"\n[{r.domain}] id {r.article_id}\nREFERENCE: {r.reference}\nLEAD-3:    {r.lead3[:500]}")


if __name__ == "__main__":
    main()
    