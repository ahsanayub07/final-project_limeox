# News scraping, clustering and classification

A pipeline that collects news articles from RSS feeds and sitemaps, cleans and summarises them, groups them into topics with KMeans (final version: 15 clusters), and trains a transformer that predicts the topic of a new article.

The full write-up (data sources, cleaning, features, clustering, results, limitations) is in the PDF in `docs/`.

## Results

| Step | Result |
| --- | --- |
| Articles counted in the database | 62,223 (62,210 usable after automatic checks) |
| Articles with features | 57,254 |
| Flagged as non-news or non-English pages (kept, not deleted) | 12,346 |
| Clean, clustered articles | 44,908 |
| Final clustering | KMeans, k = 15, hand-written cluster names |

Classification on the test set (4,488 articles, scored once):

| Version | Model | Accuracy | Macro F1 |
| --- | --- | --- | --- |
| **Final: 15 clusters** | TF-IDF + logistic regression | 0.700 | 0.722 |
| **Final: 15 clusters** | distilroberta-base | **0.836** | **0.843** |
| First experiment: 40 clusters | TF-IDF + logistic regression | 0.611 | 0.631 |
| First experiment: 40 clusters | distilroberta-base | 0.754 | 0.763 |

The 15-cluster version uses the title and AI summary (the text the clusters were made from) plus the start of the article as model input, with 384 tokens and 4 epochs. The gain over the 40-cluster version comes from fewer classes and the summary in the input together; we did not test them separately. Validation accuracy of the final transformer is 0.856; the test accuracy of 0.836 is the number to quote.

The labels are the names of the KMeans clusters, written by hand. The test scores therefore show how well a model reproduces the clustering from the article text. They are not scores against human-written labels. A manual check of 100 random articles (done by Claude, not by a person) was made for the 40-cluster version only (75% fit their cluster). Some topics overlap (for example "Startups, business and tech leaders" acts as a catch-all class), and some non-English text may remain.

## Pipeline

| Step | What | Main files |
| --- | --- | --- |
| 1. Collect | RSS feeds and sitemaps, polite scraping with per-site limits, robots.txt respected | `src/`, `config/`, `threaded_scrape.py` |
| 2. Clean | HTML removal, Unicode normalisation, duplicate removal (URL, exact text, SimHash) | `preprocess.py` |
| 3. Summarise | Short AI summaries of article descriptions | `prepare_summarization.py`, `summarize_descriptions.py` |
| 4. Features | TF-IDF + SVD, and all-MiniLM-L6-v2 sentence embeddings | `feature_engineering.py` |
| 5. Cluster | KMeans on the embeddings: first k = 40 (`export_final.py`), final k = 15 (`export_k15.py`, names in `names_k15.yaml`); flagged pages are left out, not deleted | `cluster_articles_v2.py`, `flag_non_news_v2.py`, `export_final.py`, `export_k15.py` |
| 6. Quality check and charts | Random manual review, charts | `review_sample.py`, `make_charts.py` |
| 7. Dataset | Labels, train / validation / test split (80/10/10, no repeated articles) | `make_dataset.py` (40 clusters), `make_dataset_15.py` (final) |
| 8. Baseline | TF-IDF + logistic regression | `train_baseline.py` |
| 9. Transformer | Fine-tune distilroberta-base (run on a GPU, for example Google Colab) | `train_transformer.py` |
| 10. Try it | Type a news text, get the top categories | `predict_news.py` |
| 11. Samples | Small sample CSV files for GitHub | `make_samples.py` |

Every step writes a report (`report.md`, `final_report.md` and similar). Existing files are never overwritten: each run writes a new time-stamped folder.

## Settings

- `config_classification_15.yaml`: split, model, loss function, training and evaluation settings of the final 15-cluster version. The scripts read it, and a copy is saved with every result.
- `config_classification.yaml`: the same settings for the first 40-cluster experiment.
- `label_groups_15.yaml`: a hand-made merge of the 40 clusters into 15 groups. It was not used for the final version, which is a real KMeans clustering with k = 15.
- `config_pipeline.yaml`: a record of the settings of the earlier steps (scraping, cleaning, features, clustering). The scripts do not read it.
- `config/`: feeds, sitemaps and scraper settings.
- `.env.example`: names of the environment variables. Copy it to `.env` and fill in your own values. Never commit `.env`.

## What is not in this repository

Data, features and trained models are left out because of their size and because they contain scraped article text (`*.csv`, `*.npy`, `*.joblib`, `*.safetensors`, backups and zip files are in `.gitignore`). Reports, configs, scripts and the documentation are included. The `samples/` folder holds 6-row samples of the main CSV files and the result tables (per-class scores, confusion matrix, cluster lists). To reproduce the results, run the steps above from the start with your own database.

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
python predict_news.py --model "models\<run folder>\best_model" --labels "datasets_15\<dataset folder>\label_map.json"
```

Use the `label_map.json` of the dataset the model was trained on (the labels file decides the category names).

Paste a news text and press Enter. It prints the three most likely categories with their probabilities.

## Responsible collection

The scraper respects robots.txt, per-site request limits and Retry-After, and pauses a site after repeated 403 or 429 responses. It does not bypass logins, paywalls or CAPTCHAs. Scraped text is for study only and is not redistributed here.
