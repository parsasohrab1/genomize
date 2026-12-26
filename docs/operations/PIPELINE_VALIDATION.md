# Phase 3 processing safeguards

## Deployment

Deploy the API and workers from the same commit with matching PIPELINE_MODE. The staging stack uses simulated execution. Production deployments must explicitly use production execution. Stop submissions and drain existing jobs before switching versions. Older queued jobs lack requested_mode and must be submitted again after review. Do not edit historical QC records to bypass the mode check.

## Failure handling

Invalid module pairings return HTTP 422 before scheduling. Missing database records retain HTTP 404. A scheduled job is rechecked when it starts. Read the job status, not HTTP acceptance, to determine completion. A failed job writes no report or variant set through the guarded service.

| Job error | Operator action |
| --- | --- |
| execution_mode_mismatch | Check the submitting API and executing worker configuration and resubmit after correction. |
| invalid_input, missing_paired_sample, sample_mismatch | Reconcile source records with the submission. |
| qc_failed, paired_qc_failed | Review the corresponding QC result. Missing QC also blocks publication. |
| incomplete_result, paired_incomplete_result | Inspect missing output fields and call-to-interpretation correspondence. |
| pipeline_error, paired_pipeline_error | Review the failed execution before resubmitting. |

A successful result with zero records is distinct from a missing result. Required checks apply separately to both inputs. Sample identity checks use stored patient IDs, sample IDs, storage paths and genome builds. They cannot establish biological identity.

## Evidence and limits

The execution record in job QC and the report variant summary includes mode, application version, build and assay. Production records include the configured genome version, optional reference manifest checksum and installed Conda package versions when available. Null means unavailable. Environment inventory does not prove which executable performed a given step.

Simulated reports are labeled in PDFs. Production approval and EHR export reject simulated and unknown execution modes, including historical records without mode metadata. Existing approval snapshots remain unchanged. Review legacy access before rollout.

The automated tests use synthetic records and stubbed processing. They establish software behavior only. Separate deployment validation remains necessary for external runners, actual input provenance and clinical performance.
