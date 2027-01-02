# Exact-revision publication security candidate — 2027-01-02

**Do not merge, deploy, apply this migration to production or turn off the teaching hold yet.** Candidate files under `adeline-brain/` are based on inspected main `ba80941…` + draft PR #191 `6c9717…` overlay. Port onto latest hold branch with review; staging schema and surrounding runtime are not validated. No production DB/AI/deploy calls were made.

## Design

Authorization is a server-side transaction anchored to an exact immutable snapshot of the canonical row, all teaching/evaluation fields and a monotonically advancing revocation epoch. Reviewer must be an authenticated ADMIN; lock role and candidate, reject missing/wrong digest, require complete delivery package and an explicit independent-review declaration. Reviewer sees snapshot/digest through no-store admin detail endpoint; POST explicitly supplies that same digest, meaningful review note, and literal true attestation. Database stores review event privately; activation matches same snapshot. Archive/edit invalidates older approval even if prior contents return. Legacy rows enter pending, never deleted. Canonical store no longer trusts Redis or a built-in fallback for publishing. Generated writes always pending. This protects against stale approval, unreviewed publishing, cache drift and unauthorized browser writes. It does not prove a reviewer is educationally qualified, actually independent, or that a service DB administrator cannot fabricate review evidence. DB service owner remains a trusted security boundary; separately test its grants and connection permissions.

References consulted: [OWASP Transaction Authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html), [PostgreSQL locking](https://www.postgresql.org/docs/current/explicit-locking.html), [PostgreSQL binary functions](https://www.postgresql.org/docs/current/functions-binarystring.html).

## Candidate files

- `app/api/admin_tasks.py`: explicit bearer + ADMIN check; new GET detail; reviewed digest POST; errors and cache eviction.
- `app/connections/canonical_store.py`: verified DB-only store reads; always pending saves; disabled old slug-only approve; digest on review queue; preserve archive history.
- `app/jobs/warmup_jobs.py`: no cache warm until reviewed serving works.
- `app/services/publication_review.py`: locked exact approval, validated complete delivery, private audit event.
- `app/services/reviewed_delivery.py`: context-aware comparison helper for runtime wiring; **not yet called by all student-serving paths**.
- `prisma/schema.prisma`: review relationship and epoch.
- `prisma/migrations/20270102_reviewed_publication/migration.sql`: private append-only review store, guarded publication trigger, quarantine legacy pending flags.
- `tests/reviewed_publication_sql.mjs`: isolated PGlite PostgreSQL behavior suite.
- `tests/test_publication_review.py`, `tests/test_reviewed_delivery.py`, `tests/test_canonical_review_store.py`: isolated Python suite.

## Verification completed

- 20 unittest cases pass: wrong/missing digest and role, bad/partial package, no write on stale/repeated review, lock ordering, compare-and-swap rollback, immutable full delivery comparison, private learner fields excluded, legacy package rejected, outages distinct from misses, no Redis/fallback authorization, generated write forced pending even if caller asks to publish, and old approval refuses.
- Isolated PGlite migration passed: legacy quarantine, insertion forced pending, direct false rejected, wrong-canonical review denied, exact activation, archive epoch/replay invalidation, edit invalidation, append-only update/delete denied, authenticated browser role cannot read private snapshots, synthetic EvidenceAttempt unchanged.
- Python source compiled. Prisma validate, full application tests, actual PostgreSQL production-shaped staging schema/grants and concurrent connection tests not run; no operational safety claim.
- Rebase detail: CanonicalApprovalUnavailable remains the failure type. Former cache test that mocks _db_revision must now mock the authoritative _db_get path (do not weaken the outage expectation). Check parent branch dashboard POST against new schema and GET review detail; previously slug-only POST intentionally fails. Existing canonical lessons lack exact reviewed delivery envelope; none is silently promoted.

## Proposed runtime callsite changes (not applied)

The existing ready learner documents can bypass canonical store. A safe merge requires the following minimum replacement operations:

1. `app/api/classrooms.py`: in `build_document`, replace immediately writing phase ready and then saving canonical with staging a review-pending canonical containing the exact immutable delivery envelope **first**, then a minimal review-pending status. Envelope uses freeze_delivery; do not include private learner work. Generate new canonical only via an authorized authoring queue.
2. `prepare_classroom`: replace existing saved-ready/reference registry/rebuild-on-miss return paths with exact active publication selection. For existing candidate doc, run `await require_reviewed_delivery(conn, doc)` while in the classroom transaction; for no matching active review, return 423 and no provider call. Copy the reviewed package exactly; do not normalize/reconstruct differently. Learner identity/storage ID is distinct from stable canonical review slug. Never overwrite old work; preserve it as history and assign a separate reviewed delivery identity if necessary.
3. `public_state`: replace sync ready/plan serialization with guarded async path for instructional content using the same helper; review-pending response contains status only. Never reveal unreviewed plan/scene/context or answer key. Do not return the private review snapshot itself to learner routes.
4. `save_classroom_draft`, `save_classroom_position`, `save_response`, `converse`, `scene_materials`, `assess_response` and `classroom_assessment.assess_saved_work`: insert exact delivery guard inside transaction before teaching/assessment/provider usage/new credit evidence. Preserve existing read-only saved-work historical endpoints. Do not mutate canonical reviewed scene resources; resolve approved attachment manifest rather than append unreviewed generated material. Continue to apply ordinary learner ownership and existing mastery/credit guards.
5. `app/api/study.py`: old group docs can copy saved ready classroom and group approve can synthesize a new slug. Hold instruction-start/join/approval/invite pathways; when resuming exact reviewed canonical identity remains stable even when room ID differs. Preserve moderation tools and history; don't copy private student state to groups. Parent has separately patched hold coverage, verify the latest version.
6. Review alternate teaching surfaces (daily bread deep dives, unit/weekly guide, conversation/scaffold/genui, built-in reference contexts) and apply equivalent hold or immutable publication verification. The new canonical store alone is not a system-wide gate.

## Release prerequisites

- Import and validate approved authoring package with stable canonical ID/standard identifiers, complete delivery, verified source manifest, exact review digest and independent role; dashboard renders safe review detail, no untrusted HTML/attribute/script interpolation, bearer auth and exact POST.
- Isolated real PostgreSQL full schema dry run incl pg/Prisma versions, role ownership and grants/RLS, two concurrent connections editing/approving and archiving/replaying, privilege-negative tests, actual asyncpg transactions, JSON/timestamp round trips, fail-closed schema mismatch/outage. Do not expose audit table to browser/service unrelated roles.
- All runtime routes blocked when no matching active review and no new meter/credit/evidence on denied attempts; verify old history/credits/evidence untouched. Exact learner copy allowed, content mutation denied; family/group ownership boundaries; no answer key leaks or cross-learner data.
- Full repo unit/integration CI, browser mobile/desktop and dashboard tests; staging rollout, data preservation inventories and rollback plan; publication review independently audited. Measure DB-only serving performance before introducing any safe cache.
- Production release only after reviewed gate covers all runtime pathways and a separately authorized verified deployment. Hold may keep instruction unavailable; do not open it just to eliminate the 423.
