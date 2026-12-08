# Production acceptance workstream (v1.3.0)

[Documentation](README.md) · [Release readiness](RELEASE_READINESS.md) · [Historical P20 evidence](v1.0-p20-acceptance-evidence-ledger.md) · [P22 handoff](v1.0-p22-release-handoff.md)

**Status:** engineering acceptance evidence for the v1.3.0 workstream; not production clearance, scientific decision or legal approval. Evidence below was obtained on 2026-12-07 against the v1.2.0 code baseline plus the named test changes, using temporary databases. The source-code release and deployment authorization are independent.

## Acceptance matrix

| Requirement | Evidence available | Remaining acceptance criterion |
| --- | --- | --- |
| Complete model and operation matrix | Inventory: 187 concrete Atlas models, 14 infrastructure tables, 201 managed runtime tables; 90 content kinds, 104 governance resources, 188 ready capabilities, zero unassigned responsibilities. Registry-wide API boundary tests below pass. | Verify each applicable successful operation, ownership, stale-state/error path, browser interaction and public projection; identify service-owned, immutable and intentionally unsupported operations explicitly. |
| Create, edit, archive/discard | Historical P07 covers 17 Core/DSM kinds; P08 covers 17 Therapy kinds; P09 covers 34 History legacy proposals. P10/P11 verify Brain and Assessments contracts. New matrix covers denied writes across all 90 kinds. | Complete a per-kind positive action ledger and browser proof; do not treat direct deletion as an expected operation for append-only or governed records. |
| Publication, withdrawal, restore | Historical local PostgreSQL and browser acceptance in P16/W16. | Re-run the complete applicable target workflow with genuine authorized evidence, including public search/graph visibility, rollback, idempotency and audit receipts. |
| Access permissions and MFA | Registry-wide real Django session/CSRF/recovery-MFA boundary tests and prior P01 security tests. | Enroll and verify target operators, TOTP/recovery, revocation and step-up on the real deployment. |
| Worker crash recovery | Selected expired lease and durable completion tests re-passed on PostgreSQL. | Demonstrate actual supervised processes, restart after crash, heartbeat freshness, lease fencing, alert routing and durable storage in staging. |
| Multi-instance and cache consistency | Selected committed-generation/rollback cache test re-passed on PostgreSQL; historical P17 cross-domain tests. | Two real application instances and workers in the intended cache/topology; verify committed invalidation, rollback, concurrent duplicate requests and stale permission handling. |
| Backup and restore | Fresh synthetic PostgreSQL restore with row/sequence/FK, private artifact, corruption and privacy-suppression checks re-passed. | Rehearse representative target database and private storage restore with real adapter, encryption and retention policy. |
| RPO / RTO | Local snapshot boundary and recovery elapsed time measured below. | Owner-approved objectives and end-to-end measured recovery at representative scale, including incident detection and traffic recovery. |
| Firefox, Safari and physical devices | v1.2.0 focused Chromium/Firefox/WebKit checks; reader/graph PR has 24 additional focused tests. | Actual Safari, physical mobile devices, broader workflows and touch behavior. WebKit is not a physical Safari test. |
| Accessibility | Keyboard, responsive, contrast and focus verification for representative journeys. | Complete manual WCAG evaluation, screen-reader/assistive-technology output and remaining complex interactions. |
| Dependency PRs | PRs #52 and #41 were superseded by minimum versions already present in main. Original dependency commits from #70 and #60 are incorporated in this candidate for combined verification. Django 6 (#51) is deferred under the existing minor/patch update policy. | Verify the integrated candidate in CI before merge; assess any major Django upgrade independently. |
| Monitoring, TLS and secrets | Existing fail-closed config and readiness command; no verified target deployment. | Deploy target ingress with HTTPS, protected secrets, health monitoring, alerts and worker supervision; rehearse recovery and rotation. |
| Scientific review | Source/review/rights governance implemented. | Independent qualified reviewers must approve specific records and scope. |
| Content rights | Rights gates and private metadata workflows implemented. | Actual written permission or applicable license for each material, translation, DSM and assessment scope. |
| Educational effectiveness | Study workflows and educational scoring implemented. | Approved study design, consent, real student participation and outcome evaluation. No fabricated participant evidence. |
| Retention and deletion policy | Legal hold, erasure and restore suppression implemented and locally tested. | Approved retention/deletion/legal-hold policy for the actual jurisdiction and deployment, before enabling destructive flags. |

## Newly verified: registry-wide API boundary regression

Test module: `backend/atlas/tests_v130_registry_boundaries.py`. Uses real Django client sessions, CSRF, a one-time MFA recovery token, explicit permissions, isolated fixture data and denied-event audit IDs; no forced authentication.

| Scenario | Requests checked |
| --- | ---: |
| MFA-authenticated Owner lists every content kind and governance resource | 194 permitted |
| Owner attempts an invalid creation for each content kind | 90 rejected |
| View-only actor attempts create, revision, discard, validate, preview and archive for each content kind | 540 rejected |
| Password-only Owner attempts to read each content kind and governance resource | 194 rejected |
| MFA-authenticated operator with no domain grants attempts to read each content kind and governance resource | 194 rejected |
| Total | 1,212 |

All 1,018 rejected requests check the exact response code/status, no-store cache policy and correlated denied audit event. State/revision/governance and canonical table row counts are compared before and after each scenario. This is a boundary/negative-write test, not successful CRUD, field-level equivalence or browser acceptance of every model.

- PostgreSQL 17: 4/4 test methods, 32.719 seconds, fresh temporary cluster stopped successfully.
- SQLite: 4/4 test methods, 17.037 seconds, temporary database destroyed.
- Both suites reported no failed assertions.

Reproduce from the repository root in the Windows venv:

```powershell
backend\.venv\Scripts\python.exe scripts/cms_p07_pg_qa.py atlas.tests_v130_registry_boundaries
```

For SQLite use the isolated test configuration described in [Developer guide](DEVELOPMENT.md); never use canonical data as a test database.

## Newly verified: synthetic PostgreSQL recovery boundary

Harness: `scripts/cms_p07_pg_qa.py --restore-rehearsal`, which provisions an owned temporary loopback-only PostgreSQL cluster. It does not open the canonical database. The recovery exercise includes a disabled synthetic account committed before the snapshot and one committed after the snapshot. Only the former is restored.

| Metric / assertion | Observed result |
| --- | --- |
| Migration records | 132 |
| Tables and rows compared | 202 / 1,880 |
| Validated foreign keys | 369 |
| Private artifacts verified | 2 |
| Logical row digests and sequences | Match |
| Corrupt/missing artifacts, corrupt dump, invalid manifest | Rejected before creating restore destination |
| Restored authorization and revocation | Verified |
| Privacy suppression reconciliation | Verified |
| Dump command time | 0.359 seconds |
| Restore command plus artifact copy | 1.813 seconds |
| Pre-snapshot marker commit to simulated incident | 1.703 seconds |
| Simulated incident to verified restore and suppression reconciliation | 4.422 seconds |
| Known committed post-snapshot writes absent from restored snapshot | 1 synthetic marker |
| Full local exercise | 34.359 seconds |

These times are observations from a tiny local fixture, not service-level objectives, measured production RPO/RTO or evidence of continuous WAL archiving. The incident is simulated; the duration excludes detection, provisioning, external services and resuming user traffic. A representative drill must measure all those phases, check the last acknowledged transaction versus the last recoverable one, and validate actual application health. Do not copy fixture timings into an SLA.

## Newly revalidated: focused recovery and concurrency

PostgreSQL 17 disposable harness: 4/4 test methods, 7.431 seconds of test execution, fresh cluster stopped successfully.

- `DurableJobTests.test_expired_lease_resumes_checkpoint_and_fences_previous_worker`
- `DurableJobTests.test_finalization_failure_keeps_committed_completion_recoverable`
- `PublicGraphMultiInstanceTests.test_worker_local_cache_observes_committed_generation_and_rollback`
- `PostgreSQLConnectionRecoveryAndTwoFactorTemplateTests.test_connection_recovers_after_backend_termination`

A separate seven-test positive lifecycle/publication command lost its tool connection before the final test summary was obtained. It is **unverified**, not a pass or a confirmed application failure.

## Target staging acceptance requirements

Before declaring production readiness, record the target topology and obtain authorization for each drill. Use synthetic data with representative volumes and no actual patient or student personal data unless separately authorized.

1. Provision target TLS, secret storage, two application instances, supervised workers and durable private artifact storage; validate least-privilege service identities.
2. Run the full applicable test matrix at the target revision; verify real MFA, per-domain roles, positive and negative lifecycle tests, public visibility, cache consistency and audit receipts.
3. Inject controlled worker loss, connection failure and concurrent requests; verify fencing, recovery, idempotency, alert delivery and no duplicate side effects.
4. Restore a verified target-scale database and artifact bundle into an isolated recovery environment; record recovery point, acknowledged write loss, each phase duration and actual end-to-end service recovery. Compare to owner-approved RPO/RTO.
5. Collect real-browser/device and assistive-technology acceptance evidence, and separate educational research, scientific, rights and privacy approvals from engineering evidence.

The existing `cms_release_gate` remains fail-closed. No release, retention, erasure or public-apply approval is implied by these engineering tests.
