# Step 5 and 9 report: labels and data split

- Created: 2026-12-05 23:51
- Source: features\run_20261203_212825\final_export_20261205_184820\articles_clean_final.csv
- Clean clustered articles read: 44,908
- Dropped, article start missing in the database: 0 (kept with title only if long enough)
- Dropped, model input shorter than 20 words: 0
- Dropped, class smaller than 100 articles: none
- Articles in the dataset: 44,908 in 40 classes

## How the labels were made

Each article's label is the name of its KMeans cluster (embeddings of title + AI summary, k = 40). The model input is the title plus the first 1500 characters of the article. The summary is not part of the input.
The labels are not human labels. In a check of 100 random articles (done by Claude, not by a person), 75% fitted their cluster name. So a model can at best copy the clustering, and test scores show how well it reproduces these labels, not a true topic accuracy.

## Split

- Seed 42; shares 0.8 / 0.1 / 0.1.
- Train 35,903, validation 4,517, test 4,488.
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
| 0 | Inflation, Fed and bonds | 663 | 82 | 83 | 828 |
| 1 | Apps and social media | 1,015 | 126 | 126 | 1,267 |
| 2 | Jim Cramer stock advice (CNBC) | 385 | 96 | 48 | 529 |
| 3 | AI and big tech companies | 1,798 | 224 | 225 | 2,247 |
| 4 | Pakistan: cities, provinces and ties | 1,033 | 129 | 129 | 1,291 |
| 5 | Phones and consumer gadgets | 1,033 | 129 | 129 | 1,291 |
| 6 | Crime and police | 1,155 | 144 | 144 | 1,443 |
| 7 | Thanksgiving and holidays (US local) | 774 | 96 | 97 | 967 |
| 8 | Animals, species and ancient humans | 800 | 99 | 99 | 998 |
| 9 | Oil and fuel prices | 389 | 48 | 48 | 485 |
| 10 | Courts and US law | 1,050 | 131 | 132 | 1,313 |
| 11 | Middle East attacks and militants | 569 | 71 | 72 | 712 |
| 12 | Video games | 836 | 104 | 104 | 1,044 |
| 13 | Football and world sport | 1,154 | 144 | 144 | 1,442 |
| 14 | Startups, founders and venture capital | 1,494 | 186 | 187 | 1,867 |
| 15 | Pakistan government and politics | 1,089 | 136 | 136 | 1,361 |
| 16 | Economy, prices and taxes | 1,195 | 149 | 149 | 1,493 |
| 17 | Brain and mental health research | 964 | 120 | 121 | 1,205 |
| 18 | Big money and deals | 760 | 94 | 95 | 949 |
| 19 | Data, security and crypto | 928 | 116 | 116 | 1,160 |
| 20 | Celebrity and family news | 1,140 | 142 | 142 | 1,424 |
| 21 | Shopping deals and product sales | 759 | 94 | 94 | 947 |
| 22 | US elections and Congress | 984 | 123 | 123 | 1,230 |
| 23 | US sports results | 614 | 76 | 77 | 767 |
| 24 | Plants, bacteria and chemistry research | 768 | 96 | 96 | 960 |
| 25 | Music and arts | 360 | 45 | 45 | 450 |
| 26 | Cell and gene research | 1,097 | 137 | 138 | 1,372 |
| 27 | Africa news | 629 | 78 | 79 | 786 |
| 28 | Film, TV and streaming | 1,102 | 137 | 138 | 1,377 |
| 29 | Accidents and deaths | 936 | 117 | 117 | 1,170 |
| 30 | France and French news | 128 | 16 | 16 | 160 |
| 31 | Robots, quantum and new technology | 1,256 | 156 | 157 | 1,569 |
| 32 | Weather and climate | 768 | 96 | 96 | 960 |
| 33 | Daily stock movers (CNBC) | 263 | 32 | 33 | 328 |
| 34 | Health research (cancer, heart, disease) | 1,428 | 178 | 178 | 1,784 |
| 35 | Nvidia and chips | 373 | 46 | 47 | 466 |
| 36 | Stock market and earnings | 1,477 | 184 | 185 | 1,846 |
| 37 | War and geopolitics (Trump, Iran, Ukraine) | 910 | 113 | 114 | 1,137 |
| 38 | Local US city news | 1,079 | 134 | 135 | 1,348 |
| 39 | Space and NASA | 748 | 93 | 94 | 935 |

All settings of this step are in config_used.yaml (a copy of the config file).