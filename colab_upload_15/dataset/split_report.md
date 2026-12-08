# Step 5 and 9 report (15-category version): labels and data split

- Created: 2026-12-07 19:03
- Source: features\run_20261203_212825\final_export_k15_20261207_185200\articles_clean_final.csv
- Clean clustered articles read: 44,908
- Dropped, article start missing in the database: 0 (kept with title only if long enough)
- Dropped, model input shorter than 20 words: 0
- Dropped, class smaller than 100 articles: none
- Articles in the dataset: 44,908 in 15 classes

## How the labels were made

Each article's label is the hand-written name of its KMeans cluster (embeddings of title + AI summary, k = 15). The model input is the title + AI summary used for clustering, followed by the first 1500 characters of the article. Because the clusters were made from the same title + summary, using it as input helps the model reproduce the labels.
The labels are not human labels. A manual check of 100 random articles (done by Claude, not by a person) was made only for the earlier 40-cluster version (75% fitted their cluster name); no such check was made for this version. A model can at best copy the clustering, so test scores show how well it reproduces these labels, not a true topic accuracy.

## Split

- Seed 42; shares 0.8 / 0.1 / 0.1.
- Train 35,927, validation 4,493, test 4,488.
- Class shares are kept equal in every part (stratified). Articles with the same title or the same article start are in one group (42,970 groups, largest 901 articles) and a group is never split.

## Overlap check between train, validation and test

| What | Items found in more than one part |
| --- | --- |
| article_id | 0 |
| group | 0 |
| title | 0 |
| article start | 0 |

## Articles per class

| id | class | train | validation | test | total |
| --- | --- | --- | --- | --- | --- |
| 0 | Science, space and nature research | 2,879 | 360 | 360 | 3,599 |
| 1 | Startups, business and tech leaders | 3,029 | 379 | 378 | 3,786 |
| 2 | Courts, law and Trump | 2,545 | 319 | 318 | 3,182 |
| 3 | Sports results | 1,812 | 227 | 226 | 2,265 |
| 4 | War and world politics | 1,891 | 237 | 236 | 2,364 |
| 5 | Local US news, elections and weather | 2,725 | 341 | 340 | 3,406 |
| 6 | Film, TV, culture and people | 2,875 | 360 | 359 | 3,594 |
| 7 | Pakistan news and politics | 1,757 | 220 | 219 | 2,196 |
| 8 | Crime, police and accidents | 2,114 | 264 | 264 | 2,642 |
| 9 | Gadgets, apps and consumer tech | 3,557 | 445 | 444 | 4,446 |
| 10 | Stock market and earnings | 2,244 | 280 | 281 | 2,805 |
| 11 | AI and big tech companies | 2,304 | 288 | 288 | 2,880 |
| 12 | Economy, oil, inflation and rates | 2,000 | 249 | 250 | 2,499 |
| 13 | Cell, gene and disease research | 1,769 | 221 | 221 | 2,211 |
| 14 | Health, brain and public health studies | 2,426 | 303 | 304 | 3,033 |

All settings of this step are in config_used.yaml (a copy of the config file).