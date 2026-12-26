# Initial code review

This review describes the submitted source snapshot. It intentionally does not rewrite the thesis implementation or claim that end-to-end runtime testing has been completed.

## Confirmed strengths

- The Volatility integration and scoring engine are separated into distinct modules.
- Model selection supports PASSGPT, BERT, RoBERTa and CANINE.
- The preprocessing stage combines frequency, blocklist, character-composition and entropy filters.
- The scorer supports batched inference and mean/max score aggregation.
- Result export includes per-model scores and heuristic features.

## Items to verify or improve in a future revision

1. **Reproducible sampling.** The filtering code converts candidates to a `set` before sampling. Set iteration order can vary between Python processes, so setting a fixed random seed alone does not guarantee identical samples when `sample_ratio` is below 1. A stable ordered deduplication step should be considered in a future version.
2. **Model-load fallback.** If no Transformer model is available, the scorer falls back to normalized entropy. The output should clearly identify this mode so an analyst does not mistake entropy-only scores for Transformer predictions.
3. **Sampling parameter validation.** The plugin describes `sample_ratio` as a percentage from 1 to 100, but the current source does not explicitly reject out-of-range values.
4. **Empty-string guard.** `es_candidato` is normally called after a 6-character minimum-length filter. As a standalone helper, however, it should explicitly reject an empty string before calculating printable-character ratios.
5. **Repeated inference when exporting.** With `--save-scores`, the plugin first calls `rank()` and then calls `score()` again to obtain all candidate scores. This can repeat model inference and increase execution time.
6. **Benchmark source overlap.** The Colab benchmark samples negative examples by source and then globally deduplicates the combined list. The sampled source counts sum to 285,000, while the final unique negative set contains 282,415. Its printed per-source percentages use the post-deduplication total as denominator, so they are not mutually exclusive shares and can sum above 100%. Report source-level counts and the final unique count separately.
7. **Runtime compatibility.** The source imports Volatility 3 internals and Transformers APIs. Validate it in a clean Python 3.11 environment against the precise Volatility 3 and Transformers versions used for deployment.

These items are documented for transparency. They have not been silently changed in the published source because preserving the submitted thesis implementation is important for traceability.

## Validation still required

- Execute the plugin on a sanitized test strings file with each checkpoint available.
- Test Windows and Linux input handling separately.
- Verify CSV, Parquet and Excel export paths.
- Confirm model checkpoint licensing and exact revision identifiers.
- Add automated unit and integration tests before calling the repository release-ready.
