-- Additive only; do not rewrite subscriptions, grant records or learner identities.
ALTER TABLE "Subscription" ADD COLUMN IF NOT EXISTS "legacyTier" TEXT;
ALTER TABLE "Subscription" ADD COLUMN IF NOT EXISTS "stripeGeneration" BIGINT;
ALTER TABLE "Subscription" ADD COLUMN IF NOT EXISTS "stripeEventCreated" BIGINT;
ALTER TABLE "Subscription" ADD COLUMN IF NOT EXISTS "stripeObservationMs" BIGINT;
ALTER TABLE "Subscription" ADD COLUMN IF NOT EXISTS "stripeEventId" TEXT;

-- Stripe cancellation is terminal for an individual subscription ID. A tombstone
-- must also exist when deletion arrived before creation or after replacement.
CREATE TABLE IF NOT EXISTS "StripeSubscriptionState" (
  "stripeSubscriptionId" TEXT PRIMARY KEY,
  "userId" TEXT,
  "generation" BIGINT,
  "canceled" BOOLEAN NOT NULL DEFAULT FALSE
);
