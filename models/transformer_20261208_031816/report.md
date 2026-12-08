# Step 7, 8 and 10 report: transformer classifier

- Created: 2026-12-08 03:45
- Model: distilroberta-base (encoder) with a classification layer, 15 classes, max input length 384 tokens
- Articles: train 35,927, validation 4,493, test 4,488
- Training: 4 epochs, batch size 32, learning rate 3e-05, weight decay 0.01, warmup 0.1, optimizer adamw, loss cross_entropy, class weights False, fp16 True, seed 42
- Device: cuda; time 26.4 minutes; best epoch (by validation macro F1): 4

## Training log

| epoch | train_loss | val_loss | val_accuracy | val_macro_f1 |
| --- | --- | --- | --- | --- |
| 1 | 0.893 | 0.495 | 0.833 | 0.835 |
| 2 | 0.374 | 0.465 | 0.852 | 0.854 |
| 3 | 0.221 | 0.481 | 0.853 | 0.854 |
| 4 | 0.123 | 0.519 | 0.856 | 0.857 |

## Results

| Model | Set | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
| --- | --- | --- | --- | --- | --- | --- |
| TF-IDF + logistic regression | validation | 0.763 | 0.767 | 0.762 | 0.764 | 0.763 |
| TF-IDF + logistic regression | test | 0.700 | 0.759 | 0.712 | 0.722 | 0.707 |
| distilroberta-base | validation | 0.856 | 0.856 | 0.859 | 0.857 | 0.856 |
| distilroberta-base | test | 0.836 | 0.849 | 0.840 | 0.843 | 0.836 |

The model was fitted on the training set only, the best epoch was chosen on the validation set, and the test set was scored once at the end.
The labels are KMeans cluster names, not human labels, so the scores show how well the model reproduces the clustering from the article text.

## Every class on the test set

| label | precision | recall | f1 | support |
| --- | --- | --- | --- | --- |
| Stock market and earnings | 0.920 | 0.900 | 0.910 | 281 |
| Sports results | 0.901 | 0.889 | 0.895 | 226 |
| AI and big tech companies | 0.872 | 0.899 | 0.885 | 288 |
| Pakistan news and politics | 0.881 | 0.881 | 0.881 | 219 |
| Cell, gene and disease research | 0.875 | 0.887 | 0.881 | 221 |
| Crime, police and accidents | 0.859 | 0.879 | 0.869 | 264 |
| Economy, oil, inflation and rates | 0.874 | 0.832 | 0.852 | 250 |
| Local US news, elections and weather | 0.847 | 0.847 | 0.847 | 340 |
| Science, space and nature research | 0.873 | 0.822 | 0.847 | 360 |
| War and world politics | 0.876 | 0.805 | 0.839 | 236 |
| Health, brain and public health studies | 0.835 | 0.816 | 0.825 | 304 |
| Gadgets, apps and consumer tech | 0.783 | 0.860 | 0.820 | 444 |
| Courts, law and Trump | 0.836 | 0.720 | 0.774 | 318 |
| Startups, business and tech leaders | 0.673 | 0.881 | 0.763 | 378 |
| Film, TV, culture and people | 0.836 | 0.680 | 0.750 | 359 |

## Most frequent mistakes on the test set (true class -> predicted class, articles)

- Film, TV, culture and people -> Startups, business and tech leaders: 48
- Film, TV, culture and people -> Gadgets, apps and consumer tech: 36
- Gadgets, apps and consumer tech -> Startups, business and tech leaders: 36
- Health, brain and public health studies -> Cell, gene and disease research: 18
- Courts, law and Trump -> Startups, business and tech leaders: 17
- Courts, law and Trump -> Local US news, elections and weather: 16
- Stock market and earnings -> Startups, business and tech leaders: 16
- Cell, gene and disease research -> Health, brain and public health studies: 15
- Science, space and nature research -> Gadgets, apps and consumer tech: 15
- Startups, business and tech leaders -> Gadgets, apps and consumer tech: 15