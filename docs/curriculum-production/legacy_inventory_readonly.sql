-- Aggregate-only preflight. Read the retirement plan before use.
-- PostgreSQL; run against the explicitly authorized database with a read-only role.
-- This does not delete, publish, regenerate, list individual learners or expose content.
BEGIN TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '10s';

SELECT count(*) FILTER (WHERE finished_at IS NOT NULL AND rolled_back_at IS NULL)
    AS historical_reset_successful_migration_records
FROM "_prisma_migrations"
WHERE migration_name = '20261017_reset_legacy_lessons';

SELECT "contractVersion" AS contract_version, track, COALESCE("pendingApproval", FALSE) AS pending,
       count(*) AS rows,
       count(*) FILTER (WHERE "blocksJson" IS NOT NULL AND "blocksJson" <> '[]'::jsonb) AS nonempty_blocks
FROM "CanonicalLesson"
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;

SELECT CASE WHEN "planItemId" LIKE 'openmaic-classroom-v1:%' THEN 'classroom' ELSE 'legacy' END AS namespace,
       status,
       count(*) AS rows,
       count(*) FILTER (WHERE "blocksJson" IS NOT NULL AND "blocksJson" <> '[]'::jsonb) AS nonempty_blocks,
       count(*) FILTER (WHERE "metadataJson" IS NOT NULL AND "metadataJson" <> '{}'::jsonb) AS nonempty_metadata
FROM "StudentExperience"
GROUP BY 1, 2 ORDER BY 1, 2;

-- Context only; counts do not establish review approval or content quality.
SELECT (SELECT count(*) FROM "DailyPlan") AS daily_plans,
       (SELECT count(*) FROM "EvidenceAttempt") AS evidence_attempts,
       (SELECT count(*) FROM "EvidenceEvaluation") AS evidence_evaluations,
       (SELECT count(*) FROM "StudentSkillState") AS student_skill_states,
       (SELECT count(*) FROM "CourseAward") AS course_awards;
ROLLBACK;
