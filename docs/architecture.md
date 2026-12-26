# CredRank architecture

CredRank is organized into two principal components: a Volatility 3 plugin and a separate credential-scoring engine.

## Processing flow

```text
Authorized memory acquisition
          |
          v
String extraction (.txt)
          |
          v
Volatility 3 plugin: windows.credrank
          |
          v
Candidate preprocessing in credential_engine/scorer.py
  - length range: 6–35 characters
  - frequency filtering (default threshold: 15)
  - deduplication
  - blocklists and character-composition heuristics
  - Shannon entropy threshold (default: 2.5)
          |
          v
Transformer sequence-classification inference
  - PASSGPT
  - BERT
  - RoBERTa
  - CANINE
          |
          v
Score aggregation (mean or max) and top-k ranking
          |
          v
Volatility TreeGrid and optional CSV / Parquet / Excel export
```

## Components

### Volatility plugin

Source: [`volatility_plugin/credrank.py`](../volatility_plugin/credrank.py)

The plugin implements Volatility's `PluginInterface`. It accepts a text file containing extracted strings, a model directory, the selected model set, a top-k limit, a minimum score, an ensemble method and optional score export.

The plugin can request automatic extraction from a raw memory image on Linux when the `strings` utility is available. The source documents a Windows workflow using Sysinternals `strings.exe` to prepare a text file first.

### Credential engine

Source: [`credential_engine/scorer.py`](../credential_engine/scorer.py)

The engine contains the candidate filtering pipeline, heuristic feature extraction, local model loading, batched inference, ensemble aggregation, ranking and result serialization.

The eight exported heuristic features are digit ratio, uppercase ratio, lowercase ratio, symbol ratio, Shannon entropy, leetspeak-character presence, trailing-digit flag and mixed-character-class flag.

### Model checkpoints

The engine loads local model directories through Hugging Face Transformers. Their expected layout is documented in [`models.md`](models.md). Checkpoints are not stored in this repository because of their size.

## Plugin parameters

| Parameter | Purpose |
|---|---|
| `--strings-file` | Extracted strings text file, or a raw image where supported |
| `--model-path` | Path to the `credential_engine` directory |
| `--models` | Comma-separated selection: `passgpt,bert,roberta,canine` |
| `--top-k` | Maximum number of ranked candidates displayed |
| `--min-score` | Minimum score included in output |
| `--ensemble` | `mean` or `max` score aggregation |
| `--save-scores` | Optional CSV, Parquet or Excel output path |
| `--sample-ratio` | Percentage of filtered candidates to score |

All thresholds and ranking results should be interpreted in the context of the exact source revision and model checkpoints used.

## Forensic use

CredRank ranks candidate strings; it does not establish that a candidate is a valid credential. Use it only with evidence acquired under proper legal authorization and require independent forensic analyst validation.
