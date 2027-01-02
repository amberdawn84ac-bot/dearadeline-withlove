-- apply_all.sql — Run this once to bring the database fully up to date.
-- Safe to run against a DB that already has InviteCode + student_journal.
-- All CREATE statements use IF NOT EXISTS. All ALTER TYPE uses IF NOT EXISTS.

-- ── Enums ─────────────────────────────────────────────────────────────────────

DO $$ BEGIN
  CREATE TYPE "UserRole" AS ENUM ('STUDENT', 'PARENT', 'ADMIN');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE "Track" AS ENUM (
    'CREATION_SCIENCE', 'HEALTH_NATUROPATHY', 'HOMESTEADING',
    'GOVERNMENT_ECONOMICS', 'JUSTICE_CHANGEMAKING', 'DISCIPLESHIP',
    'TRUTH_HISTORY', 'ENGLISH_LITERATURE'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

ALTER TYPE "Track" ADD VALUE IF NOT EXISTS 'APPLIED_MATHEMATICS';
ALTER TYPE "Track" ADD VALUE IF NOT EXISTS 'CREATIVE_ECONOMY';

DO $$ BEGIN
  CREATE TYPE "BlockType" AS ENUM ('TEXT', 'PRIMARY_SOURCE', 'LAB_MISSION', 'RESEARCH_MISSION', 'QUIZ');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'NARRATIVE';

DO $$ BEGIN
  CREATE TYPE "EvidenceVerdict" AS ENUM ('VERIFIED', 'ARCHIVE_SILENT', 'RESEARCH_MISSION');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE "DifficultyLevel" AS ENUM ('EMERGING', 'DEVELOPING', 'EXPANDING', 'MASTERING');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE "XAPIVerb" AS ENUM (
    'experienced', 'completed', 'attempted', 'passed', 'failed',
    'scored', 'interacted', 'created', 'shared', 'observed',
    'practiced', 'researched', 'sealed'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE "CreditType" AS ENUM ('CORE', 'ELECTIVE', 'PHYSICAL_ED', 'FINE_ARTS', 'HOMESTEAD');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE "GradeLetter" AS ENUM (
    'A_PLUS', 'A', 'A_MINUS', 'B_PLUS', 'B', 'B_MINUS',
    'C_PLUS', 'C', 'C_MINUS', 'D_PLUS', 'D', 'D_MINUS',
    'F', 'PASS', 'FAIL', 'INCOMPLETE'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TYPE "AgentName" AS ENUM (
    'HistorianAgent', 'ScienceAgent', 'DiscipleshipAgent', 'RegistrarAgent'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ── Tables ────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS "User" (
    "id"          TEXT      NOT NULL,
    "name"        TEXT      NOT NULL,
    "email"       TEXT      NOT NULL,
    "role"        "UserRole" NOT NULL,
    "isHomestead" BOOLEAN   NOT NULL DEFAULT false,
    "gradeLevel"  TEXT,
    "createdAt"   TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt"   TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "User_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "User_email_key" ON "User"("email");
CREATE INDEX IF NOT EXISTS "User_role_idx"  ON "User"("role");
CREATE INDEX IF NOT EXISTS "User_email_idx" ON "User"("email");

CREATE TABLE IF NOT EXISTS "Lesson" (
    "id"               TEXT NOT NULL,
    "title"            TEXT NOT NULL,
    "estimatedMinutes" INTEGER NOT NULL,
    "targetGrades"     TEXT[],
    "createdAt"        TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt"        TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "Lesson_pkey" PRIMARY KEY ("id")
);

CREATE TABLE IF NOT EXISTS "LessonTrack" (
    "lessonId" TEXT    NOT NULL,
    "track"    "Track" NOT NULL,
    CONSTRAINT "LessonTrack_pkey" PRIMARY KEY ("lessonId", "track")
);

CREATE TABLE IF NOT EXISTS "LessonBlock" (
    "id"                 TEXT             NOT NULL,
    "lessonId"           TEXT             NOT NULL,
    "track"              "Track"          NOT NULL,
    "blockType"          "BlockType"      NOT NULL,
    "difficulty"         "DifficultyLevel" NOT NULL,
    "order"              INTEGER          NOT NULL,
    "title"              TEXT             NOT NULL,
    "content"            TEXT             NOT NULL,
    "isSilenced"         BOOLEAN          NOT NULL DEFAULT false,
    "tags"               TEXT[],
    "homesteadEnabled"   BOOLEAN          NOT NULL DEFAULT false,
    "homesteadContent"   TEXT,
    "homesteadPractical" TEXT,
    "createdAt"          TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "LessonBlock_pkey" PRIMARY KEY ("id")
);

CREATE INDEX IF NOT EXISTS "LessonBlock_lessonId_order_idx" ON "LessonBlock"("lessonId", "order");
CREATE INDEX IF NOT EXISTS "LessonBlock_blockType_idx"      ON "LessonBlock"("blockType");

CREATE TABLE IF NOT EXISTS "Evidence" (
    "id"                  TEXT             NOT NULL,
    "blockId"             TEXT             NOT NULL,
    "sourceTitle"         TEXT             NOT NULL,
    "sourceUrl"           TEXT             NOT NULL,
    "similarityScore"     DOUBLE PRECISION NOT NULL,
    "verdict"             "EvidenceVerdict" NOT NULL,
    "chunk"               TEXT             NOT NULL,
    "retrievedAt"         TIMESTAMP(3)     NOT NULL,
    "citationAuthor"      TEXT             NOT NULL DEFAULT '',
    "citationYear"        INTEGER          NOT NULL DEFAULT 0,
    "citationArchiveName" TEXT             NOT NULL DEFAULT '',
    CONSTRAINT "Evidence_pkey" PRIMARY KEY ("id")
);

CREATE INDEX IF NOT EXISTS "Evidence_blockId_idx"         ON "Evidence"("blockId");
CREATE INDEX IF NOT EXISTS "Evidence_verdict_idx"         ON "Evidence"("verdict");
CREATE INDEX IF NOT EXISTS "Evidence_similarityScore_idx" ON "Evidence"("similarityScore");

CREATE TABLE IF NOT EXISTS "StudentLesson" (
    "studentId"   TEXT NOT NULL,
    "lessonId"    TEXT NOT NULL,
    "startedAt"   TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "completedAt" TIMESTAMP(3),
    CONSTRAINT "StudentLesson_pkey" PRIMARY KEY ("studentId", "lessonId")
);

CREATE TABLE IF NOT EXISTS "StudentExperience" (
    id TEXT NOT NULL,
    "studentId" TEXT NOT NULL,
    "planItemId" TEXT NOT NULL,
    "canonicalSlug" TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started',
    title TEXT,
    track TEXT,
    "blocksJson" JSONB NOT NULL DEFAULT '[]'::jsonb,
    "metadataJson" JSONB NOT NULL DEFAULT '{}'::jsonb,
    "errorMessage" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "StudentExperience_pkey" PRIMARY KEY (id),
    CONSTRAINT "StudentExperience_status_check" CHECK (status IN ('not_started', 'generating', 'ready', 'failed')),
    CONSTRAINT "StudentExperience_student_plan_key" UNIQUE ("studentId", "planItemId")
);
CREATE INDEX IF NOT EXISTS "StudentExperience_student_status_idx" ON "StudentExperience" ("studentId", status);

CREATE TABLE IF NOT EXISTS "DailyPlan" (
    "studentId" TEXT NOT NULL,
    "forDate" DATE NOT NULL,
    "planJson" JSONB NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "DailyPlan_pkey" PRIMARY KEY ("studentId", "forDate")
);
CREATE INDEX IF NOT EXISTS "DailyPlan_date_idx" ON "DailyPlan" ("forDate");

CREATE TABLE IF NOT EXISTS "InviteCode" (
    "id"             TEXT    NOT NULL,
    "code"           TEXT    NOT NULL,
    "isUsed"         BOOLEAN NOT NULL DEFAULT false,
    "claimedByEmail" TEXT,
    "createdAt"      TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "InviteCode_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "InviteCode_code_key" ON "InviteCode"("code");
CREATE INDEX IF NOT EXISTS "InviteCode_code_idx"        ON "InviteCode"("code");

CREATE TABLE IF NOT EXISTS "LearningRecord" (
    "id"            TEXT             NOT NULL,
    "studentId"     TEXT             NOT NULL,
    "lessonId"      TEXT             NOT NULL,
    "blockId"       TEXT,
    "verb"          "XAPIVerb"       NOT NULL,
    "objectId"      TEXT             NOT NULL,
    "objectName"    TEXT             NOT NULL,
    "track"         "Track"          NOT NULL,
    "oasStandard"   TEXT             NOT NULL DEFAULT '',
    "gradeLevel"    TEXT             NOT NULL DEFAULT '',
    "isHomestead"   BOOLEAN          NOT NULL DEFAULT false,
    "agentName"     "AgentName",
    "blockType"     TEXT             NOT NULL DEFAULT '',
    "durationMs"    INTEGER,
    "completion"    BOOLEAN          NOT NULL DEFAULT false,
    "response"      TEXT,
    "scoreRaw"      DOUBLE PRECISION,
    "scoreMin"      DOUBLE PRECISION,
    "scoreMax"      DOUBLE PRECISION,
    "statementJson" JSONB            NOT NULL DEFAULT '{}',
    "timestamp"     TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "createdAt"     TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "LearningRecord_pkey" PRIMARY KEY ("id")
);

CREATE INDEX IF NOT EXISTS "LearningRecord_studentId_idx" ON "LearningRecord"("studentId");
CREATE INDEX IF NOT EXISTS "LearningRecord_lessonId_idx"  ON "LearningRecord"("lessonId");
CREATE INDEX IF NOT EXISTS "LearningRecord_track_idx"     ON "LearningRecord"("track");
CREATE INDEX IF NOT EXISTS "LearningRecord_verb_idx"      ON "LearningRecord"("verb");
CREATE INDEX IF NOT EXISTS "LearningRecord_timestamp_idx" ON "LearningRecord"("timestamp");

CREATE TABLE IF NOT EXISTS "TranscriptEntry" (
    "id"                  TEXT             NOT NULL,
    "studentId"           TEXT             NOT NULL,
    "lessonId"            TEXT             NOT NULL,
    "courseTitle"         TEXT             NOT NULL,
    "track"               "Track"          NOT NULL,
    "oasStandards"        TEXT[]           NOT NULL DEFAULT '{}',
    "activityDescription" TEXT             NOT NULL DEFAULT '',
    "creditHours"         DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    "creditType"          "CreditType"     NOT NULL DEFAULT 'ELECTIVE',
    "gradeLetter"         "GradeLetter",
    "percentScore"        DOUBLE PRECISION,
    "isHomesteadCredit"   BOOLEAN          NOT NULL DEFAULT false,
    "agentName"           "AgentName",
    "researcherActivated" BOOLEAN          NOT NULL DEFAULT false,
    "completedAt"         TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "sealedAt"            TIMESTAMP(3),
    "xapiStatementId"     TEXT,
    "createdAt"           TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "TranscriptEntry_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "TranscriptEntry_studentId_lessonId_key"
    ON "TranscriptEntry"("studentId", "lessonId");
CREATE INDEX IF NOT EXISTS "TranscriptEntry_studentId_idx"   ON "TranscriptEntry"("studentId");
CREATE INDEX IF NOT EXISTS "TranscriptEntry_track_idx"       ON "TranscriptEntry"("track");
CREATE INDEX IF NOT EXISTS "TranscriptEntry_creditType_idx"  ON "TranscriptEntry"("creditType");
CREATE INDEX IF NOT EXISTS "TranscriptEntry_completedAt_idx" ON "TranscriptEntry"("completedAt");

CREATE TABLE IF NOT EXISTS "SpacedRepetitionCard" (
    "id"             TEXT             NOT NULL,
    "studentId"      TEXT             NOT NULL,
    "conceptId"      TEXT             NOT NULL,
    "conceptName"    TEXT             NOT NULL,
    "track"          "Track"          NOT NULL,
    "interval"       INTEGER          NOT NULL DEFAULT 1,
    "easeFactor"     DOUBLE PRECISION NOT NULL DEFAULT 2.5,
    "repetitions"    INTEGER          NOT NULL DEFAULT 0,
    "lastQuality"    INTEGER,
    "masteryLevel"   DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    "dueAt"          TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "lastReviewedAt" TIMESTAMP(3),
    "createdAt"      TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt"      TIMESTAMP(3)     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "SpacedRepetitionCard_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "SpacedRepetitionCard_studentId_conceptId_key"
    ON "SpacedRepetitionCard"("studentId", "conceptId");
CREATE INDEX IF NOT EXISTS "SpacedRepetitionCard_studentId_idx"    ON "SpacedRepetitionCard"("studentId");
CREATE INDEX IF NOT EXISTS "SpacedRepetitionCard_dueAt_idx"        ON "SpacedRepetitionCard"("dueAt");
CREATE INDEX IF NOT EXISTS "SpacedRepetitionCard_track_idx"        ON "SpacedRepetitionCard"("track");
CREATE INDEX IF NOT EXISTS "SpacedRepetitionCard_masteryLevel_idx" ON "SpacedRepetitionCard"("masteryLevel");

-- ── 2026-04-02: HippocampusDocument (pgvector embeddings) ──────────────────────

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS "HippocampusDocument" (
    "id"                      TEXT          NOT NULL,
    "source_title"            TEXT          NOT NULL,
    "source_url"              TEXT          NOT NULL,
    "source_type"             TEXT          NOT NULL DEFAULT 'PRIMARY_SOURCE',
    "chunk"                   TEXT          NOT NULL,
    "embedding"               vector(1536)  NOT NULL,
    "citation_author"         TEXT          NOT NULL DEFAULT '',
    "citation_year"           INTEGER,
    "citation_archive_name"   TEXT          NOT NULL DEFAULT '',
    "track"                   TEXT          NOT NULL,
    "created_at"              TIMESTAMP(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at"              TIMESTAMP(3)  NOT NULL,
    CONSTRAINT "HippocampusDocument_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "HippocampusDocument_source_url_track_key"
    ON "HippocampusDocument"("source_url", "track");
CREATE INDEX IF NOT EXISTS "HippocampusDocument_track_idx" ON "HippocampusDocument"("track");
CREATE INDEX IF NOT EXISTS "HippocampusDocument_source_url_idx" ON "HippocampusDocument"("source_url");
CREATE INDEX IF NOT EXISTS "HippocampusDocument_embedding_idx"
    ON "HippocampusDocument" USING ivfflat ("embedding" vector_cosine_ops) WITH (lists = 100);

-- ── 2026-04-03: User onboarding fields ───────────────────────────────────────

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "mathLevel" INTEGER;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "elaLevel" INTEGER;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "scienceLevel" INTEGER;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "historyLevel" INTEGER;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "interests" TEXT[] DEFAULT '{}';
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "learningStyle" TEXT;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "pacingMultiplier" DOUBLE PRECISION;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "state" TEXT;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "targetGraduationYear" INTEGER;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "User" ADD COLUMN "onboardingComplete" BOOLEAN NOT NULL DEFAULT false;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS "User_onboardingComplete_idx" ON "User"("onboardingComplete");

-- ── 2026-05-23 (moved up): Book table creation ─────────────────────────────────

CREATE TABLE IF NOT EXISTS "Book" (
    id TEXT PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    description TEXT,
    track "Track" NOT NULL,
    "gradeBand" TEXT,
    "lexileLevel" INTEGER,
    "coverImageUrl" TEXT,
    "sourceUrl" TEXT,
    isbn TEXT,
    "totalPages" INTEGER,
    "createdAt" TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    "updatedAt" TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ── 2026-04-04: Book table extensions for Bookshelf v1 ─────────────────────────

DO $$ BEGIN
  ALTER TABLE "Book" ADD COLUMN "source_url" TEXT;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "Book" ADD COLUMN "lexile_level" INTEGER;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "Book" ADD COLUMN "grade_band" TEXT;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "Book" ADD COLUMN "description" TEXT;
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "Book" ADD COLUMN "track" TEXT NOT NULL DEFAULT '';
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "Book" ADD COLUMN "embedding" vector(1536);
EXCEPTION WHEN duplicate_column THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "Book" ADD CONSTRAINT "Book_source_url_unique" UNIQUE ("source_url");
EXCEPTION WHEN duplicate_table OR unique_violation THEN NULL; END $$;

CREATE INDEX IF NOT EXISTS "Book_track_idx" ON "Book"("track");
CREATE INDEX IF NOT EXISTS "Book_lexile_level_idx" ON "Book"("lexile_level");
CREATE INDEX IF NOT EXISTS "Book_embedding_idx" ON "Book" USING hnsw ("embedding" vector_cosine_ops);

-- ── 2026-04-04: ReadingSession table ──────────────────────────────────────────

CREATE TABLE IF NOT EXISTS "ReadingSession" (
    "id" TEXT NOT NULL,
    "studentId" TEXT NOT NULL,
    "bookId" TEXT NOT NULL,
    "status" TEXT NOT NULL,
    "startedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "completedAt" TIMESTAMP(3),
    "pagesRead" INTEGER NOT NULL DEFAULT 0,
    "totalPages" INTEGER,
    "currentLocation" TEXT,
    "studentReflection" TEXT,
    "readingMinutes" INTEGER NOT NULL DEFAULT 0,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    CONSTRAINT "ReadingSession_pkey" PRIMARY KEY ("id"),
    CONSTRAINT "ReadingSession_studentId_fkey" FOREIGN KEY ("studentId") REFERENCES "User" ("id") ON DELETE CASCADE,
    CONSTRAINT "ReadingSession_bookId_fkey" FOREIGN KEY ("bookId") REFERENCES "Book" ("id") ON DELETE CASCADE,
    CONSTRAINT "ReadingSession_status_check" CHECK ("status" IN ('reading', 'finished', 'wishlist'))
);

CREATE UNIQUE INDEX IF NOT EXISTS "ReadingSession_studentId_bookId_key" ON "ReadingSession"("studentId", "bookId");
CREATE INDEX IF NOT EXISTS "ReadingSession_studentId_idx" ON "ReadingSession"("studentId");
CREATE INDEX IF NOT EXISTS "ReadingSession_bookId_idx" ON "ReadingSession"("bookId");
CREATE INDEX IF NOT EXISTS "ReadingSession_status_idx" ON "ReadingSession"("status");

-- ── 2026-04-09: ReadingRecommendationsLog table ───────────────────────────────

CREATE TABLE IF NOT EXISTS "ReadingRecommendationsLog" (
    "id" TEXT NOT NULL,
    "studentId" TEXT NOT NULL,
    "recommendedBookIds" TEXT[] NOT NULL,
    "adaptiveLexileMin" INTEGER NOT NULL,
    "adaptiveLexileMax" INTEGER NOT NULL,
    "confidenceScore" REAL NOT NULL,
    "recommendationDate" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "gradeLevel" TEXT,
    "interests" TEXT[],
    CONSTRAINT "ReadingRecommendationsLog_pkey" PRIMARY KEY ("id")
);

CREATE INDEX IF NOT EXISTS "ReadingRecommendationsLog_studentId_idx" ON "ReadingRecommendationsLog"("studentId");
CREATE INDEX IF NOT EXISTS "ReadingRecommendationsLog_recommendationDate_idx" ON "ReadingRecommendationsLog"("recommendationDate");
CREATE INDEX IF NOT EXISTS "ReadingRecommendationsLog_adaptiveLexileMin_idx" ON "ReadingRecommendationsLog"("adaptiveLexileMin");
CREATE INDEX IF NOT EXISTS "ReadingRecommendationsLog_adaptiveLexileMax_idx" ON "ReadingRecommendationsLog"("adaptiveLexileMax");

DO $$ BEGIN
  ALTER TABLE "ReadingRecommendationsLog" ADD CONSTRAINT "ReadingRecommendationsLog_studentId_fkey" FOREIGN KEY ("studentId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ── 2026-04-12: CanonicalLesson table ───────────────────────────────────────

CREATE TABLE IF NOT EXISTS "CanonicalLesson" (
    "id" TEXT NOT NULL,
    "topicSlug" TEXT NOT NULL,
    "topic" TEXT NOT NULL,
    "track" "Track" NOT NULL,
    "title" TEXT NOT NULL,
    "blocksJson" JSONB NOT NULL,
    "oasStandards" JSONB NOT NULL DEFAULT '[]',
    "researcherActivated" BOOLEAN NOT NULL DEFAULT false,
    "agentName" TEXT NOT NULL DEFAULT '',
    "generatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT "CanonicalLesson_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "CanonicalLesson_topicSlug_key" ON "CanonicalLesson"("topicSlug");
CREATE INDEX IF NOT EXISTS "CanonicalLesson_track_idx" ON "CanonicalLesson"("track");

-- 2026-04-14: Add human-in-the-loop review columns
ALTER TABLE "CanonicalLesson"
  ADD COLUMN IF NOT EXISTS "pendingApproval"   BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS "needsReviewReason" TEXT;

CREATE INDEX IF NOT EXISTS "CanonicalLesson_pending_idx"
  ON "CanonicalLesson" ("pendingApproval")
  WHERE "pendingApproval" = TRUE;

-- 2026-04-14: Add auditability columns
ALTER TABLE "CanonicalLesson"
  ADD COLUMN IF NOT EXISTS "lastApprovedAt" TIMESTAMP(3),
  ADD COLUMN IF NOT EXISTS "approvedBy"     TEXT;

-- ── 2026-04-14: CanonicalLesson HITL approval columns (already above) ─────────
-- Both ALTER TABLE blocks from 20260414_canonical_approval and
-- 20260414_canonical_auditability are consolidated above.
-- apply_all.sql is fully up to date as of 2026-04-14.

-- ── SpacedRepetitionCard: compound index for ZPD proficiency queries ──────────

CREATE INDEX IF NOT EXISTS "SpacedRepetitionCard_studentId_track_idx"
  ON "SpacedRepetitionCard"("studentId", "track");

-- ── 2026-05-21: Ensure unique CONSTRAINTS exist for ON CONFLICT clauses ────────
-- PostgreSQL ON CONFLICT (col) DO UPDATE requires a constraint, not just an index.

DO $$ BEGIN
  ALTER TABLE "CanonicalLesson"
    ADD CONSTRAINT "CanonicalLesson_topicSlug_key" UNIQUE ("topicSlug");
EXCEPTION WHEN duplicate_table OR duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  ALTER TABLE "TranscriptEntry"
    ADD CONSTRAINT "TranscriptEntry_studentId_lessonId_key" UNIQUE ("studentId", "lessonId");
EXCEPTION WHEN duplicate_table OR duplicate_object THEN NULL; END $$;

-- ── 2026-05-21: Subscription table ──────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS "Subscription" (
  "id"                   TEXT        NOT NULL,
  "userId"               TEXT        NOT NULL,
  "stripeCustomerId"     TEXT,
  "stripeSubscriptionId" TEXT,
  "stripePriceId"        TEXT,
  "tier"                 TEXT        NOT NULL DEFAULT 'FREE',
  "status"               TEXT        NOT NULL DEFAULT 'ACTIVE',
  "currentPeriodEnd"     TIMESTAMPTZ,
  "cancelAtPeriodEnd"    BOOLEAN     NOT NULL DEFAULT false,
  "createdAt"            TIMESTAMPTZ NOT NULL DEFAULT now(),
  "updatedAt"            TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT "Subscription_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "Subscription_userId_key" ON "Subscription"("userId");

-- ── 2026-05-21: Fix User updatedAt default ──────────────────────────────────────

ALTER TABLE "User"
  ALTER COLUMN "updatedAt" SET DEFAULT CURRENT_TIMESTAMP;

-- ── 2026-05-25: Fix hippocampus deduplication key ───────────────────────────────
-- Only runs if the hippocampus_documents table exists (created by SQLAlchemy, not Prisma)

DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'hippocampus_documents') THEN
    DROP INDEX IF EXISTS "hippocampus_document_source_url_track_key";
    DELETE FROM hippocampus_documents
    WHERE id IN (
        SELECT id FROM (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY source_url, chunk
                       ORDER BY created_at ASC
                   ) AS rn
            FROM hippocampus_documents
        ) ranked
        WHERE rn > 1
    );
    CREATE UNIQUE INDEX IF NOT EXISTS "hippocampus_document_source_url_chunk_key"
        ON hippocampus_documents (source_url, md5(chunk));
  END IF;
END $$;

-- ── 2026-05-29: Multi-modal block types + focus gap verb ────────────────────────

ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'SIMULATION';
ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'VIDEO';
ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'TEXT_DEEP';
ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'REAL_WORLD_APP';
ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'CORRECTIVE_OVERLAY';
ALTER TYPE "BlockType" ADD VALUE IF NOT EXISTS 'CONCEPT_MAP';

ALTER TYPE "XAPIVerb" ADD VALUE IF NOT EXISTS 'focus_gap_detected';

-- ── 2026-08-23: Parent privacy audit trail and family-dashboard indexes ───────

CREATE TABLE IF NOT EXISTS student_profiles (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL DEFAULT '',
  email TEXT UNIQUE,
  grade_level TEXT NOT NULL DEFAULT 'K',
  is_homestead BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "ChildPrivacyConsent" (
  "id" TEXT NOT NULL DEFAULT gen_random_uuid()::text,
  "studentId" TEXT NOT NULL,
  "parentId" TEXT,
  "parentEmail" TEXT NOT NULL,
  "method" TEXT NOT NULL,
  "privacyNoticeVersion" TEXT NOT NULL,
  "consentedAt" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  "revokedAt" TIMESTAMPTZ,
  CONSTRAINT "ChildPrivacyConsent_pkey" PRIMARY KEY ("id")
);

CREATE INDEX IF NOT EXISTS "ChildPrivacyConsent_studentId_consentedAt_idx"
  ON "ChildPrivacyConsent"("studentId", "consentedAt" DESC);
CREATE INDEX IF NOT EXISTS "ChildPrivacyConsent_parentId_consentedAt_idx"
  ON "ChildPrivacyConsent"("parentId", "consentedAt" DESC);
ALTER TABLE "User"
  ADD COLUMN IF NOT EXISTS "parentId" TEXT,
  ADD COLUMN IF NOT EXISTS "coppaPendingToken" TEXT,
  ADD COLUMN IF NOT EXISTS "coppaTokenExpiresAt" TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS "User_parentId_role_idx" ON "User"("parentId", role);
CREATE INDEX IF NOT EXISTS "ReadingSession_studentId_status_idx" ON "ReadingSession"("studentId", status);
CREATE INDEX IF NOT EXISTS "User_coppaTokenExpiresAt_pending_idx"
  ON "User"("coppaTokenExpiresAt") WHERE "coppaPendingToken" IS NOT NULL;
CREATE INDEX IF NOT EXISTS "student_journal_student_sealed_idx" ON student_journal(student_id, sealed_at DESC);

ALTER TABLE "ChildPrivacyConsent" ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE "ChildPrivacyConsent" FROM anon, authenticated;
ALTER TABLE student_profiles ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE student_profiles FROM anon, authenticated;

-- ── 2026-09-04: Persistent learner position inside a unit Space ────────────

CREATE TABLE IF NOT EXISTS "SpaceSession" (
  "id" TEXT NOT NULL DEFAULT gen_random_uuid()::text,
  "studentId" TEXT NOT NULL,
  "planItemId" TEXT NOT NULL,
  "experienceId" TEXT NOT NULL,
  "currentBlockIndex" INTEGER NOT NULL DEFAULT 0,
  "completedBlockIds" TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
  "messagesJson" JSONB NOT NULL DEFAULT '[]',
  "status" TEXT NOT NULL DEFAULT 'active',
  "version" INTEGER NOT NULL DEFAULT 0,
  "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  "updatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT "SpaceSession_pkey" PRIMARY KEY ("id")
);
CREATE UNIQUE INDEX IF NOT EXISTS "SpaceSession_studentId_planItemId_key"
  ON "SpaceSession"("studentId", "planItemId");
CREATE INDEX IF NOT EXISTS "SpaceSession_studentId_status_idx"
  ON "SpaceSession"("studentId", "status");

-- ── 2026-08-23: Lock archived adeline-world invite RPC ──────────────────────

DO $$ BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public' AND p.proname = 'redeem_invite_code'
      AND pg_get_function_identity_arguments(p.oid) = 'p_code text, p_email text'
  ) THEN
    REVOKE EXECUTE ON FUNCTION public.redeem_invite_code(TEXT, TEXT) FROM PUBLIC;
    REVOKE EXECUTE ON FUNCTION public.redeem_invite_code(TEXT, TEXT) FROM anon, authenticated;
  END IF;
END $$;

-- 20270102_exact_curriculum_review: no historical row is auto-approved.
ALTER TABLE "CanonicalLesson" ADD COLUMN IF NOT EXISTS "approvedReviewDigest" TEXT;
