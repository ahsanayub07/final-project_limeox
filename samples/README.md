# Sample files

The full CSV files are not in the repository (size, and they contain scraped article text). These are small samples and result tables.

- `articles_clean_final_sample.csv`: 6 random clean articles with their cluster (k = 15); text cut to 200 characters
- `cluster_summary_k15.csv`: the 15 clusters: name, size, top websites
- `train_sample.csv`: 6 random rows of the train set (model input in `text`, cut to 200 characters)
- `validation_sample.csv`: 6 random rows of the validation set (model input in `text`, cut to 200 characters)
- `test_sample.csv`: 6 random rows of the test set (model input in `text`, cut to 200 characters)
- `class_counts_k15.csv`: articles per class in train, validation and test
- `baseline_per_class_test.csv`: baseline (TF-IDF + logistic regression), precision / recall / F1 per class, from baseline_20261207_190845
- `transformer_per_class_test.csv`: transformer, precision / recall / F1 per class on the test set, from transformer_20261208_031816
- `transformer_confusion_matrix_test.csv`: confusion matrix on the test set (rows = true class, columns = predicted class)
- `transformer_predictions_test_sample.csv`: 6 random test predictions
- `cluster_summary_k40.csv`: the earlier 40-cluster version: name, size, top websites
