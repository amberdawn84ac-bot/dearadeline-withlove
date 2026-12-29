-- Restore the versioned asyncpg telemetry storage contract. Existing tables and rows are preserved.
-- Add ComponentInteractionLog table for ML training
CREATE TABLE IF NOT EXISTS "ComponentInteractionLog" (
    "id" TEXT NOT NULL,
    "studentId" TEXT NOT NULL,
    "componentId" TEXT NOT NULL,
    "componentType" TEXT NOT NULL,
    "lessonId" TEXT,
    "aluUnitSlug" TEXT,
    "track" "Track" NOT NULL,
    "interactionType" TEXT NOT NULL,
    "studentModality" TEXT,
    "componentModalities" TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    "difficulty" TEXT NOT NULL DEFAULT 'DEVELOPING',
    "durationSecs" DOUBLE PRECISION,
    "completed" BOOLEAN NOT NULL DEFAULT false,
    "struggleCount" INTEGER NOT NULL DEFAULT 0,
    "hintsUsed" INTEGER NOT NULL DEFAULT 0,
    "masteryBefore" DOUBLE PRECISION,
    "masteryAfter" DOUBLE PRECISION,
    "context" JSONB NOT NULL DEFAULT '{}',
    "timestamp" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "ComponentInteractionLog_pkey" PRIMARY KEY ("id")
);

-- Add indexes for ComponentInteractionLog
CREATE INDEX IF NOT EXISTS "ComponentInteractionLog_studentId_idx" ON "ComponentInteractionLog"("studentId");
CREATE INDEX IF NOT EXISTS "ComponentInteractionLog_componentId_idx" ON "ComponentInteractionLog"("componentId");
CREATE INDEX IF NOT EXISTS "ComponentInteractionLog_track_idx" ON "ComponentInteractionLog"("track");
CREATE INDEX IF NOT EXISTS "ComponentInteractionLog_aluUnitSlug_idx" ON "ComponentInteractionLog"("aluUnitSlug");
CREATE INDEX IF NOT EXISTS "ComponentInteractionLog_timestamp_idx" ON "ComponentInteractionLog"("timestamp");
CREATE INDEX IF NOT EXISTS "ComponentInteractionLog_studentId_componentId_idx" ON "ComponentInteractionLog"("studentId", "componentId");
