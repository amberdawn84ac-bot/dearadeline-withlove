# Clean teaching-library cutover — owner-directed requirement

Owner direction, January 2, 2027: remove old lessons from the active student teaching library; publish only rebuilt, independently reviewed high-quality material. This note governs curriculum production and the future production cutover. It is not an executed production migration.

## Observed implementation
Baseline: `ba80941e1e8f43a2dd46404860a61cd6e719bf35`.
- `adeline-brain/prisma/migrations/20261017_reset_legacy_lessons/migration.sql` clears pre-contract-100 canonical content and retires old StudentExperience content outside the openmaic classroom namespace. It also deletes DailyPlan rows. Do not replay it against a live database as a general cleanup: new plans and newer classroom documents are outside its intended scope.
- `app/curriculum/builtin_canonicals.py` returns None; retired repository teaching content is not restored. The old migration is documented in `docs/OPENMAIC_IMPLEMENTATION_MAP.md`; its presence does not establish whether the live database applied it.
- `app/connections/canonical_store.py` supports archiving canonicals (pending approval plus Redis eviction), but a missing canonical may trigger regeneration. DB failure can also fall back to cached content. That mechanism alone is not a quality gate.
- `app/api/classrooms.py` cold canonical slugs include authoring/visual/rubric policy revisions, but saved classroom state uses the stable openmaic classroom + plan-item key. A new canonical hash alone does not remove existing saved lesson views or prevent a ready classroom from reopening.
- The existing reset test covers synthetic users, evidence attempts, and characters, not every academic/persistence invariant. Production migration state, old/new content inventory, and backups are not verified in this workspace.

## Required cutover rules
1. Do not carry old lessons into the replacement library or mark them reviewed based on format/version, appearance, cache status, or a generated rubric. Before cutover, register approved exact replacement revisions and their objective coverage using existing IDs.
2. Retire unapproved teaching content from all student discovery, Today, Explore, family queues, library, direct classroom links, interrupted sessions and cache paths. Keep topics and prerequisite/standards identities and route choices where relevant; show a clear replacement-pending state. Do not silently reauthor on access or run paid calls.
3. Do not delete learner accounts, learner submissions, assessment attempts/evaluations, mastery, portfolio, credits, transcript, course awards, saved responses or evidence provenance. Retain the old revision/slug reference and a restricted archival copy necessary to interpret existing evidence; exclude it from active teaching. Never cascade-delete a historical record. Physical deletion of orphaned teaching payload is a distinct operation only after dependency and backup verification.
4. Preserve safe authenticated access to prior work as history, not as an active lesson. Never insert a replacement into a completed attempt or award credit twice. A replacement session is a distinct revision while learner history remains continuous.
5. Store approval for the exact lesson revision; generated or newly edited content stays draft until independent review and authorized approval. Failure/unavailability of the approval check fails closed for active teaching, including Redis fallback. No mass regeneration.
6. Use aggregate-only inventory before migration (companion SQL). Stage on a disposable full-schema copy, verify backups and a realistic restore procedure, preview exact affected teaching revisions, and coordinate the teaching cutoff with the approved new material. Test idempotency, preserved record references and evidence contents, distinct new revision, stale caches/API access, unauthenticated/sibling isolation, resume, history, and unchanged mastery/credits. Require before/after counts and integrity comparisons, no actual student content in logs.
7. Approve release only once instructional and software gates pass. Production execution needs verified live access and an exact reviewed migration or existing supported retirement operation. Do not claim deletion or deployment from a document, code test or preview build.

## Current status

- Historical reset exists in main: verified by source inspection.
- Current production inventory and historic migration application: NOT EVALUATED.
- New classroom retirement, exact-revision publication enforcement, and student-history verification: OPEN.
- Production changes in this work item: NONE.
- Metered calls: NONE.
