# Commercial and consent acceptance (release gate, not a certification)

## Scope and non-regression boundary

Baseline inspected on December 31, 2026: main `c2ce1886fcdc1e4597336b7dbbe14502b45a32e4`.
Existing account-bound billing authorization, signed webhook, isolated billing relay,
explicit guardian approval, pending enrollment, saved guardian contact, new-checkout
lock, student identity, legacy invite grants, learning artifacts and transcript history
must remain intact. This checkpoint adds offline webhook regression coverage and
records open acceptance requirements; it does not alter payment semantics, turn on
checkout, send mail, or change learner records.

## Auth and parental consent

Provider configuration inspection found a production consent relay variable in both
Vercel and Railway, and a sensitive `RESEND_API_KEY` variable in Vercel. These are
name/target metadata only, not verification of credential validity, matching values,
verified sender, actual delivery, account ownership, or regulatory consent sufficiency.
The current email helper submits to Resend as `no-reply@dearadeline.co`; a successful
API response is evidence of provider acceptance of a request, not mailbox delivery.
The current browser recovery endpoint deliberately gives a uniform acknowledgment,
which is not evidence of actual delivery. Guardian attestation is not independent
verification that a person has authority to consent.

Use a separately authorized disposable household and an owned test mailbox. Verify
actual delivery (including sender/link, expiry and privacy notice), refusal to activate
on a GET/prefetch, explicit guardian approval, single-use and expired-token behavior,
pending learner refusal on all learning/session entry points, and safe recovery after
failed delivery or expired link. Exercise PIN recovery, the authenticated legacy path,
and a previously linked guardian reapproval without overwriting saved records or
creating duplicate learning identity. Confirm a second learner and unrelated account
cannot claim or view the first learner's approval/work. Separately verify external
parent signup/sign-in/password recovery and appropriate privacy/legal review.
Do not paste verification links, bearer tokens, full contact addresses, or child data
into a report. Record message receipt time and sanitized provider state; never use
unrelated recipients or real children's records for an automated test.

## Billing: stay closed until isolated sandbox acceptance

Read-only configuration inspection found Stripe credential, webhook and price variable
names on Vercel production, but not `STRIPE_BRAIN_SYNC_SECRET` in either production
service nor `BILLING_CHECKOUT_ENABLED` or `NEXT_PUBLIC_BILLING_CHECKOUT_ENABLED`
in Vercel. The code requires the server enable flag, webhook secret, and dedicated
relay secret before creating a checkout. Keep checkout closed. Key/price names do not
establish Stripe mode or consistency. Do not inspect, copy or reuse production secrets
for a sandbox exercise. No real charges or live financial mutations are required.

Existing deterministic helpers cover wrong role/account and rejected service relay;
the route regression tests exercise actual local signature verification and simulated
provider and relay responses. Repeated current-state relay payloads do not prove
transactional idempotency or correct concurrency at the persistence boundary.
Open issues to resolve before paid enrollment:

- `app/api/subscriptions.py` reads the direct `Subscription` row by user ID;
  `get_user_tier` has no observed callers in the inspected source search.
  `TIER_LIMITS` in `adeline-ui/src/lib/stripe.ts` is configured and tested as data,
  not proof of server-side enforcement. Do not infer Family or Co-op child
  inheritance, child-count limits, actual access control, or revocation from
  checkout or pricing alone. Preserve intentional historical STUDENT grants
  from `20260523_backfill_student_subscriptions` and invite-code onboarding;
  none should be downgraded simply because payment is enabled. Establish an
  explicit, owner-approved entitlement policy before changing these contracts.
- Webhook create/update retrieve current state, and deletion matches subscription
  ID. However, `upsert_subscription` overwrites by user ID with no event order or
  generation check. A delayed callback that retrieves state before a replacement
  or cancellation may write after that newer event. Also confirm trial end,
  renewal, payment failure and recovery behavior. Test duplicate, reverse-order,
  delayed and concurrent events in an isolated database; prove a removed/canceled
  subscription cannot overwrite a replacement. Do not enable checkout on route
  tests alone.
- Use explicitly authorized Stripe test-mode credentials and webhook secret,
  test price IDs for the intended plans, a separate Brain/database and isolated
  Vercel test deployment with only a sandbox return URL and dedicated sandbox
  relay secret. Verify mode without disclosing secrets. No shared/live account,
  financial or database mutation. Do not open production checkout for the test.
- Verify unsigned, malformed, wrong-mode and replayed events; valid checkout,
  current-state synchronization, renewals/trial lifecycle, cancellation, portal,
  retries, duplicate prevention, accurate account ownership, child entitlements,
  and unchanged prior learner artifacts/credits when an entitlement changes.
  Test cancellation and renewal via authorized sandbox facilities without using
  real payment details. Keep test and production webhooks isolated.
- Record exact commit, environment, masked test object references, state transitions,
  expected vs actual entitlements, proof of no real charge, cleanup and rollback
  plan. Only then ask the owner for an explicit production release decision and,
  separately, authorization for a dedicated production billing relay secret.

No production backup restore is implied by a Railway app deployment or this audit.
CI tests isolated recovery; production backup availability and a separately isolated
rehearsal remain a distinct gate in `DATABASE_MIGRATION_RECOVERY.md`.
