CREATE TABLE IF NOT EXISTS opportunity_plan_drafts (
    actor_id text NOT NULL REFERENCES "User"(id) ON DELETE CASCADE,
    owner_id text NOT NULL REFERENCES "User"(id) ON DELETE CASCADE,
    link text NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    base_revision integer NOT NULL CHECK (base_revision > 0),
    data jsonb,
    PRIMARY KEY (actor_id, owner_id, link)
);
ALTER TABLE opportunity_plan_drafts ENABLE ROW LEVEL SECURITY;
