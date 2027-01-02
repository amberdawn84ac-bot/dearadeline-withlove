-- A historical pendingApproval=false is not evidence of an exact reviewed revision.
-- Null remains the default; only the authorized compare-and-set path sets this.
ALTER TABLE "CanonicalLesson" ADD COLUMN IF NOT EXISTS "approvedReviewDigest" TEXT;
