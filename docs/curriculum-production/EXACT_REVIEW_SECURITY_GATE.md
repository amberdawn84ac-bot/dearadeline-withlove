# Exact-revision curriculum security gate — draft, HOLD

This patch does not deploy or approve any curriculum. Keep the emergency
`CURRICULUM_TEACHING_HOLD` engaged after a separately verified safe cutover.
The exact-review runtime gate defaults on; development and production cannot
disable it through environment flags. An explicitly configured `ADELINE_ENV=test`
plus `CURRICULUM_EXACT_REVIEW_REQUIRED=false` branch exercises pre-existing
synthetic integration fixtures only. The exact-review tests enable it.

## Boundary

- A private admin-only, no-store `GET /api/admin/tasks/canonicals/{slug}/review`
  returns the full current pending canonical, including server-side keys, and
  the SHA-256 digest of all its persisted teaching fields. No learner gets
  this payload or the full planning blueprint/mastery scoring rubric.
- `POST .../{slug}/approve` requires that digest. Recompute from the current
  row under `SELECT FOR UPDATE`, update pending status/revision only if it
  still matches, store the digest, invalidate Redis without caching a
  subsequent potentially changed row. Missing or reformulated content fails
  closed. Human review remains the decision; a digest is identity, not
  evidence of educational quality.
- A new nullable migration column `approvedReviewDigest` does not silently
  approve old rows. A new write, including archive, clears it. Approval
  lookup rechecks content and digest against the database, not Redis or
  repository fallbacks. Unpublished rows are not authoring misses.
- All mounted classroom learner read/open, response/draft/position,
  conversation, materials and assessment paths enforce the exact reviewed
  private blueprint, scenes/key bytes, sources, rubric/quality and
  teaching-standard marker. A previously approved but now modified row
  cannot serve teaching or write assessment/mastery credit. Classroom
  mutations verify within the transaction; assessment holds the canonical
  share lock through its writes. Only saved, reviewed materials may be
  shown. Existing evidence/draft history is still readable and not erased.
- Unreviewed family/legacy generation, conversation, unit-map, study
  invitation and scaffold surfaces remain withheld because they do not yet
  have reviewed-exact-revision publication. Existing study moderation and
  saved-work history remain independent. The legacy experience builder was
  unmounted already; its CI regression is fixed by checking publication
  before invalidation; direct/poll access is also hardened.

## Remaining release blockers

1. No secure importer and assignment workflow yet connects owner-only
   reviewed lesson packages to pending private DB canonical rows and student
   classroom snapshots. A learner with no reviewed assignment receives a
   clear HTTP 423; no paid authoring fallback creates or serves unreviewed
   instruction. Build and independently test the private, role-checked,
   schema-validated importer and exact approved assignment before release.
2. Historical keys in public Git cannot become secret by deletion from the
   working tree; use fresh independent assessments and never commit private
   keys/source ZIPs. Review actual Supabase/RLS/table privileges and backup
   access; server route controls alone cannot prove direct DB/project access
   is safe.
3. The approval migration and locking must run against disposable CI
   Postgres; verify privilege boundaries, tenant checks, cache outage and
   concurrent revision replacement, then complete browser/mobile/print and
   full synthetic family acceptance. No local DB or paid provider was used.
4. Do not merge/deploy or turn off the global hold until independent review,
   expected revision checks, complete verified snapshots and release gates
   pass. No evidence/credit/student records were changed by this patch.
