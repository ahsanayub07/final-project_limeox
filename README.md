# News scraping, clustering and classification

A pipeline that collects news articles from RSS feeds and sitemaps, cleans and summarises them, groups them into topics with KMeans, and trains a transformer that predicts the topic of a new article.

The full write-up (data sources, cleaning, features, clustering, results, limitations) is in the PDF in `docs/`.

## Results

| Step | Result |
| --- | --- |
| Articles counted in the database | 62,223 (62,210 usable after automatic checks) |
| Articles with features | 57,254 |
| Flagged as non-news or non-English pages (kept, not deleted) | 12,346 |
| Clean, clustered articles | 44,908 in 40 clusters |
| Manual check of 100 random clean articles | 75% fit their cluster (95% interval 66% to 82%) |
| Baseline: TF-IDF + logistic regression, test set | accuracy 0.611, macro F1 0.631 |
| Transformer: distilroberta-base, test set | accuracy 0.754, macro F1 0.763 |

The labels are the names of the KMeans clusters, written by hand. The test scores therefore show how well a model reproduces the clustering from the article text. They are not scores against human-written labels. Some topics overlap (for example Film/TV, Celebrity, Startups), and some non-English text may remain.

## Pipeline

| Step | What | Main files |
| --- | --- | --- |
| 1. Collect | RSS feeds and sitemaps, polite scraping with per-site limits, robots.txt respected | `src/`, `config/`, `threaded_scrape.py` |
| 2. Clean | HTML removal, Unicode normalisation, duplicate removal (URL, exact text, SimHash) | `preprocess.py` |
| 3. Summarise | Short AI summaries of article descriptions | `prepare_summarization.py`, `summarize_descriptions.py` |
| 4. Features | TF-IDF + SVD, and all-MiniLM-L6-v2 sentence embeddings | `feature_engineering.py` |
| 5. Cluster | KMeans on the embeddings (k = 40), reports per cluster | `cluster_articles_v2.py`, `flag_non_news_v2.py`, `export_final.py` |
| 6. Quality check and charts | Random manual review, charts | `review_sample.py`, `make_charts.py` |
| 7. Dataset | Labels, train / validation / test split (80/10/10, no repeated articles) | `make_dataset.py` |
| 8. Baseline | TF-IDF + logistic regression | `train_baseline.py` |
| 9. Transformer | Fine-tune distilroberta-base (run on a GPU, for example Google Colab) | `train_transformer.py` |
| 10. Try it | Type a news text, get the top categories | `predict_news.py` |

Every step writes a report (`report.md`, `final_report.md` and similar). Existing files are never overwritten: each run writes a new time-stamped folder.

## Settings

- `config_classification.yaml`: split, model, loss function, training and evaluation settings for the classification steps. The scripts read it, and a copy is saved with every result.
- `config_pipeline.yaml`: a record of the settings of the earlier steps (scraping, cleaning, features, clustering). The scripts do not read it.
- `config/`: feeds, sitemaps and scraper settings.
- `.env.example`: names of the environment variables. Copy it to `.env` and fill in your own values. Never commit `.env`.

## What is not in this repository

Data, features and trained models are left out because of their size and because they contain scraped article text (`*.csv`, `*.npy`, `*.joblib`, `*.safetensors`, backups and zip files are in `.gitignore`). Reports, configs, scripts and the documentation are included. To reproduce the results, run the steps above from the start with your own database.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

The transformer step also needs `torch` and `transformers`. A PostgreSQL database and the variables from `.env.example` are needed for the collection and cleaning steps.

## Try the classifier

After training (or downloading a trained `best_model` folder) run:

```powershell
python predict_news.py --model "models\<run folder>\best_model"
```

Paste a news text and press Enter. It prints the three most likely categories with their probabilities.

## Responsible collection

The scraper respects robots.txt, per-site request limits and Retry-After, and pauses a site after repeated 403 or 429 responses. It does not bypass logins, paywalls or CAPTCHAs. Scraped text is for study only and is not redistributed here.
