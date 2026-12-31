# Launch readiness sprint — December 30, 2026

This document is a release decision register, not a claim that the application is fully ready.
Freeze feature expansion while release blockers are resolved. Never infer educational mastery from
a selected route, an AI-generated lesson, or clicks; only independently reviewed evidence and approved
course credit count. Existing instructional acceptance requirements remain in
[INSTRUCTIONAL_ACCEPTANCE_RUNBOOK.md](INSTRUCTIONAL_ACCEPTANCE_RUNBOOK.md).

## Evidence and next gates

| Gate | Observed evidence | Exit condition |
| --- | --- | --- |
| Student discovery and route | Production synthetic grade 6 account: Energy returned 31 investigations in eight sections; choosing Electricity selected three investigations and included five suggested foundations; eight-step route persisted after reload. | Repeat isolated browser workflow on the current commit, including protected account access, stale-write rejection and no credit changes. |
| Curriculum matching | Production generated a grade 6 guide but returned no confident match. This is not credit-bearing evidence. This sprint changes the UI to require explicit review even when no match is found and invalidate prior alignment when a different target is selected. | Confirm matched and unmatched decisions, retry, real catalog IDs, correct grades, prerequisite gap/readiness, independent assessment and reteaching in production-like acceptance. Do not force false matches. |
| Lesson generation and recovery | Production produced a six-scene classroom blueprint for the synthetic investigation. Initial quality review exhausted its repair passes and withheld the draft; Resume preparing recovered and opened the six-scene lesson. Provider logs showed schema negotiation and a rejected no-op scene repair. Quality gates were not weakened. | Generate and complete lessons, recover interrupted scene generation, verify source quality, save evidence, and inspect review result before awarding credit. |
| Build and infrastructure | Previous journey commit deployed on Vercel and Railway. Actions were queued when inspected. | CI, curriculum progressions, learning regression, browser acceptance and service/deployment checks succeed on the release SHA; inspect live health and check migration/backward compatibility. |
| Family and community | Family journey copy and privacy contracts exist; production end-to-end parent/child assignment and invitations are not established by this sprint. | Synthetic parent plus two children: assign, accept/reopen, preserve different grade and work, reject unrelated access, review and moderation; verify invitation and account recovery. |
| Curriculum coverage | Ten tracks and existing progression catalog; map outline is not proof of coverage. | Audit actual standards/prerequisite coverage and graduation/credit requirements; test representative levels, all ten tracks, family investigations and a revised personalized route. Record known missing concepts. |
| AI quality, reliability and cost | Unmatched alignment observed legitimately; no live instructional calibration results claimed. | Enable authorized live acceptance credentials in CI without committing them; exercise both providers, malformed response, quota outage, retry, and cost ceilings; human review of instructional outputs and independent evidence. |
| Portfolio, transcript and course credit | A deliberately non-mastery synthetic response (explicitly no experiment performed) was saved for review, then shown in the portfolio as Saved · no target linked. The synthetic account displayed 0.0 credits. No real student work was submitted. | Verify evidence lifecycle, feedback, resubmission, review, duplicate prevention and transcript records; verify no credits from route selection alone. |
| Public commercial release | Not certified. | Test billing in sandbox, subscription/account lifecycle, support, child privacy controls, accessibility, backups/restoration, monitoring, security and rollback. Obtain appropriate policy/compliance review. |

## Release process

1. Commit reproducible fixes and isolated acceptance tests; inspect the actual release SHA and its CI results.
2. Verify Vercel and Railway both serve the intended deploy and run synthetic acceptance in production, with
   no interaction with actual learners or real financial charges. Capture only non-sensitive results.
3. Record actual pass/fail/blocked outcomes. A queued job, deployed service, or provider response alone is not a pass.
4. Complete human instructional calibration and family pilot with consent before making instructional claims.
5. Open public launch only after the gates are met; otherwise restrict to a controlled pilot. Rollback if
   account isolation, data integrity, credit integrity or critical availability is compromised; retain
   existing work and use known-good deployments rather than destructive database rollback.

Automated tests in this sprint intentionally avoid spending provider credits and do not establish live
instructional quality. See `scripts/browser-acceptance.py` for isolated Chromium acceptance.

### Follow-up after live recovery

A failed quality review now has a distinct learner-facing message rather than an ambiguous generation error; the same retry and fail-closed behavior is preserved. This does not resolve the underlying variability of AI-generated instruction. Repeated first-attempt acceptance, verified alignment and a complete credit-bearing evidence loop remain release gates.


## Release checkpoint (2026-12-30, main a0cfb022)

The previously inspected release commit `a0cfb022d921ea9db4f500056ca6e33a660ae2cc` had all four blocking workflows succeed (CI, Browser acceptance, Learning loop regression, Verified curriculum progressions) and Vercel READY and Railway SUCCESS for the same SHA. The live parent dashboard displayed current family investigation, weekly teaching controls, and individual learner records. These are software results, not evidence of authentic learning. The generated arbitrary-topic journey repair was tested with synthetic responses in CI, but repeatability with live paid providers is not established.

The new browser acceptance extends the deployed-style test to a disposable parent household with two different grades and the deterministic four-day Energy teaching pack. It uses a locally signed test parent JWT verified by Brain and the real Next session endpoint; external Supabase login is **not** covered by this fixture. The tests require private parent answer keys, grade-specific copies, sibling and outsider privacy, persistence across refresh, idempotent assignment, and unchanged academic credit. The new commit's checks must pass before counting these as verified.

The CI service-backed family tests also exercise four-day work/assessment/reteaching and study invitations/moderation with deterministic or mocked authoring/assessment. They establish the application contracts, not AI assessment accuracy. Isolated database backup/restore is exercised in CI; production restore rehearsal, billing sandbox, account recovery and external parental-consent delivery remain distinct checks.

### Go/no-go checklist

- [ ] Exact candidate SHA: all four automated workflows green; same SHA live on both services.
- [ ] Browser household weekly preparation and grade assignment pass on that exact SHA.
- [ ] Run the live paid instructional acceptance on all ten tracks with separately budgeted credentials; review actual outputs per runbook. Do not use production DB credentials.
- [ ] Repeat a complete arbitrary-topic student journey with independent assessment, reteaching and credit approval, using ONLY a disposable or explicitly consented household. Check actual rubric results; a saved draft is not mastery.
- [ ] Verify parent signup/sign-in/recovery, parental consent delivery and invite moderation on live test accounts.
- [ ] Sandbox commercial billing, cancellation and renewal; confirm no real payment or production financial mutations.
- [ ] Complete accessibility, privacy, curriculum coverage, incident response and production backup/restore review.
- [ ] Owner reviews release scope and approves launch; authentic educational validation remains a separate ongoing gate.

No checkbox is automatically marked complete by committing this plan. Record each gate against the candidate SHA and the actual evidence.

### Billing safety checkpoint

The original billing interface trusted a caller's account ID and the Brain subscription mutation routes accepted ordinary account authorization. The hardened boundary verifies the active parent session and exact ownership, restricts billing state changes to a dedicated authenticated Stripe relay, checks accepted plans, and returns a retryable failure instead of acknowledging an unsuccessful database write. New paid checkout is deliberately disabled until sandbox validation; existing subscriber portal access is separately authorized. Configure a random, dedicated `STRIPE_BRAIN_SYNC_SECRET` on the Vercel and Railway production services, never in source. Only after successful sandbox checkout, renewal, cancellation, entitlement inheritance and duplicate-event tests should the owner enable `BILLING_CHECKOUT_ENABLED` and `NEXT_PUBLIC_BILLING_CHECKOUT_ENABLED`. No real financial transaction was created in this sprint.

The first household browser run exposed an event-loop issue in test fixture creation; the subsequent implementation moves seeding to a dedicated thread. A separate draft retry test exposed a possible first-paint edit race; initial classroom state no longer resets during the mount effect. Neither fix is accepted until the actual workflows pass.


### Coordinated developer checkpoint (December 30, 2026)

Current verified baseline `9603fb103a9c921b9dd86545f872d083e70fe8fb`: CI 52891784525, Browser acceptance 52891784490, Learning loop regression 52891784568 and Verified curriculum progressions 52891784504 all completed successfully. Vercel production READY (`dpl_BsddoR29bbjjsgc4KCWEDvp6bRTa`) and Railway SUCCESS (`3e7f71de-3b58-4801-b313-adc2cb8a30d2`) both match that commit. The same-grade sibling regression, explicit parental approval and atomic token consumption, and isolated source-provenance acceptance tests are included. The source-provenance scenario remains unexecuted with a paid provider; the public commercial release remains blocked.

The earlier December 24 isolated live learning-to-mastery acceptance on `551d17c` remains valid historical evidence of one synthetic case (issue #129), not evidence that all current tracks or authentic learning outcomes are validated. Repeat against the release candidate.

Workstream admission follows root AGENTS.md. Preserve previous contracts and only record exact-candidate results after the tests/deploys actually complete. Open gates include trusted enrollment token issuance/delivery and recovery, all-ten-track actual instructional review, general-topic matched/unmatched journey acceptance, full current live assessment/reteaching/credit loop, payment sandbox, curriculum coverage, accessibility, production backup rehearsal and monitoring. No actual learner records or payments are to be used as test fixtures.

### Curriculum checkpoint (December 30, 2026)

Candidate `0de11b02719945551d348109c48bc71697d2f6da` passed CI (52901307664), Browser acceptance (52901307632), Learning loop regression (52901307671) and Verified curriculum progressions (52901307611). Vercel READY and Railway SUCCESS (c7f6163d-3a79-473f-ba1a-84b3ff17e628) matched the same commit. The reviewed seed includes 2,861 unique source-anchored IDs spanning all ten tracks in aggregate, not proof of production database coverage or complete teaching materials. The curriculum audit now distinguishes presence, assignability, metadata and allocations. Actual lesson review, graduation equivalency and authentic learning are separately unevaluated.

An optional isolated one-shot instructional runner and instructions are added for a future explicitly authorized test. Static review and three offline refusal cases passed; container build and paid output have not been evaluated. No provider calls or learner-data changes were made in these checks.
