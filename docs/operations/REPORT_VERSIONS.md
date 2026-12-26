# Report approval and summary corrections

Revision 010 adds a previous-report link, revision number, correction reason, author and approval snapshot. Existing reports retain their original content. A PostgreSQL trigger rejects updates and deletes of completed reports, including historical reports. Review retention and archival procedures before rollout.

## API

1. Read a finalized report with `GET /api/v1/reports/{id}`. Keep its ID and revision. The first revision is 1.
2. With report approval permission and patient access, send `POST /api/v1/reports/{id}/revisions` with `{"reason":"Correct a transcription error","summary":"Corrected summary text"}`. Only the summary can be corrected here. A changed analysis requires a separate job and review.
3. HTTP 201 returns a new ID with the previous ID and incremented revision. Blank fields are rejected. A second child for the same parent returns 409. Review the correction and approve the new ID through the existing approval endpoint. The original remains accessible by ID.
4. Until approval, the new revision is unsigned and excluded from finalized exports. Verify the PDF revision and the EHR report ID after approval.

## Integrity boundaries

The service uses the existing application secret and HMAC-SHA256 to authenticate the report and its export data. This is a server-side integrity check, not a certificate-based PDF signature. Store the key securely and preserve access to it. Changing the key without a verification-key transition will prevent verification of existing snapshots. PDF rendering may vary by fonts or generation time. The stored report data is the approved record.

The snapshot includes the approved variant export, patient identifiers, approver name and available source metadata. Absent upstream release identifiers remain unknown. Revisions preserve the original evidence. The snapshot contains sensitive information and needs the same safeguards as the report itself.

Pre-010 records have no authenticated export snapshot. They are never automatically re-signed or used as correction parents. The legacy export path remains available. A completed report without stored clinical content cannot be reconstructed by the detail or PDF endpoint.

## Deployment and recovery

First follow the [009 deployment checks](JOB_INTEGRITY.md). Verify backup restoration on an isolated copy and pause writers. Rehearse `alembic upgrade 010` and check report counts. Run the synthetic report tests and the disposable PostgreSQL workflow before restarting services. Never point the SQL fixtures at a persistent database.

Before any new approvals or revisions, `alembic downgrade 009` removes the trigger and new columns. After new history is recorded, downgrade refuses to discard it. Preserve subsequent writes and plan a forward repair or controlled recovery in isolation.
