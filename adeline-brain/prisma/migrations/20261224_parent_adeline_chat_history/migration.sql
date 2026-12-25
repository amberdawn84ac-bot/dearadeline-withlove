-- Additive private parent conversation history; existing learner records untouched.
CREATE TABLE "parent_adeline_turns" (
    "id" BIGSERIAL PRIMARY KEY,
    "parent_id" TEXT NOT NULL REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE,
    "submission_key" TEXT NOT NULL,
    "question" TEXT NOT NULL,
    "answer" TEXT,
    "created_at" TIMESTAMPTZ(6) NOT NULL DEFAULT NOW(),
    CONSTRAINT "parent_adeline_turns_parent_key" UNIQUE ("parent_id", "submission_key")
);
CREATE INDEX "parent_adeline_turns_parent_id_idx" ON "parent_adeline_turns" ("parent_id", "id" DESC);
-- No browser-readable Supabase policy; access only via authorized backend.
ALTER TABLE "parent_adeline_turns" ENABLE ROW LEVEL SECURITY;
