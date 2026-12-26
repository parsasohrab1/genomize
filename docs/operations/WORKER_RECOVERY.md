# Celery delivery and recovery (revision 011)

## Rollout

Stop new submissions, drain existing workers and inspect unfinished jobs before upgrading. Existing jobs have no recovery deadline. Do not automatically replay them. Verify a backup and restore in isolation, migrate through 011, then deploy the API, worker and recovery service together. Use the same database, broker and execution mode across services. Keep the staging environment simulated. Existing external runner and synchronous jobs are outside the recovery loop.

Both Compose files include a recovery process. For local processes, start `python -m barekat_genomics.tasks.recovery` alongside the Celery worker. It scans PostgreSQL every 30 seconds in batches of at most 50, locking one eligible row at a time with SKIP LOCKED. It does not depend on Redis to schedule its own wakeups.

## State and limits

| Event | Database behavior |
| --- | --- |
| Submission | Commit a pending job, queue, task ID and recovery deadline before publication. |
| Delivery | One conditional update claims the queued ID. A duplicate or expired owner cannot publish results. |
| Publication error, transport timeout or abandoned attempt | Move to pending / retry_wait. The recovery service issues a new task ID when due. |
| Queue wait over one hour or running over seven hours and 15 minutes | The next scan invalidates that delivery. The worker soft and hard limits are six and seven hours. |
| Fourth transient failure | Leave a failed / dead_letter row with its retry count and error category. |
| QC failure or permanent error | Stop without a transport retry. |

The initial attempt and three retries share one budget across dispatch and execution. Delays are 60, 120 and 240 seconds plus scan latency. The job row is authoritative. Celery task completion alone does not mean a report was produced. Ownership is checked at stage updates and under a row lock in the same transaction as the result write. External tools can still execute more than once.

## Operations

Use `POST /api/v1/pipeline/jobs/{job_id}/cancel` with pipeline run permission and patient access. Cancellation is cooperative. It prevents later result commits after the cancellation wins the database race. It does not forcibly kill a running subprocess. An already finalized or unmanaged job returns HTTP 409.

Inspect recovery health without exporting sample identifiers:

```sql
SELECT status, stage, count(*), min(recover_at)
FROM pipeline_jobs
WHERE recover_at IS NOT NULL OR stage = 'dead_letter'
GROUP BY status, stage;
```

If deadlines keep expiring, check the recovery service logs and connectivity before restarting services. Review dead letters individually and resolve the underlying failure before creating a new job. Do not reset counters or resend old IDs. Downgrade to 010 refuses to discard active recovery state or retry history. Use a forward repair or controlled backup restoration after preserving intervening writes.
