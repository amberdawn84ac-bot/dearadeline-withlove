-- Candidate only: apply to an isolated staging copy before production.
-- Never delete old teaching/evidence. Old approvals have no reviewed snapshot
-- and therefore cannot establish authorization under this new contract.
-- No pgcrypto dependency. SHA-256 is built in on supported PostgreSQL versions.

ALTER TABLE "CanonicalLesson"
 ADD COLUMN "activeReviewId" TEXT,
 ADD COLUMN "reviewEpoch" BIGINT NOT NULL DEFAULT 0 CHECK ("reviewEpoch">=0);
ALTER TABLE "CanonicalLesson" ALTER COLUMN "pendingApproval" SET DEFAULT TRUE;

CREATE TABLE "CanonicalPublicationReview" (
  id TEXT PRIMARY KEY,
  "canonicalId" TEXT NOT NULL REFERENCES "CanonicalLesson"(id) ON DELETE RESTRICT,
  digest TEXT NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
  snapshot JSONB NOT NULL,
  epoch BIGINT NOT NULL CHECK (epoch>=0),
  "reviewedBy" TEXT NOT NULL CHECK (length("reviewedBy") > 0),
  "reviewNote" TEXT NOT NULL CHECK (length(btrim("reviewNote")) >= 20 AND length("reviewNote") <= 2000),
  "independentReview" BOOLEAN NOT NULL CHECK ("independentReview"),
  "reviewedAt" TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX "CanonicalPublicationReview_canonical_idx" ON "CanonicalPublicationReview"("canonicalId");
ALTER TABLE "CanonicalLesson" ADD CONSTRAINT "CanonicalLesson_activeReview_fkey"
 FOREIGN KEY ("activeReviewId") REFERENCES "CanonicalPublicationReview"(id) ON DELETE RESTRICT;

-- Explicit snapshot projection: all content/identity fields currently used
-- by canonical rendering, routing, source binding and evaluation. Workflow
-- state/timestamps excluded except the revocation epoch. New content fields must extend this projection.
CREATE FUNCTION canonical_review_snapshot(c "CanonicalLesson") RETURNS JSONB
 LANGUAGE SQL STABLE SET search_path = pg_catalog, public AS $$
 SELECT jsonb_build_object(
  'id', c.id, 'topic_slug', c."topicSlug", 'topic', c.topic, 'track', c.track,
  'title', c.title, 'blocks', c."blocksJson", 'oas_standards', c."oasStandards",
  'researcher_activated', c."researcherActivated", 'agent_name', c."agentName",
  'content_revision', c."contentRevision", 'contract_version', c."contractVersion",
  'stages', c."stagesJson", 'skill_opportunities', c."skillOpportunitiesJson",
  'shared_facts', c."sharedFactsJson", 'shared_sources', c."sharedSourcesJson",
  'real_world_contract', c."realWorldContractJson", 'review_epoch', c."reviewEpoch"
 );
$$;

CREATE FUNCTION canonical_review_digest(snapshot JSONB) RETURNS TEXT
 LANGUAGE SQL IMMUTABLE STRICT SET search_path = pg_catalog AS $$
 SELECT encode(sha256(convert_to(snapshot::text,'UTF8')),'hex');
$$;

CREATE FUNCTION canonical_publication_append_only() RETURNS trigger
 LANGUAGE plpgsql SET search_path = pg_catalog AS $$
 BEGIN
   RAISE EXCEPTION 'Publication review records are append-only';
 END;
$$;
CREATE TRIGGER canonical_publication_review_append_only
 BEFORE UPDATE OR DELETE ON "CanonicalPublicationReview"
 FOR EACH ROW EXECUTE FUNCTION canonical_publication_append_only();

-- Require exact approved snapshot at database state transition. Insertion or
-- material content change makes a draft regardless of the caller's flag.
-- Reapproval after archive must be a new event; a previously used pointer
-- cannot be reused after archive/content change advances the review epoch.
CREATE FUNCTION canonical_publication_fence() RETURNS trigger
 LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
 DECLARE reviewed "CanonicalPublicationReview"%ROWTYPE;
 BEGIN
   IF TG_OP = 'INSERT' THEN
     NEW."pendingApproval" := TRUE;
     NEW."reviewEpoch" := 0;
     NEW."activeReviewId" := NULL;
     NEW."approvedBy" := NULL;
     NEW."lastApprovedAt" := NULL;
     RETURN NEW;
   END IF;
   NEW."reviewEpoch" := OLD."reviewEpoch";
   IF canonical_review_snapshot(OLD) IS DISTINCT FROM canonical_review_snapshot(NEW) THEN
     NEW."reviewEpoch" := OLD."reviewEpoch" + 1;
     NEW."pendingApproval" := TRUE;
     NEW."activeReviewId" := NULL;
     NEW."approvedBy" := NULL;
     NEW."lastApprovedAt" := NULL;
     RETURN NEW;
   END IF;
   IF NEW."pendingApproval" IS DISTINCT FROM FALSE THEN
     IF OLD."pendingApproval" IS FALSE OR OLD."activeReviewId" IS NOT NULL THEN
       NEW."reviewEpoch" := OLD."reviewEpoch" + 1;
     END IF;
     NEW."activeReviewId" := NULL;
     NEW."approvedBy" := NULL;
     NEW."lastApprovedAt" := NULL;
     RETURN NEW;
   END IF;
   SELECT * INTO reviewed FROM "CanonicalPublicationReview" WHERE id=NEW."activeReviewId";
   IF NOT FOUND OR reviewed."canonicalId" IS DISTINCT FROM NEW.id
      OR reviewed.snapshot IS DISTINCT FROM canonical_review_snapshot(NEW)
      OR reviewed.digest IS DISTINCT FROM canonical_review_digest(reviewed.snapshot)
      OR reviewed.epoch IS DISTINCT FROM NEW."reviewEpoch" THEN
     RAISE EXCEPTION 'Exact current publication review required';
   END IF;
   NEW."approvedBy" := reviewed."reviewedBy";
   NEW."lastApprovedAt" := reviewed."reviewedAt" AT TIME ZONE 'UTC';
   RETURN NEW;
 END;
$$;
CREATE TRIGGER canonical_publication_fence_trigger
 BEFORE INSERT OR UPDATE ON "CanonicalLesson"
 FOR EACH ROW EXECUTE FUNCTION canonical_publication_fence();

-- All reads validate live content against the immutable active review; an
-- obsolete cache/digest cannot authorize content. This is a read predicate.
CREATE FUNCTION canonical_review_is_active(c "CanonicalLesson") RETURNS BOOLEAN
 LANGUAGE SQL STABLE SET search_path = pg_catalog, public AS $$
 SELECT c."pendingApproval" IS FALSE AND EXISTS(
   SELECT 1 FROM "CanonicalPublicationReview" r
   WHERE r.id=c."activeReviewId" AND r."canonicalId"=c.id AND r.epoch=c."reviewEpoch"
     AND r.snapshot=canonical_review_snapshot(c)
     AND r.digest=canonical_review_digest(r.snapshot)
 );
$$;

-- Quarantine legacy approval state. Do not change authored content, IDs,
-- learner copies, evidence attempts, reviews, or transcript entries.
UPDATE "CanonicalLesson" SET "pendingApproval"=TRUE,
 "activeReviewId"=NULL;

-- Supabase/browser roles must neither inspect private review keys nor issue
-- approval rows. The backend service role needs controlled DB access.
ALTER TABLE "CanonicalPublicationReview" ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE "CanonicalPublicationReview" FROM PUBLIC;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN
    EXECUTE 'REVOKE ALL ON TABLE "CanonicalPublicationReview" FROM anon';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN
    EXECUTE 'REVOKE ALL ON TABLE "CanonicalPublicationReview" FROM authenticated';
  END IF;
END;
$$;
