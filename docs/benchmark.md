# Benchmark: training and evaluation

This summary is based on the supplied Colab notebook. The original notebook is not published in this initial snapshot because it contains personal Google Drive paths, an interactive Hugging Face authentication cell, and references to local forensic strings and dataset-building material requiring separate review.

## Dataset

| Item | Samples |
|---|---:|
| Total | 308,569 |
| Positive credential-like samples | 26,154 (8.5%) |
| Negative samples | 282,415 (91.5%) |
| Training split | 246,855 |
| Validation split | 61,714 |

The negative pool is described as a mixture of Volatility-derived strings, synthetic hard negatives, WikiText-derived tokens and chat/crawl text. Positive samples combine password-list examples, augmentations and generated high-entropy/token-like examples.

## Metrics

The notebook defines accuracy, precision, recall and F1, alongside ROC-AUC, PR-AUC, Precision@K, Recall@K and MRR. PR-AUC is especially relevant to the imbalanced dataset.

## Recorded PASSGPT training output

| Metric | Recorded value |
|---|---:|
| Accuracy | 0.9827 |
| Precision | 0.9124 |
| Recall | 0.8799 |
| F1 | 0.8959 |
| ROC-AUC | 0.9906 |
| PR-AUC | 0.9514 |
| Precision@10 | 0.9000 |
| Precision@50 | 0.9800 |
| Recall@100 | 0.0189 |
| Recall@500 | 0.0952 |
| MRR | 1.0000 |

These are PASSGPT output values only. The supplied notebook output does not preserve complete corresponding training metric dictionaries for all four models, so no complete four-model comparison is asserted here.

## Publication checklist

Before publishing the full notebook or benchmark artifacts:
1. Remove personal Drive paths and interactive authentication cells.
2. Ensure no real credentials, forensic memory strings, memory dumps or sensitive examples appear in outputs.
3. Document dataset versions, licenses, preprocessing and split seeds.
4. Explain the out-of-distribution evaluation protocol.
5. Publish aggregate metrics and plots rather than raw credential strings.
