# CredRank

**Transformer-based credential candidate ranking for digital memory forensics, integrated with Volatility 3.**

CredRank is a research prototype developed as a Bachelor’s Thesis project. It combines heuristic preprocessing with fine-tuned Transformer sequence-classification models to rank strings that may correspond to credentials recovered from an authorized memory acquisition.

> **Important:** CredRank is an analyst-support tool. It does not prove that a candidate is a credential and must only be used on systems and memory images for which you have explicit legal authorization.

## Architecture

1. Memory acquisition and string extraction are performed as part of the forensic workflow.
2. The Volatility 3 plugin (`windows.credrank`) accepts a strings file, model directory and ranking options.
3. The credential engine (`credential_engine/scorer.py`) filters candidates, performs Transformer inference, combines model scores and optionally exports structured results.
4. A forensic analyst reviews and validates candidates in context.

## Repository layout

```text
CredRank/
├── credential_engine/
│   ├── __init__.py
│   ├── scorer.py
│   └── models/              # checkpoints supplied separately
├── volatility_plugin/
│   └── credrank.py
├── docs/
│   ├── benchmark.md
│   └── models.md
├── requirements.txt
└── .gitignore
```

## Requirements

- Python 3.11 (recommended for the development environment)
- Volatility 3 (plugin declares framework version 2.0.0)
- PyTorch, Transformers and NumPy
- Pandas and PyArrow for structured output (optional)

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Install or clone Volatility 3 separately and place `volatility_plugin/credrank.py` in its `volatility3/plugins/windows/` directory.

## Model checkpoints

The fine-tuned checkpoints are intentionally **not included** because their combined size is approximately 2 GB. See [docs/models.md](docs/models.md) for the expected directory layout. Model files must be obtained separately and used according to their licenses.

## Usage

The plugin expects `--model-path` to point to the `credential_engine` directory, which contains `models/`.

```bash
python vol.py -f memory.raw windows.credrank \
  --strings-file strings.txt \
  --model-path /path/to/CredRank/credential_engine \
  --top-k 100
```

Select specific models with `--models roberta,passgpt`. Use `--save-scores results.parquet` to export scores. Check plugin help (`python vol.py windows.credrank -h`) for all options. Automatic extraction from `.raw` has platform-specific limitations.

## Research and evaluation

The benchmark design, dataset composition and evaluation protocol are summarized in [docs/benchmark.md](docs/benchmark.md). The original notebook and datasets are not included in this initial snapshot; they require privacy, reproducibility and licensing review.

## Documentation

- [Architecture and data flow](docs/architecture.md)
- [Benchmark and experimental results](docs/benchmark.md)
- [Model checkpoint setup](docs/models.md)
- [Initial code review and validation items](docs/code-review.md)

## Limitations

- Model checkpoints must be supplied separately.
- Runtime and memory usage depend on selected models, hardware and batch size.
- Candidate ranking is probabilistic; high scores are not proof of credential validity.
- Runtime compatibility should be tested against the exact Volatility 3 and Transformers versions used.

## Academic context

Developed by **Jorge Hervás Molina** as a Bachelor’s Thesis project at the University of Almería.

## License

No license has been assigned yet. Until a license is added, the default copyright rules apply; do not assume the code can be reused or redistributed.
