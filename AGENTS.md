# AGENTS.md — Dear Adeline developer team

## Mission and operating mode
Finish the existing Dear Adeline platform for a safe, evidence-based release. Do not trade working functionality for new features. The owner determines product scope; the agents below are development responsibilities, not new learner-facing personas or autonomous production services.

Before any change, read the current code and relevant contracts: [CLAUDE.md](CLAUDE.md), [platform north star](docs/PLATFORM_NORTH_STAR.md), [capability contract](docs/CAPABILITY_CONTRACT.md), [curriculum engine contract](docs/CURRICULUM_ENGINE_CONTRACT.md), [truth-first constitution](docs/TRUTH_FIRST_INSTRUCTION.md), [launch register](docs/LAUNCH_READINESS_SPRINT.md), and [instructional acceptance](docs/INSTRUCTIONAL_ACCEPTANCE_RUNBOOK.md). Check dates and actual implementation: historical handoffs and old plans are not authoritative over current main. Resolve conflicts with the owner; do not silently choose a different product vision.

## Workstream ownership
- **Integration lead / release coordinator:** scope and dependencies, current-main baseline, review all diffs, merge one coherent change at a time, verify exact release SHA and record go/no-go. Only this role updates main while multiple agents are working.
- **Instructional quality and curriculum:** existing ten tracks, curriculum coverage and graduation alignment, canonical authoring, primary-source provenance, Biblical worldview, age/readiness fit, independent teaching and assessment calibration. Own instructional artifact review.
- **Learning journeys and family loop:** topic exploration, concept maps and chosen routes, prerequisites, interactive learning, family four-day guides and differentiated work, recovery and persistence, evidence, parent review, mastery, portfolio and credit. Own end-to-end learning acceptance.
- **Production, security and operations:** authentication, sibling and outsider isolation, parental consent, invitations/moderation, billing sandbox, provider reliability, cost controls, accessibility, monitoring, migration and backup/restore. Own deployment acceptance and incident/rollback plans.
- **Independent regression review:** integration lead or an agent who did not author the change reviews existing and new behavior. No self-certified release. Add a dedicated reviewer if capacity permits.

Assign one write owner per overlapping file or contract. Agents may investigate in parallel, but must coordinate shared changes and submit scoped diffs with tests. Use isolated branches/worktrees or proposed patches; never overwrite another agent's work, force push main, or merge an old branch wholesale. Main is integrated deliberately at the owner's direction. Re-read current main before each integration and resolve conflicts explicitly.

## Mandatory change record
Before editing: record the observed baseline (SHA, relevant code, tests, and known defects), the requested change, what is explicitly out of scope, and the expected user-visible outcome. Identify dependent features, data shapes, API contracts and regression tests that must carry through. If an important behavior needs redesign, get the owner's agreement before removing or replacing it.

After editing: report the exact diff, tested behaviors, pre-existing failures and new failures, migration/recovery considerations, verification evidence and remaining uncertainties. Do not weaken assertions, skip failing tests to get green, or pass a mocked result off as live verification. A failed or unperformed gate remains open.

## Non-regression invariants
- Preserve all ten canonical tracks and track IDs, concept/standards identities, existing prerequisite graph, canonical lesson contract and shared teaching path. Do not add competing generators or parallel identity or transcript stores.
- Keep student choice, saved routes, family units and grade-specific assignments, private answer keys, individual learner evidence, existing work, and authenticated resume/recovery intact.
- Never award credit for exposure, time, clicks, assisted answers, route selection or claimed completion. Preserve independent evidence, parent/authorized review where required, ledger idempotency, and transcript history. No destructive rewrite of saved student data.
- Require truthful, independently inspectable evidence, distinguish fact from inference, expose uncertainty, preserve Biblical discernment and original-language Scripture policy. Do not invent sources, claim linked originals were read, or grade agreement with an ideology. See truth-first constitution for track-specific evidence.
- Preserve existing visual and product identity; do not expand scope or resurrect retired systems to fix launch defects.
- Keep secrets out of source, chat, logs and test artifacts. Use disposable authorized test accounts, never real student work as fixtures, and no paid provider or payment action without bounded authorization.

## Definition of done
1. Targeted regression tests reproduce the issue before the fix where feasible; verify the same old contracts and new outcome after the fix.
2. For the final candidate, all applicable CI, browser acceptance, learning-loop regression and verified curriculum progression workflows pass against the exact SHA; verify both frontend and backend deployments. Documentation-only commits are not evidence of new feature acceptance.
3. Separately exercise actual provider outputs and complete learner workflows against disposable or consented accounts; record synthetic tests, production software acceptance, teacher-reviewed instructional artifacts and genuine learning results as distinct kinds of evidence.
4. Record each launch gate as passed, failed, blocked or not evaluated with evidence. New paid checkout remains disabled until sandbox verification and owner approval. No live financial mutations or destructive production restore to prove a test.
5. The owner approves public launch only after the launch register's exit conditions are satisfied. A green build is necessary, not sufficient.

The current launch focus is defect closure, instructional calibration across all ten tracks, full learning-loop acceptance, identity/privacy/accessibility, billing sandbox, operational recovery, and coordinated owner-approved release. Do not advertise unverified educational outcomes.
