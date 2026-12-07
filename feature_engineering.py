"""Feature engineering for news-article clustering.

Run from D:\\transformer project with the .venv active:
  python feature_engineering.py                  TF-IDF + SVD (LSA) features + metadata
  python feature_engineering.py --embeddings     also sentence embeddings (needs sentence-transformers)

What it does (the database is only READ, nothing is changed):
  - Takes the articles that are usable and not near-duplicates (the same set that was summarized).
  - Text for each article = title + AI summary. If there is no summary, it uses title +
    description + the first words of the article, and marks the row as a fallback.
  - TF-IDF (words and word pairs) -> TruncatedSVD (LSA) -> L2 normalisation.
  - Optional sentence embeddings (all-MiniLM-L6-v2).
  - Metadata features (lengths, year) saved separately. The website name is NOT a feature,
    so clusters form by topic and not by publisher.
  - Everything goes into a NEW folder: features\\run_<date_time>\\ . Old files are never touched.
"""
import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

MIN_SUMMARY_WORDS = 3
FALLBACK_CONTENT_WORDS = 60
YEAR_MIN, YEAR_MAX = 2000, 2026   # dates outside this range are clipped (some old dates look odd)
TOKEN_RE = r"(?u)\b[a-zA-Z][a-zA-Z]+\b"   # words only, numbers are dropped
# Publisher names are not topics, so they are removed from the word features.
BRAND_STOP_WORDS = ["bbc", "cnbc", "cbs", "cbsnews", "techcrunch", "theverge", "npr",
                    "sciencedaily", "epaper"]
AUDIO_RE = r"\bBBC Audio\b"   # BBC radio / podcast episode pages (not news articles)

SQL = """
SELECT a.article_id, a.domain, a.title, a.description,
       left(a.content, 1200) AS content_start,
       a.published_at, a.word_count, s.summary, s.status AS summary_status
FROM public.articles a
JOIN public.articles_cleaned c ON c.article_id = a.article_id
LEFT JOIN public.article_summaries s ON s.article_id = a.article_id
WHERE c.is_usable IS TRUE AND c.flag_near_duplicate IS NOT TRUE
ORDER BY a.article_id
"""


def words(text):
    return len(str(text or "").split())


def first_words(text, n):
    return " ".join(str(text or "").split()[:n])


def clean_text(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def build_text(row):
    """Return (text, source). source is 'summary' or 'fallback'."""
    title = clean_text(row.get("title"))
    summary = clean_text(row.get("summary"))
    if row.get("summary_status") == "done" and words(summary) >= MIN_SUMMARY_WORDS:
        return f"{title}. {summary}".strip(". "), "summary"
    desc = clean_text(row.get("description"))
    body = first_words(row.get("content_start"), FALLBACK_CONTENT_WORDS)
    return " ".join(p for p in (title + ".", desc, body) if p.strip(". ")), "fallback"


def build_dataframe(raw):
    """raw = DataFrame from the SQL above. Adds text, text_source and metadata columns."""
    df = raw.copy()
    built = [build_text(r) for r in df.to_dict("records")]
    df["text"] = [b[0] for b in built]
    df["text_source"] = [b[1] for b in built]
    df = df[df["text"].str.split().str.len() >= 3].reset_index(drop=True)
    return df


def audio_programme_mask(df):
    """True for BBC radio/podcast episode pages. Only BBC domains are checked."""
    bbc = df["domain"].fillna("").str.contains(r"(?:^|\.)bbc\.(?:com|co\.uk)$", case=False)
    return bbc & df["text"].str.contains(AUDIO_RE, case=False, na=False)


def metadata_features(df):
    """Small numeric features, standardised. Returns (array, column names)."""
    pub = pd.to_datetime(df["published_at"], errors="coerce", utc=True)
    year = pub.dt.year.fillna(YEAR_MAX).clip(YEAR_MIN, YEAR_MAX)
    cols = {
        "log_word_count": np.log1p(pd.to_numeric(df["word_count"], errors="coerce").fillna(0)),
        "log_text_words": np.log1p(df["text"].str.split().str.len()),
        "title_words": df["title"].fillna("").str.split().str.len(),
        "year": year,
        "has_summary": (df["text_source"] == "summary").astype(float),
    }
    m = pd.DataFrame(cols).astype(float)
    std = m.std(ddof=0).replace(0, 1)
    return ((m - m.mean()) / std).to_numpy(dtype=np.float32), list(m.columns)


def tfidf_lsa(texts, n_components, max_features):
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import Normalizer

    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    stop = sorted(set(ENGLISH_STOP_WORDS) | set(BRAND_STOP_WORDS))
    vec = TfidfVectorizer(lowercase=True, stop_words=stop, token_pattern=TOKEN_RE,
                          ngram_range=(1, 2), min_df=5, max_df=0.5, sublinear_tf=True,
                          max_features=max_features, dtype=np.float32)
    tfidf = vec.fit_transform(texts)
    n = max(2, min(n_components, tfidf.shape[1] - 1, tfidf.shape[0] - 1))
    svd = TruncatedSVD(n_components=n, random_state=42)
    reduced = Normalizer(copy=False).fit_transform(svd.fit_transform(tfidf))
    return tfidf, vec, reduced.astype(np.float32), float(svd.explained_variance_ratio_.sum())


def top_terms(tfidf, vec, k=40):
    mean = np.asarray(tfidf.mean(axis=0)).ravel()
    names = vec.get_feature_names_out()
    idx = np.argsort(mean)[::-1][:k]
    return [(str(names[i]), round(float(mean[i]), 5)) for i in idx]


def embed(texts, model_name, batch_size):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name)
    return model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                        show_progress_bar=True).astype(np.float32)


def load_from_database():
    from src.database.db import connect
    with connect() as c:
        cur = c.execute(SQL)
        cols = [d.name for d in cur.description]
        rows = cur.fetchall()
    return pd.DataFrame(rows, columns=cols)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embeddings", action="store_true", help="also make sentence embeddings")
    ap.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2")
    ap.add_argument("--batch", type=int, default=64, help="embedding batch size")
    ap.add_argument("--svd", type=int, default=200, help="SVD dimensions")
    ap.add_argument("--max-features", type=int, default=50000)
    ap.add_argument("--limit", type=int, default=0, help="use only the first N articles (test)")
    ap.add_argument("--keep-audio", action="store_true",
                    help="keep BBC Audio episode pages (default: leave them out of the features)")
    args = ap.parse_args()
    t0 = time.time()

    raw = load_from_database()
    if args.limit:
        raw = raw.head(args.limit)
    df = build_dataframe(raw)
    audio = audio_programme_mask(df)
    n_audio = int(audio.sum())
    audio_rows = df[audio][["article_id", "domain", "title"]]
    if not args.keep_audio:
        df = df[~audio].reset_index(drop=True)
    print(f"BBC Audio episode pages found: {n_audio:,} "
          f"({'kept' if args.keep_audio else 'left out of the features'})")
    print(f"Articles used: {len(df):,} (from {len(raw):,} read)")
    print("Text source:", df["text_source"].value_counts().to_dict())

    stamp = f"run_{datetime.now():%Y%m%d_%H%M%S}"
    out, n = Path("features") / stamp, 1
    while out.exists():   # never reuse or overwrite an existing folder
        n += 1
        out = Path("features") / f"{stamp}_{n}"
    out.mkdir(parents=True, exist_ok=False)

    print("TF-IDF + SVD ...", flush=True)
    tfidf, vec, lsa, var = tfidf_lsa(df["text"].tolist(), args.svd, args.max_features)
    np.save(out / "features_tfidf_svd.npy", lsa)
    import scipy.sparse as sp
    sp.save_npz(out / "tfidf_sparse.npz", tfidf)
    (out / "tfidf_vocabulary.json").write_text(
        json.dumps(list(vec.get_feature_names_out()), ensure_ascii=False), encoding="utf-8")

    meta, meta_cols = metadata_features(df)
    np.save(out / "features_metadata.npy", meta)

    emb_shape = None
    if args.embeddings:
        try:
            print(f"Embeddings with {args.model} (this can take a long time on a CPU) ...", flush=True)
            emb = embed(df["text"].tolist(), args.model, args.batch)
            np.save(out / "features_embeddings.npy", emb)
            emb_shape = list(emb.shape)
        except ImportError:
            print("sentence-transformers is not installed. Skipped embeddings. "
                  "TF-IDF features are saved.")

    if n_audio and not args.keep_audio:
        audio_rows.to_csv(out / "excluded_audio_programmes.csv", index=False, encoding="utf-8-sig")
    keep = ["article_id", "domain", "title", "text_source", "published_at", "word_count"]
    df[keep].to_csv(out / "articles_meta.csv", index=False, encoding="utf-8-sig")
    df[["article_id", "text"]].to_csv(out / "texts.csv", index=False, encoding="utf-8-sig")

    report = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "articles": int(len(df)),
        "audio_programme_pages_found": n_audio,
        "audio_programme_pages_kept": bool(args.keep_audio),
        "brand_stop_words": BRAND_STOP_WORDS,
        "text_source_counts": {k: int(v) for k, v in df["text_source"].value_counts().items()},
        "average_text_words": round(float(df["text"].str.split().str.len().mean()), 1),
        "tfidf_matrix_shape": list(tfidf.shape),
        "svd_dimensions": int(lsa.shape[1]),
        "svd_explained_variance": round(var, 4),
        "embeddings_shape": emb_shape,
        "metadata_columns": meta_cols,
        "top_terms_by_mean_tfidf": top_terms(tfidf, vec),
        "articles_by_domain": {k: int(v) for k, v in df["domain"].value_counts().items()},
        "seconds": round(time.time() - t0, 1),
        "notes": ["Website name is not part of any feature vector.",
                  "Row order is the same in every file and in articles_meta.csv.",
                  "Fallback rows use title + description + the first article words."],
    }
    (out / "feature_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nSaved in:", out.resolve())
    print(f"  TF-IDF matrix {tfidf.shape}, SVD {lsa.shape}, explained variance {var:.1%}")
    print("  Top terms:", ", ".join(t for t, _ in report["top_terms_by_mean_tfidf"][:15]))
    print(f"  Time: {report['seconds']} s")


if __name__ == "__main__":
    main()
    