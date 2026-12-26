# Benchmark: training and evaluation

This summary is based on the supplied Colab notebook. The notebook combines dataset construction, model fine-tuning and a later forensic-evaluation section. Its saved execution is **incomplete**, so the evidence below distinguishes recorded results from experiments that are only present as code.

## Dataset construction

The notebook's executed dataset-building output reports:

| Item | Samples |
|---|---:|
| Final dataset | 308,569 |
| Positive credential-like samples | 26,154 (8.5%) |
| Negative samples | 282,415 (91.5%) |
| Training split | 246,855 |
| Validation split | 61,714 |

The split is created with an 80/20 train-validation split using `train_test_split`, `random_state=42` and stratification by label.

The selected negative pool is reported as:

| Negative source | Selected samples | Share of negatives |
|---|---:|---:|
| Volatility-derived strings | 243,196 | 86.1% |
| Synthetic hard negatives | 19,911 | 7.1% |
| WikiText-derived easy negatives | 4,143 | 1.5% |
| Chat/crawl text | 17,750 | 6.3% |
| **Total** | **282,415** | **100%** |

The notebook configuration requests 300,000 samples with a 5% password ratio; the executed output reports 308,569 final examples after positive augmentation and additional generated positive samples. The final observed counts above are therefore used here rather than the configured target.

## Metrics

The notebook defines classification metrics (accuracy, precision, recall and F1) and ranking-oriented metrics including ROC-AUC, PR-AUC, Precision@K, Recall@K and MRR. PR-AUC is relevant to the imbalanced class distribution.

## Recorded training output: PASSGPT

The saved training output contains a completed metric dictionary for PASSGPT (the best recorded evaluation shown in the notebook):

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

The BERT training cell contains partial progress and an epoch-1 validation row, but the saved notebook does not contain a complete final metric dictionary for BERT. It also does not preserve complete final training metrics for RoBERTa and CANINE. For that reason, this notebook alone does not substantiate a complete four-model comparison.

## Forensic evaluation: execution caveat

The forensic-evaluation section loads model artifacts from a `benchmark_v4` Drive path, while the configuration cell sets the current benchmark name to `benchmark_v5`. The saved output then stops during the PASSGPT forensic evaluation with `KeyboardInterrupt`; no completed set of model evaluation results is recorded there.

This version mismatch and interrupted execution must be resolved before treating the notebook as reproducible evidence for an out-of-distribution comparison.

## Publication and reproducibility notes

Before publishing the full notebook or benchmark artifacts:

1. Remove personal Drive paths and interactive authentication cells.
2. Keep any raw forensic strings, credential examples, memory dumps and sensitive outputs out of the public repository.
3. Document exact dataset versions, licenses, preprocessing and split seeds.
4. Reconcile the `benchmark_v4` / `benchmark_v5` path mismatch and rerun the forensic evaluation.
5. Publish aggregate metrics and plots rather than raw credential strings.
