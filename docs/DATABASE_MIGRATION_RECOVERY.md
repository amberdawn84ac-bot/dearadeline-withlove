# Production Prisma Migration Recovery

## Historical incident and current startup contract

The earlier Railway incident reported `P3009` on `20260327192741_init_8_track_schema` and `P3008` on `20260529_add_focus_and_multimodal`. At that time a permissive startup fallback could continue after a failed migration. That description is historical, not the current implementation.

Verified against main `9603fb103a9c921b9dd86545f872d083e70fe8fb` on December 30, 2026:

- `adeline-brain/entrypoint.sh` uses `set -e`. With a database DSN, migration failure prevents startup; `prisma migrate deploy` has a 120-second timeout.
- `scripts/repair_initial_migration.py` checks the historical failure signature and expected enums, columns and indexes; it may add specific missing foreign keys. Only its dedicated exit code 42 permits the entrypoint to resolve the historical initial migration as applied; other failures stop startup.
- `scripts/repair_migration_history.py --list` checks the supported historical schema, may add missing known focus enum values, and lists only the supported unresolved baseline migrations for Prisma resolution. It is **not** a read-only diagnostic command.
- Schema seeds are required and failures also stop startup. Optional content seeds are separate. Do not substitute a new unchecked migration-resolution shortcut.

Both production deployments reported success on the above commit; that is deployment evidence, not proof of the current production backup contents or a production restore rehearsal.

## Safety rule

Do not delete migration rows, reset the database, run `prisma migrate reset`, or mark the failed migration applied until the live schema has been inspected.

Student identities, conversations, curriculum, journal records, standards evidence, credits, portfolios, and transcripts must be preserved.

## 1. Back up first

Create a Supabase database backup or point-in-time recovery checkpoint before changing migration history.

Record:

- backup/checkpoint timestamp
- current Railway deployment ID
- current Git commit
- database host and database name, without copying credentials into an issue or log

## 2. Inspect migration history

Run this read-only query in the Supabase SQL editor:

```sql
SELECT
  migration_name,
  started_at,
  finished_at,
  rolled_back_at,
  applied_steps_count,
  logs
FROM "_prisma_migrations"
ORDER BY started_at;
```

For `20260327192741_init_8_track_schema`, determine:

- whether `finished_at` is null
- whether `rolled_back_at` is null
- the exact failing statement in `logs`
- whether `applied_steps_count` is greater than zero

## 3. Inspect the objects from the failed migration

These checks are read-only:

```sql
SELECT typname
FROM pg_type
WHERE typname IN (
  'UserRole',
  'Track',
  'BlockType',
  'EvidenceVerdict',
  'DifficultyLevel'
)
ORDER BY typname;

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN (
    'User',
    'Lesson',
    'LessonTrack',
    'LessonBlock',
    'Evidence',
    'StudentLesson'
  )
ORDER BY table_name;
```

Also verify the expected primary keys, indexes, and foreign keys. A table merely existing does not prove that the migration completed correctly.

```sql
SELECT
  tc.table_name,
  tc.constraint_name,
  tc.constraint_type
FROM information_schema.table_constraints AS tc
WHERE tc.table_schema = 'public'
  AND tc.table_name IN (
    'User',
    'Lesson',
    'LessonTrack',
    'LessonBlock',
    'Evidence',
    'StudentLesson'
  )
ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name;
```

## 4. Choose the recovery based on evidence

### A. The entire migration is already represented correctly

Only after every expected enum, table, column, index, primary key, and foreign key is verified:

```sh
prisma migrate resolve \
  --applied 20260327192741_init_8_track_schema \
  --schema /app/prisma/schema.prisma
```

Then run:

```sh
prisma migrate deploy --schema /app/prisma/schema.prisma
```

### B. The migration was partially applied

Do not mark it applied.

1. Identify exactly which statements succeeded and failed.
2. Write a reviewed, idempotent repair SQL script for only the missing or incorrect objects.
3. Apply the repair inside a controlled maintenance window.
4. Verify the complete expected schema.
5. Mark the migration applied.
6. Run `prisma migrate deploy`.

### C. The migration did not apply and no objects exist

Mark the failed migration rolled back:

```sh
prisma migrate resolve \
  --rolled-back 20260327192741_init_8_track_schema \
  --schema /app/prisma/schema.prisma
```

Then run `prisma migrate deploy`. Do this only when the inspection proves there is no partially created state.

## 5. Verify application data after recovery

Read-only verification should confirm:

- existing student username/PIN login still works
- existing `User` IDs are unchanged
- canonical lesson counts are unchanged
- conversation and journal tables retain their row counts
- transcript and standards mastery row counts are unchanged
- `prisma migrate deploy` exits successfully on two consecutive runs
- Railway health check remains green

## 6. Preserve fail-closed startup and prove recovery

The guarded historical reconciliation described above is already implemented; do not restore the old permissive fallback. If it refuses startup, inspect the reported schema discrepancy rather than weakening the verification.

CI's disposable PostgreSQL restore step seeds a synthetic guardian, learner, explicit consent, journal entry and sealed transcript entry, dumps the test database, restores to a separate test database, checks the actual values and ownership relationships, then removes the synthetic rows from the original test database. A passing CI run proves those records survive this isolated restore; it does not prove production backup availability or reconstruct external authentication, object storage, or other service state.

For a production recovery rehearsal, first obtain the owner's approval and a separately isolated, access-controlled destination. Verify backup availability and recovery point, rehearse there without releasing or overwriting live learner records, confirm user ownership, evidence/portfolio/transcript integrity and authentication recovery, record recovery time and any loss, and securely remove temporary private data when authorized. Never restore over production to demonstrate a test. Production rehearsal remains an open release gate.

New journal/sketchnote or other schema changes must use reviewed migrations with current student ownership; never create production schema at runtime with SQLAlchemy `create_all`.
