# Step 7, 8 and 10 report: transformer classifier

- Created: 2026-12-06 13:30
- Model: distilroberta-base (encoder) with a classification layer, 40 classes, max input length 256 tokens
- Articles: train 35,903, validation 4,517, test 4,488
- Training: 3 epochs, batch size 32, learning rate 3e-05, weight decay 0.01, warmup 0.1, optimizer adamw, loss cross_entropy, class weights False, fp16 True, seed 42
- Device: cuda; time 13.8 minutes; best epoch (by validation macro F1): 3

## Training log

| epoch | train_loss | val_loss | val_accuracy | val_macro_f1 |
| --- | --- | --- | --- | --- |
| 1 | 1.519 | 0.904 | 0.736 | 0.732 |
| 2 | 0.675 | 0.830 | 0.753 | 0.750 |
| 3 | 0.477 | 0.825 | 0.757 | 0.755 |

## Results

| Model | Set | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 |
| --- | --- | --- | --- | --- | --- | --- |
| TF-IDF + logistic regression | validation | 0.670 | 0.709 | 0.652 | 0.668 | 0.667 |
| TF-IDF + logistic regression | test | 0.611 | 0.694 | 0.608 | 0.631 | 0.613 |
| distilroberta-base | validation | 0.757 | 0.773 | 0.751 | 0.755 | 0.753 |
| distilroberta-base | test | 0.754 | 0.781 | 0.755 | 0.763 | 0.754 |

The model was fitted on the training set only, the best epoch was chosen on the validation set, and the test set was scored once at the end.
The labels are KMeans cluster names, not human labels, so the scores show how well the model reproduces the clustering from the article text.

## Every class on the test set

| label | precision | recall | f1 | support |
| --- | --- | --- | --- | --- |
| Daily stock movers (CNBC) | 1.000 | 0.970 | 0.985 | 33 |
| Jim Cramer stock advice (CNBC) | 0.977 | 0.875 | 0.923 | 48 |
| US sports results | 0.944 | 0.870 | 0.905 | 77 |
| Inflation, Fed and bonds | 0.875 | 0.928 | 0.901 | 83 |
| Nvidia and chips | 0.846 | 0.936 | 0.889 | 47 |
| US elections and Congress | 0.897 | 0.854 | 0.875 | 123 |
| Crime and police | 0.841 | 0.882 | 0.861 | 144 |
| Football and world sport | 0.860 | 0.854 | 0.857 | 144 |
| Stock market and earnings | 0.871 | 0.800 | 0.834 | 185 |
| Accidents and deaths | 0.862 | 0.803 | 0.832 | 117 |
| Oil and fuel prices | 0.848 | 0.812 | 0.830 | 48 |
| Brain and mental health research | 0.816 | 0.843 | 0.829 | 121 |
| Health research (cancer, heart, disease) | 0.834 | 0.820 | 0.827 | 178 |
| Cell and gene research | 0.820 | 0.826 | 0.823 | 138 |
| AI and big tech companies | 0.754 | 0.898 | 0.819 | 225 |
| Weather and climate | 0.852 | 0.781 | 0.815 | 96 |
| Space and NASA | 0.817 | 0.809 | 0.813 | 94 |
| Shopping deals and product sales | 0.849 | 0.777 | 0.811 | 94 |
| Pakistan: cities, provinces and ties | 0.824 | 0.798 | 0.811 | 129 |
| Africa news | 0.808 | 0.797 | 0.803 | 79 |
| Animals, species and ancient humans | 0.857 | 0.727 | 0.787 | 99 |
| Big money and deals | 0.773 | 0.716 | 0.743 | 95 |
| Phones and consumer gadgets | 0.694 | 0.775 | 0.733 | 129 |
| Middle East attacks and militants | 0.711 | 0.750 | 0.730 | 72 |
| War and geopolitics (Trump, Iran, Ukraine) | 0.772 | 0.684 | 0.726 | 114 |
| Thanksgiving and holidays (US local) | 0.847 | 0.629 | 0.722 | 97 |
| Plants, bacteria and chemistry research | 0.710 | 0.688 | 0.698 | 96 |
| Pakistan government and politics | 0.713 | 0.676 | 0.694 | 136 |
| Courts and US law | 0.731 | 0.659 | 0.693 | 132 |
| Data, security and crypto | 0.667 | 0.707 | 0.686 | 116 |
| Economy, prices and taxes | 0.690 | 0.671 | 0.680 | 149 |
| France and French news | 0.818 | 0.562 | 0.667 | 16 |
| Video games | 0.563 | 0.769 | 0.650 | 104 |
| Local US city news | 0.677 | 0.622 | 0.649 | 135 |
| Celebrity and family news | 0.680 | 0.613 | 0.644 | 142 |
| Startups, founders and venture capital | 0.489 | 0.813 | 0.610 | 187 |
| Robots, quantum and new technology | 0.662 | 0.561 | 0.607 | 157 |
| Apps and social media | 0.559 | 0.643 | 0.598 | 126 |
| Music and arts | 0.697 | 0.511 | 0.590 | 45 |
| Film, TV and streaming | 0.750 | 0.478 | 0.584 | 138 |

## Most frequent mistakes on the test set (true class -> predicted class, articles)

- Film, TV and streaming -> Startups, founders and venture capital: 25
- Celebrity and family news -> Startups, founders and venture capital: 18
- Robots, quantum and new technology -> Startups, founders and venture capital: 14
- Robots, quantum and new technology -> Video games: 12
- Shopping deals and product sales -> Phones and consumer gadgets: 12
- Economy, prices and taxes -> Startups, founders and venture capital: 12
- Stock market and earnings -> Startups, founders and venture capital: 12
- Phones and consumer gadgets -> Apps and social media: 11
- Apps and social media -> Startups, founders and venture capital: 11
- War and geopolitics (Trump, Iran, Ukraine) -> Middle East attacks and militants: 10