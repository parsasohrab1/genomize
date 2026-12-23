# Data and evidence

This directory separates synthetic software fixtures from public reference releases and recorded analytical evidence. None of the synthetic datasets demonstrates clinical validity.

| Path | Contents |
| --- | --- |
| [generate_synthetic.py](generate_synthetic.py) | Reproducible synthetic dataset generator |
| [synthetic_genomics.csv](synthetic_genomics.csv) | Synthetic genomic and drug-response dataset |
| [benchmark/](benchmark/) | Simulated pipeline fixtures and benchmark outputs |
| [training/](training/) | Synthetic training fixtures and manifest; not clinical truth |
| [reference/](reference/README.md) | Reference bundle setup, versioned excerpts and public-source manifest |
| [validation/](validation/) | Recorded public-reference run and TRL validation evidence template |

## Regenerate synthetic fixtures

From the repository root, after installing the project:

```bash
python -m data.generate_synthetic
python -m data.generate_synthetic --mode benchmark
python -m data.generate_synthetic --mode training -n 2000
python scripts/generate_integrated_genomics_synthetic.py --samples 90
```

The first three commands can overwrite versioned synthetic fixtures. Review any dataset and manifest differences before committing. The last command generates local multi-module smoke-test files in `data/genomics/synthetic/`, which are ignored by Git.

## Data handling

- Do not commit uploaded samples, identifiable patient data, private partner datasets, secrets, or local model artifacts.
- Keep reference releases and their checksums, source citations, and applicable usage terms traceable.
- Keep synthetic labels separate from public assertions and independently curated clinical evaluation data.

See [integrated AI development](../docs/architecture/INTEGRATED_AI_DEVELOPMENT.md), [public reference evidence](../docs/validation/PUBLIC_REFERENCE_EVIDENCE.md), and the [TRL 5 validation protocol](../docs/validation/TRL5_VALIDATION_PROTOCOL.md).
