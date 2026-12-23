# Genome reference and public knowledge data

This directory includes lightweight versioned assets and manifests. The full GRCh38 reference bundle and downloaded upstream files are not included in Git.

## Versioned assets

| Path | Contents |
| --- | --- |
| [excerpts/](excerpts/) | Reference-source excerpts used in the public evidence run |
| [public/manifest.json](public/manifest.json) | Source and provenance records |
| [knowledge/](knowledge/) | Local knowledge fixture |
| [targets/](targets/) | BED target definitions |

See [public reference evidence](../../docs/validation/PUBLIC_REFERENCE_EVIDENCE.md) for the analytical concordance run and its limitations.

## Production pipeline reference bundle

The worker expects a configured GRCh38 directory (see `REFERENCE_DIR`, `REF_FASTA`, `BWA_INDEX_PREFIX`, and the other reference settings in [the environment template](../../.env.example)). In the bioinformatics worker this is normally mounted at `/data/reference/GRCh38`. For local execution, configure paths to match the actual host locations before running these commands.

Use a legally obtained and version-matched FASTA, FASTA index, sequence dictionary, BWA-MEM2 indexes, and any required annotation/known-sites resources. Keep their source release and checksums recorded.

From the repository root, after installing the Python dependencies:

```bash
python scripts/setup_reference.py ensure-layout
python scripts/setup_reference.py install-local --source /path/to/grch38
python scripts/setup_reference.py write-manifest
python scripts/setup_reference.py validate
```

Use `upload-minio` or `download-minio` with a configured reference bucket to synchronize the bundle. A demo bundle created with `create-demo` is only for software testing, not real analysis.

## Acquire public genomic knowledge data

```bash
python scripts/acquire_genomic_reference_data.py
```

Downloaded files and their provenance manifest are written to `data/reference/public/`. Review current upstream terms before redistributing any new assets. The downloader is separate from preparing a full production reference bundle.

See [infrastructure](../../docs/architecture/INFRASTRUCTURE.md) and [integrated AI development](../../docs/architecture/INTEGRATED_AI_DEVELOPMENT.md) for additional context.
