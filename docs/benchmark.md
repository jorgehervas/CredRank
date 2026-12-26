# Benchmark and experimental results

This document separates the results reported in the submitted Bachelor’s Thesis from the execution record in the supplied Colab notebook. They are not treated as the same run because their dataset sizes, benchmark directory names and saved execution outputs differ.

## 1. Final model comparison reported in the thesis

Table 4.1 of the thesis reports the following validation results after fine-tuning the four architectures:

| Model | Validation loss | F1-score | ROC-AUC | PR-AUC | Precision@50 |
|---|---:|---:|---:|---:|---:|
| PASSGPT | 0.2581 | **0.9306** | 0.9908 | 0.9762 | 1.0000 |
| BERT | 0.2810 | 0.9051 | 0.9862 | 0.9652 | 1.0000 |
| RoBERTa | 0.2640 | 0.9283 | **0.9915** | **0.9777** | 1.0000 |
| CANINE | 0.2833 | 0.9018 | 0.9858 | 0.9018 | 0.9858 |

As discussed in the thesis, RoBERTa achieves the highest PR-AUC and ROC-AUC, while PASSGPT achieves the highest F1-score. The thesis states that the training procedure used up to six epochs and selected models by monitoring PR-AUC. Its methodology chapter reports 84,373 training examples and 21,094 validation examples (105,467 in total) for that training split.

## 2. Out-of-distribution evaluation on MemLabs

The thesis reports recovery of 20 known control credentials in each of MemLabs 3, 4 and 5. The tables report Hit@K (Top-100, Top-500 and Top-1000), together with mean, median and best rank.

Summing the Hit@K counts reported in thesis Tables 4.2–4.4 gives:

| Model | Hits across MemLabs 3–5: Top-100 | Top-500 | Top-1000 |
|---|---:|---:|---:|
| PASSGPT | 6 | 20 | 28 |
| BERT | 12 | 30 | 37 |
| RoBERTa | **15** | **33** | 37 |
| CANINE | 1 | 12 | 21 |

Across these three MemLabs cases, RoBERTa has the highest combined number of hits in the Top-100 and Top-500. BERT and RoBERTa tie in the combined Top-1000 count. These totals are arithmetic sums of the three per-lab tables, not a separately measured metric.

## 3. Dataset and notebook execution record

The supplied Colab notebook contains a separate dataset-building execution. Its output reports 308,569 final examples, a substantially different total from the 105,467 examples described for the thesis training split. Its output reports:

| Item | Samples |
|---|---:|
| Final dataset | 308,569 |
| Positive credential-like samples | 26,154 (8.5%) |
| Negative samples | 282,415 (91.5%) |
| Training split | 246,855 |
| Validation split | 61,714 |

The split uses an 80/20 train-validation split with `random_state=42` and stratification by label.

The code assigns source-level sampling quotas and then merges the sampled lists with a global `set`:

| Negative source | Source-level sampled count |
|---|---:|
| Volatility-derived strings | 243,196 |
| Synthetic hard negatives | 19,911 |
| WikiText-derived easy negatives | 4,143 |
| Chat/crawl text | 17,750 |
| **Sum before cross-source deduplication** | **285,000** |
| **Final unique negative strings** | **282,415** |

The source-level counts sum to 285,000, while the final negative set contains 282,415 strings. The 2,585 difference is consistent with duplicate strings appearing across source lists and being removed by the final global deduplication. The notebook's printed per-source percentages divide each source count by the already-deduplicated total, so they are not mutually exclusive shares and should not be presented as a normalized 100% breakdown.

The notebook configuration requests 300,000 samples with a 5% password ratio; the executed output reports 308,569 final examples after augmentation and additional generated positive samples. The observed counts above are used here rather than the configured target.

## 4. Why the notebook does not independently reproduce the thesis table

The notebook's saved training output contains a completed metric dictionary for PASSGPT (F1 0.8959 and PR-AUC 0.9514). The BERT training cell contains partial progress and an epoch-1 validation row, but no complete final metric dictionary. The saved notebook does not preserve complete final training metrics for RoBERTa and CANINE.

There is also a version mismatch in the forensic-evaluation section: the configuration sets the benchmark name to `benchmark_v5`, while the saved cell output loads model artifacts from a `benchmark_v4` Drive path. The saved execution then stops during the PASSGPT forensic evaluation with `KeyboardInterrupt`; no completed set of model evaluation results is recorded there.

Therefore:
- The four-model comparison and MemLabs Hit@K results above are attributed to the submitted thesis tables.
- The notebook's 308,569-sample dataset and its partial training output are described separately.
- The supplied notebook, as saved, is not sufficient by itself to reproduce the thesis's final four-model and OOD results.

## 5. Publication and reproducibility notes

Before publishing the full notebook or benchmark artifacts:

1. Remove personal Drive paths and interactive authentication cells.
2. Keep raw forensic strings, credential examples, memory dumps and sensitive outputs out of the public repository.
3. Document exact dataset versions, licenses, preprocessing and split seeds.
4. Reconcile the `benchmark_v4` / `benchmark_v5` path mismatch and rerun the forensic evaluation.
5. Publish aggregate metrics and plots rather than raw credential strings.
