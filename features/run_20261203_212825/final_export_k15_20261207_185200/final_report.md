# Final export, KMeans k = 15

- Clustering used: features\run_20261203_212825\clustering_20261207_184215_embeddings
- Clean articles clustered: 44,908 (the same articles as the 40-cluster version; 12,346 flagged articles were left out and not deleted)
- Smallest cluster 2,196, largest 4,446

| cluster | name | articles | top websites |
| --- | --- | --- | --- |
| 9 | Gadgets, apps and consumer tech | 4,446 | theverge.com 65%; techcrunch.com 21%; cnbc.com 5% |
| 1 | Startups, business and tech leaders | 3,786 | techcrunch.com 59%; cnbc.com 17%; theverge.com 10% |
| 0 | Science, space and nature research | 3,599 | sciencedaily.com 73%; bbc.com 7%; tribune.com.pk 5% |
| 6 | Film, TV, culture and people | 3,594 | tribune.com.pk 41%; techcrunch.com 14%; bbc.com 11% |
| 5 | Local US news, elections and weather | 3,406 | cbsnews.com 68%; tribune.com.pk 9%; cnbc.com 7% |
| 2 | Courts, law and Trump | 3,182 | tribune.com.pk 34%; cbsnews.com 19%; theverge.com 15% |
| 14 | Health, brain and public health studies | 3,033 | sciencedaily.com 69%; bbc.com 9%; tribune.com.pk 5% |
| 11 | AI and big tech companies | 2,880 | theverge.com 34%; techcrunch.com 31%; cnbc.com 24% |
| 10 | Stock market and earnings | 2,805 | cnbc.com 91%; techcrunch.com 4%; tribune.com.pk 3% |
| 8 | Crime, police and accidents | 2,642 | cbsnews.com 58%; tribune.com.pk 29%; bbc.com 3% |
| 12 | Economy, oil, inflation and rates | 2,499 | cnbc.com 64%; tribune.com.pk 19%; cbsnews.com 5% |
| 4 | War and world politics | 2,364 | tribune.com.pk 39%; cnbc.com 25%; bbc.com 19% |
| 3 | Sports results | 2,265 | cbsnews.com 34%; tribune.com.pk 33%; bbc.com 17% |
| 13 | Cell, gene and disease research | 2,211 | sciencedaily.com 91%; bbc.com 3%; techcrunch.com 2% |
| 7 | Pakistan news and politics | 2,196 | tribune.com.pk 89%; dawn.com 6%; bbc.com 2% |

Cluster names were written by hand from the top words and sample titles of cluster_report_k15.md. The clusters come from KMeans on sentence embeddings and are a rough grouping, not a ground truth.