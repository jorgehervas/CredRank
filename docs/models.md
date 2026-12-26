# Model checkpoints

CredRank supports four fine-tuned sequence-classification checkpoints: `passgpt`, `bert`, `roberta` and `canine`.

Expected layout:

```text
credential_engine/
└── models/
    ├── passgpt/
    ├── bert/
    ├── roberta/
    └── canine/
```

Each model directory must be loadable through Transformers' `AutoTokenizer.from_pretrained()` and `AutoModelForSequenceClassification.from_pretrained()`.

The trained checkpoints are not committed because their combined size is approximately 2 GB. Before distributing them elsewhere, verify the redistribution terms of each base model and fine-tuned weights. Suitable options may include a dedicated Hugging Face model repository or Git LFS. No download link is given until a public model location has been verified.
