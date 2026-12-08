# Step 6 report: baseline (TF-IDF + logistic regression)

- Created: 2026-12-07 19:08
- Dataset: D:\transformer project\datasets_15\classification_20261207_190356
- Articles: train 35,927, validation 4,493, test 4,488; 15 classes
- Settings: TF-IDF with up to 100,000 words and word pairs (1, 2), words in at least 3 articles, sublinear term frequency; logistic regression with C = 4.0, max_iter = 300 (used 116). Loss: multinomial cross-entropy (log loss).
- Training time: 145.2 s

## Results

| Set | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
| --- | --- | --- | --- | --- | --- |
| validation | 0.763 | 0.767 | 0.762 | 0.764 | 0.763 |
| test | 0.700 | 0.759 | 0.712 | 0.722 | 0.707 |

The model was fitted on the training set only. The test set was scored once, after training.
The labels are KMeans cluster names, not human labels (see the step 5 report), so these scores show how well the model reproduces the clustering from the article text.

## Every class on the test set

| label | precision | recall | f1 | support |
| --- | --- | --- | --- | --- |
| Sports results | 0.873 | 0.823 | 0.847 | 226 |
| Stock market and earnings | 0.878 | 0.819 | 0.847 | 281 |
| Crime, police and accidents | 0.849 | 0.830 | 0.839 | 264 |
| Cell, gene and disease research | 0.859 | 0.747 | 0.799 | 221 |
| Science, space and nature research | 0.832 | 0.758 | 0.794 | 360 |
| Local US news, elections and weather | 0.798 | 0.768 | 0.783 | 340 |
| AI and big tech companies | 0.815 | 0.750 | 0.781 | 288 |
| Economy, oil, inflation and rates | 0.790 | 0.736 | 0.762 | 250 |
| Health, brain and public health studies | 0.770 | 0.727 | 0.748 | 304 |
| War and world politics | 0.779 | 0.703 | 0.739 | 236 |
| Pakistan news and politics | 0.654 | 0.680 | 0.667 | 219 |
| Courts, law and Trump | 0.685 | 0.560 | 0.616 | 318 |
| Gadgets, apps and consumer tech | 0.748 | 0.468 | 0.576 | 444 |
| Startups, business and tech leaders | 0.368 | 0.910 | 0.524 | 378 |
| Film, TV, culture and people | 0.681 | 0.398 | 0.503 | 359 |

## Most frequent mistakes on the test set (true class -> predicted class, articles)

- Gadgets, apps and consumer tech -> Startups, business and tech leaders: 208
- Film, TV, culture and people -> Startups, business and tech leaders: 174
- Science, space and nature research -> Startups, business and tech leaders: 36
- Courts, law and Trump -> Startups, business and tech leaders: 32
- AI and big tech companies -> Startups, business and tech leaders: 29
- Cell, gene and disease research -> Health, brain and public health studies: 28
- Stock market and earnings -> Startups, business and tech leaders: 26
- Courts, law and Trump -> Pakistan news and politics: 25
- Courts, law and Trump -> Local US news, elections and weather: 22
- Health, brain and public health studies -> Startups, business and tech leaders: 21