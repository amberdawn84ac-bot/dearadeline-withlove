-- Add recoverable turns without modifying existing conversation records.
-- This legacy table may not yet exist on a fresh installation.
CREATE TABLE IF NOT EXISTS conversation_messages (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR NOT NULL,
    session_id VARCHAR,
    role VARCHAR NOT NULL,
    content TEXT NOT NULL,
    zpd_zone VARCHAR,
    mastery_band VARCHAR,
    lesson_id VARCHAR,
    track VARCHAR,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_conversation_messages_student_id ON conversation_messages(student_id);
CREATE INDEX IF NOT EXISTS ix_conversation_messages_session_id ON conversation_messages(session_id);
CREATE INDEX IF NOT EXISTS ix_conversation_messages_created_at ON conversation_messages(created_at);
CREATE INDEX IF NOT EXISTS conversation_messages_student_created_idx
    ON conversation_messages(student_id, created_at DESC);
ALTER TABLE conversation_messages
    ADD COLUMN IF NOT EXISTS submission_key TEXT,
    ADD COLUMN IF NOT EXISTS turn_request JSONB,
    ADD COLUMN IF NOT EXISTS turn_lease TEXT,
    ADD COLUMN IF NOT EXISTS turn_lease_until TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS display_segments JSONB;
CREATE UNIQUE INDEX IF NOT EXISTS conversation_messages_submission_role_idx
    ON conversation_messages(student_id, submission_key, role)
    WHERE submission_key IS NOT NULL;
