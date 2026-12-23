#!/usr/bin/env python3
"""Hash pinned public releases, score the three modules, and write the evidence record.

Large downloads stay under data/reference/public and are gitignored.
Small excerpts and the metric record are written for the test suite.
This script does not create a laboratory signature.
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from barekat_genomics.knowledge.public_refs import (
    assess_rare,
    clingen_version,
    clinpgx_created,
    clinvar_class,
    iter_clinvar_expert,
    load_allele_catalog,
    load_civic,
    load_clingen,
    load_clinpgx_annotations,
    load_hpo_terms,
)
from barekat_genomics.modules.reference_evaluation import (
    evaluate_oncology,
    evaluate_pharmacogenomics,
    evaluate_rare_disease,
)

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "data" / "reference" / "public"
EXCERPTS = ROOT / "data" / "reference" / "excerpts"
ALLELES = PUBLIC / "allele_definitions"
PHARMCAT_TREE = "https://api.github.com/repos/PharmGKB/PharmCAT/contents/src/main/resources/org/pharmgkb/pharmcat/definition/alleles?ref=development"
PINNED = {
    "clinvar": PUBLIC / "variant_summary_2026-12.txt.gz",
    "clingen": PUBLIC / "clingen_gene_validity.csv",
    "hpo": PUBLIC / "hpo_phenotype_to_genes.txt",
    "civic": PUBLIC / "01-Dec-2026-ClinicalEvidenceSummaries.tsv",
    "clinpgx": PUBLIC / "clinpgx_clinical_annotations.zip",
}
RELEASES = {
    "clinvar": {
        "source": "NCBI ClinVar",
        "release": "variant_summary_2026-12",
        "url": "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited/archive/variant_summary_2026-12.txt.gz",
        "archived_at": "2026-12-03",
    },
    "clingen": {
        "source": "ClinGen",
        "url": "https://search.clinicalgenome.org/kb/gene-validity/download",
    },
    "hpo": {
        "source": "Human Phenotype Ontology",
        "url": "https://purl.obolibrary.org/obo/hp/hpoa/phenotype_to_genes.txt",
    },
    "civic": {
        "source": "CIViC",
        "release": "01-Dec-2026",
        "url": "https://civicdb.org/downloads/01-Dec-2026/01-Dec-2026-ClinicalEvidenceSummaries.tsv",
    },
    "clinpgx": {
        "source": "ClinPGx",
        "url": "https://api.clinpgx.org/v1/download/file/data/clinicalAnnotations.zip",
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_allele_catalog() -> dict:
    ALLELES.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(PHARMCAT_TREE, headers={"User-Agent": "BarekatGenomics/0.1", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        listing = json.loads(response.read().decode())
    versions = set()
    for item in listing:
        if not item["name"].endswith("_translation.json"):
            continue
        target = ALLELES / item["name"]
        if not target.exists() or target.stat().st_size != item["size"]:
            file_request = urllib.request.Request(item["download_url"], headers={"User-Agent": "BarekatGenomics/0.1"})
            with urllib.request.urlopen(file_request, timeout=60) as response:
                target.write_bytes(response.read())
        payload = json.loads(target.read_text(encoding="utf-8"))
        if payload.get("version"):
            versions.add(payload["version"])
    return {
        "source": "ClinPGx allele definitions packaged by PharmCAT",
        "pharmcat_ref": "development",
        "pharmvar_direct_download": "https://www.pharmvar.org/get-download-file returned HTTP 500 on 2026-12-14",
        "versions": sorted(versions),
        "files": sorted(path.name for path in ALLELES.glob("*_translation.json")),
    }


def write_excerpts(genes_for_hpo: set[str]) -> None:
    EXCERPTS.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PINNED["clingen"], EXCERPTS / "clingen_gene_validity.csv")
    shutil.copyfile(PINNED["civic"], EXCERPTS / "01-Dec-2026-ClinicalEvidenceSummaries.tsv")
    shutil.copyfile(PINNED["clinpgx"], EXCERPTS / "clinpgx_clinical_annotations.zip")
    allele_out = EXCERPTS / "alleles"
    if allele_out.exists():
        shutil.rmtree(allele_out)
    shutil.copytree(ALLELES, allele_out)

    clinvar_out = EXCERPTS / "clinvar_expert_grch38.tsv"
    kept = 0
    with PINNED["clinvar"].open("rb"):
        pass
    header = None
    lines = []
    import gzip

    with gzip.open(PINNED["clinvar"], "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if header is None and "ClinicalSignificance" in parts:
                header = line if line.endswith("\n") else line + "\n"
                continue
            if header is None:
                continue
            row = dict(zip(header.rstrip("\n").split("\t"), parts))
            if row.get("Assembly") != "GRCh38":
                continue
            review = (row.get("ReviewStatus") or "").lower()
            if "expert panel" not in review and "practice guideline" not in review:
                continue
            if clinvar_class(row.get("ClinicalSignificance") or "") is None:
                continue
            lines.append(line if line.endswith("\n") else line + "\n")
            kept += 1
            if kept >= 400:
                break
    clinvar_out.write_text(header + "".join(lines), encoding="utf-8")

    hpo_out = EXCERPTS / "hpo_phenotype_to_genes.excerpt.txt"
    written = 0
    with PINNED["hpo"].open("r", encoding="utf-8", errors="replace") as source, hpo_out.open("w", encoding="utf-8") as dest:
        dest.write(source.readline())
        for line in source:
            gene = line.split("\t")[3] if line.count("\t") >= 3 else ""
            if gene in genes_for_hpo:
                dest.write(line)
                written += 1
            if written >= 5000:
                break


def main() -> int:
    missing = [name for name, path in PINNED.items() if not path.is_file()]
    if missing:
        raise SystemExit(f"Missing downloads: {missing}. Place them in {PUBLIC}")
    allele_info = download_allele_catalog()
    clingen = load_clingen(PINNED["clingen"])
    hpo_by_gene, _hpo_by_id = load_hpo_terms(PINNED["hpo"])
    clinvar_rows = list(iter_clinvar_expert(PINNED["clinvar"]))
    civic = load_civic(PINNED["civic"])
    annotations = load_clinpgx_annotations(PINNED["clinpgx"])
    catalog = load_allele_catalog(ALLELES)

    rare = evaluate_rare_disease(clinvar_rows, clingen, hpo_by_gene)
    oncology = evaluate_oncology(civic)
    pgx = evaluate_pharmacogenomics(annotations, catalog)
    rare["example"] = None
    for row in clinvar_rows:
        if clinvar_class(row.get("ClinicalSignificance") or "") == "pathogenic":
            rare["example"] = assess_rare(row["GeneSymbol"], clingen, hpo_by_gene).__dict__
            break

    genes = {row["GeneSymbol"] for row in clinvar_rows if clinvar_class(row.get("ClinicalSignificance") or "") == "pathogenic"}
    write_excerpts(set(list(genes)[:80]))

    records = []
    for key, meta in RELEASES.items():
        path = PINNED[key]
        record = {
            **meta,
            "id": key,
            "file": str(path.relative_to(ROOT)).replace("\\", "/"),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "status": "downloaded",
        }
        if key == "clingen":
            record["release"] = clingen_version(path)
        if key == "clinpgx":
            record["release"] = clinpgx_created(path)
        records.append(record)
    records.append({
        "id": "allele_catalog",
        **allele_info,
        "status": "downloaded",
        "bytes": sum(path.stat().st_size for path in ALLELES.glob("*.json")),
        "sha256_by_file": {path.name: sha256(path) for path in sorted(ALLELES.glob("*.json"))},
    })
    manifest = {
        "schema_version": "1.1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "records": records,
    }
    PUBLIC.mkdir(parents=True, exist_ok=True)
    (PUBLIC / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    try:
        code_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        code_commit = None
    evidence = {
        "created_at": manifest["created_at"],
        "code_commit": code_commit,
        "environment": {
            "type": "developer_workstation",
            "relevant_clinical_environment": False,
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "laboratory_owner_acceptance": {
            "status": "not_signed",
            "reason": "No partner laboratory or clinical-center owner took part in this run. No signature was created.",
        },
        "trl5_attained": False,
        "modules": [rare, oncology, pgx],
        "sources": records,
    }
    out = ROOT / "data" / "validation" / "public_reference_run.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    note = ROOT / "docs" / "validation" / "PUBLIC_REFERENCE_EVIDENCE.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Public reference run",
        "",
        "This is an analytical concordance run on pinned public releases. It is not a relevant-environment validation, not a diagnostic-performance claim, and not TRL 5.",
        "",
        "Direct PharmVar bulk download (`get-download-file`) returned HTTP 500 on 2026-12-14. Allele names were taken from the versioned ClinPGx definitions packaged by PharmCAT. The evidence record keeps that limitation.",
        "",
        "No laboratory or clinical-center owner signed this run. `laboratory_owner_acceptance.status` is `not_signed`.",
        "",
        "| Module | Metrics |",
        "|---|---|",
    ]
    for item in (rare, oncology, pgx):
        rendered = ", ".join(f"{key}={value}" for key, value in item["metrics"].items())
        lines.append(f"| {item['module']} | {rendered} |")
    lines.append("")
    lines.append("Machine-readable record: `data/validation/public_reference_run.json`.")
    note.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({item["module"]: item["metrics"] for item in evidence["modules"]}, indent=2))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
