# Phase 5 · Organization access and audit rollout

## Before deployment

- Inventory active users, primary organizations, memberships, patients and existing staging accounts. Assign missing ownership only after review. The development and staging seed scripts assign the default organization to newly created demo accounts only. They do not change existing accounts.
- Back up PostgreSQL and test restoration in isolation. Apply migrations through 012 with writers paused. Verify row counts before and after deployment. Historical audit rows remain unassigned and excluded from organization views. Keep them available for controlled administrative review outside the web API. Downgrade refuses to discard attributed events.
- Use distinct high-entropy signing and PHI keys from the deployment secret manager. Never replace keys on a populated database without a data migration and report verification plan. Production startup rejects development credentials, disabled authentication or audit logging, debug mode and sessions longer than eight hours.
- Configure TLS at ingress, for database and object storage connections, and for Redis. Verify encrypted backups, key recovery, retention and restore procedures independently. This change does not migrate existing clinical fields, provision certificates, rotate keys or certify compliance.

## Access behavior

The primary organization on the user record is authoritative. Secondary access requires a current membership. An administrator switching organizations needs an owner or admin membership. Organization administrators see only the selected organization. Deactivating an organization prevents its selection. A role change requires a fresh login. Remove both primary assignment and memberships when offboarding, or disable the user.

Clinical routes attach SQLAlchemy filters to the request session before pagination or aggregation. Physicians see assigned patients and completed reports. Queries outside these routes, background processes and direct SQL do not inherit this policy. Review new routes explicitly and test positive and negative cases. Unassigned patients do not appear in organization views.

Partner cache keys include the organization. Outside development, partner input paths must be registered to that organization. Validate storage ACLs and path ownership separately.

## Operations

Staging and production login requests share Redis counters. The current limits are 10 attempts per normalized account and 60 per source address per fixed minute. Redis unavailability returns HTTP 503. Check the trusted proxy configuration before rollout to avoid grouping all traffic under one proxy address. Counters expire after 120 seconds and use keyed hashes. HTTP 429 responses include Retry-After.

Audit writes use the active request organization. Monitor audit_event_failed events since the existing audit logger remains best effort. Restrict access to logs and backups. Test the deployment with two synthetic organizations before admitting real records.
