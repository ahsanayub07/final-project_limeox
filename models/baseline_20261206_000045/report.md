# Step 6 report: baseline (TF-IDF + logistic regression)

- Created: 2026-12-06 00:00
- Dataset: datasets\classification_20261205_235151
- Articles: train 35,903, validation 4,517, test 4,488; 40 classes
- Settings: TF-IDF with up to 100,000 words and word pairs (1, 2), words in at least 3 articles, sublinear term frequency; logistic regression with C = 4.0, max_iter = 300 (used 139). Loss: multinomial cross-entropy (log loss).
- Training time: 304.7 s

## Results

| Set | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
| --- | --- | --- | --- | --- | --- |
| validation | 0.670 | 0.709 | 0.652 | 0.668 | 0.667 |
| test | 0.611 | 0.694 | 0.608 | 0.631 | 0.613 |

The model was fitted on the training set only. The test set was scored once, after training.
The labels are KMeans cluster names, not human labels (see the step 5 report), so these scores show how well the model reproduces the clustering from the article text.

## Every class on the test set

| label | precision | recall | f1 | support |
| --- | --- | --- | --- | --- |
| Daily stock movers (CNBC) | 1.000 | 0.939 | 0.969 | 33 |
| US sports results | 0.903 | 0.844 | 0.872 | 77 |
| Inflation, Fed and bonds | 0.861 | 0.819 | 0.840 | 83 |
| Football and world sport | 0.785 | 0.861 | 0.821 | 144 |
| US elections and Congress | 0.825 | 0.805 | 0.815 | 123 |
| Jim Cramer stock advice (CNBC) | 0.921 | 0.729 | 0.814 | 48 |
| Space and NASA | 0.867 | 0.766 | 0.814 | 94 |
| Cell and gene research | 0.827 | 0.797 | 0.812 | 138 |
| Nvidia and chips | 0.854 | 0.745 | 0.795 | 47 |
| Oil and fuel prices | 0.895 | 0.708 | 0.791 | 48 |
| Africa news | 0.831 | 0.747 | 0.787 | 79 |
| Stock market and earnings | 0.769 | 0.773 | 0.771 | 185 |
| Brain and mental health research | 0.754 | 0.760 | 0.757 | 121 |
| Health research (cancer, heart, disease) | 0.706 | 0.770 | 0.737 | 178 |
| Animals, species and ancient humans | 0.798 | 0.677 | 0.732 | 99 |
| Crime and police | 0.708 | 0.757 | 0.732 | 144 |
| Weather and climate | 0.838 | 0.646 | 0.729 | 96 |
| Accidents and deaths | 0.790 | 0.675 | 0.728 | 117 |
| Shopping deals and product sales | 0.859 | 0.585 | 0.696 | 94 |
| War and geopolitics (Trump, Iran, Ukraine) | 0.720 | 0.632 | 0.673 | 114 |
| Middle East attacks and militants | 0.754 | 0.597 | 0.667 | 72 |
| Pakistan: cities, provinces and ties | 0.669 | 0.628 | 0.648 | 129 |
| Pakistan government and politics | 0.626 | 0.640 | 0.633 | 136 |
| Courts and US law | 0.655 | 0.591 | 0.622 | 132 |
| Plants, bacteria and chemistry research | 0.671 | 0.531 | 0.593 | 96 |
| Thanksgiving and holidays (US local) | 0.681 | 0.485 | 0.566 | 97 |
| Economy, prices and taxes | 0.556 | 0.564 | 0.560 | 149 |
| AI and big tech companies | 0.414 | 0.800 | 0.545 | 225 |
| Local US city news | 0.563 | 0.496 | 0.528 | 135 |
| Celebrity and family news | 0.596 | 0.458 | 0.518 | 142 |
| Big money and deals | 0.679 | 0.379 | 0.486 | 95 |
| Startups, founders and venture capital | 0.345 | 0.684 | 0.459 | 187 |
| France and French news | 0.833 | 0.312 | 0.455 | 16 |
| Video games | 0.608 | 0.298 | 0.400 | 104 |
| Data, security and crypto | 0.329 | 0.474 | 0.389 | 116 |
| Music and arts | 0.714 | 0.222 | 0.339 | 45 |
| Film, TV and streaming | 0.507 | 0.254 | 0.338 | 138 |
| Phones and consumer gadgets | 0.538 | 0.217 | 0.309 | 129 |
| Apps and social media | 0.211 | 0.500 | 0.297 | 126 |
| Robots, quantum and new technology | 0.314 | 0.140 | 0.194 | 157 |

## Most frequent mistakes on the test set (true class -> predicted class, articles)

- Robots, quantum and new technology -> AI and big tech companies: 64
- Phones and consumer gadgets -> AI and big tech companies: 39
- Film, TV and streaming -> Apps and social media: 33
- Robots, quantum and new technology -> Startups, founders and venture capital: 32
- Phones and consumer gadgets -> Apps and social media: 29
- Video games -> Startups, founders and venture capital: 29
- Startups, founders and venture capital -> Apps and social media: 26
- Apps and social media -> AI and big tech companies: 25
- Celebrity and family news -> Apps and social media: 22
- Apps and social media -> Startups, founders and venture capital: 22