# Engineering quality remediation
Baseline: main e7bbd0553eca8812d95809d3214faffb6f6c2f55 (Release 5).
Do not confuse a passing PR, successful deployment, deterministic service-backed test,
and observed real learning. The capability contract remains the release truth boundary.

## Priority and acceptance
| Priority | Work | Acceptance |
|---|---|---|
| P0 | Recover ignored authentic identity-to-record tests (projects, reviews, bookshelf, conversation) | Real signed test identities; negative access cases; PostgreSQL persistence; no implicit mastery or credit; no external API calls. |
| P0 | Fix legacy review route | Correct SM-2 argument names, native UTC timestamps, validated track/rating, student-only writes; parent can read owned cards; DB errors are not reported as an empty queue. |
| P0 | Project submission identity | Durable student role, match route/body and token/body; portfolio survives repeat call without awarding credit. |
| P1 | Restore remaining source and retrieval tests | Actual parser, source-type, duplicate-detection and Witness rules; network failures mocked at the provider boundary; no blanket ignores. |
| P1 | Improve CI honesty | Inventory intentional live/slow skips separately, make restored tests blocking. Add production build checks and browser acceptance with isolated fixtures where credentials/dependencies allow. |
| P1 | Capability contract reconciliation | Link each tested journey to concrete test paths; retain partial/unverified labels for missing pieces and live validation. |
| P2 | Separate oversized API/data/logic modules | First move static project catalog without changing entries. Extract independently tested concerns from learning plan, classrooms and renderer in incremental PRs; no wholesale rewrite. |
| P2 | Static analysis | Stable correctness gates first; add TS lint via compatible package/lockfile and baseline before expanding Ruff style. Expand rules only when fixes are reviewed and full checks pass. |
| P2 | Provider, storage and recovery observability | Exercise real adapters in sandbox; enforce fail-closed authorization, provenance and credit invariants; report dependency availability separately from empty data. |
| P3 | Learning quality | Run opt-in live track authoring and consented independent student transfer and delayed review. No claim of validated gold-standard teaching until evidence exists. |

## Baseline caveats
- Release 5 had 1069 passing backend tests, 21 skips (10 opt-in live authoring) and
  one explicitly deselected ZPD case. Whole ignored files were not counted.
- The CI database is real and migrated; global `conftest.py` replaces pgvector and
  Redis clients for ordinary tests. The family journey tests deliberately rebind
  selected modules to a disposable real Redis. This is not proof every adapter is
  integrated.
- Some Aug 2026 notes are stale: the Hippocampus client still uses SQLAlchemy;
  its dedup key is the source URL plus chunk, not source URL plus track.
- The legacy SM-2 card endpoint is distinct from the newer evidence-owned classroom
  review queue. Rating a card should never independently convey mastery or credit.
- The old product audit is historical; findings must be rechecked rather than
  repeated as current bugs.

## First remediation release (PR #174)
All seven checks green; 1104 backend tests passed, 21 skipped, no deselection.
Projects, reviews, bookshelf, conversation and ZPD tests restored. The static project
catalog was extracted without changing the entries. Project and review checks use
real disposable PostgreSQL and signed synthetic learner/parent identities.

## Source/retrieval remediation (second PR)
- test_hippocampus_source_type.py and test_pgvector_duplicate_detection.py:
  replace source-string and global-module mocking with live disposable DB behavior.
- test_justice_parser.py: repair short section/metadata preservation and page markers.
- test_search_witnesses_deep_web.py and test_witness_declassified_integration.py:
  update provider seams, track-aware thresholds and provenance tests; avoid vacuous assertions.
- tests/services/test_sefaria.py: isolate HTTP, verify actual version/fallback and
  preservation of all verses and plain text (not just first verse).

All restorations must pass the entire existing suite, not just selective local tests.
Production signed-in walkthrough and paid AI validation are still separate release gates.

The second PR restores the parser, Sefaria and Witness suites in normal CI and
runs the two real pgvector/SQLAlchemy tests separately with `--noconftest` so their
module is not replaced by the general mocks. This yields zero historically
excluded files across the two blocking invocations; live/slow skips remain intentional.
The advisory lock coordinates upserts through the app client (it does not impose
a new DB constraint on independent writers). The same URL and exact chunk may
legitimately be indexed for more than one track. Existing rows are not rewritten.
Relevance scores are retrieval gates, not evidence that a claim is true, and an
archive search snippet is not an inspected primary-source document.

## Second remediation release (PR #175)
All seven checks green: 1128 ordinary backend tests plus 3 real pgvector tests,
21 skipped, no historical exclusion or deselection left unexercised.

## Maintainability and lint release
- Move static planner track labels, interest map and grade-band starter content
  to a data-only module, preserving existing imports and values.
- Restore working frontend lint scripts for core/UI and run a narrow TS AST
  correctness gate (debugger and unconditional TS suppressions) using the pinned
  TypeScript dependency; it is not ESLint or a comprehensive React ruleset.
- Expand Ruff with a small set of correctness-oriented Bugbear rules; avoid
  mass formatting changes. Vercel deployment remains the real frontend build
  check; independent CI build with offline font assets and production-like
  configuration remains a separate infrastructure task.
- Keep project response types honest: starting a project is authorization, not
  durable completion; a blank reflection is not evidence.
- Further refactors remain: classrooms orchestration and renderer component
  decomposition, learning plan service/model extraction, typed frontend adapter
  contracts, comprehensive React linting and coverage thresholds. These are
  incremental work, not a reason to rewrite a stable production engine.

## Follow-through after PR #176: release sequence and definition of done
1. **Measure, then enforce:** real branch and statement coverage in backend, line/
   branch/function coverage of active core/UI (including previously unimported
   files); artifact reports on every PR. Capture initial observed numbers before
   choosing explicit non-regression floors. Test counts are not coverage.
2. **Full frontend lint rules:** a dedicated locked toolchain (ESLint recommended,
   TS replacement rules, React, Hooks, accessibility) with a per-file/rule existing
   findings ledger. No new violations; repair the highest-risk findings before
   ratcheting the baseline. No global suppression in source comments.
3. **Decompose independently testable concerns:** extract pure classroom
   request/model/review services and rendering helpers without changing route
   contracts; move planning/persistence in incremental reviewed slices. Preserve
   evidence ownership, idempotence and 10-track contract. Do not rewrite the engine.
4. **Acceptance and build:** add real isolated browser journeys with deterministic
   provider boundaries, exported reports and explicit authorization negatives.
   Verify production deployment commits on Vercel and Railway and the public
   surface. Signed-in live validation uses an authorized disposable household,
   not actual children's records. Production auth must never be bypassed for tests.
5. **Instructional effectiveness:** run the bounded paid corpus using authorized
   provider configuration; review actual output against a structured rubric.
   Collect consented independent baseline, fresh transfer and delayed retention
   evidence to establish learning outcomes (not simulated results). See the
   instructional acceptance runbook.

Each PR is merged only after all existing and new blocking gates pass. Track
measured progress and open blockers explicitly rather than labeling a feature
gold-standard before its acceptance evidence exists.

### Measured starting point: CI bootstrap, PR #177
The initial real migrated-database run measured backend **65.01% statements**,
**54.20% branches** (combined coverage 62.67%), 1128 ordinary tests plus three
isolated pgvector tests. Core had 60.00% lines / 7.69% branches; UI had 33.50%
lines / 30.26% branches, with 353 tests passing. Initial ESLint reported 344
findings over 299 source files. These are not gold-standard numbers.
The permanent CI enforces actual counts (not rounded report displays), archives
reports, and refuses known instrumentation failures. The UI initial report
excluded Stripe due to an instrumentation warning; a test-only server marker
and Stripe configuration test ensure that source is included without calling
Stripe. The sole rules-of-hooks violation was in DynamicComponent, where
returning for an unknown registered type changed hook order; remove redundant
mirrored props and use current props directly. No credentials or real billing
calls are used. New floors are intentionally non-regression floors, not targets
for launch quality; raise them with additional critical-path tests.

## Measured-gate release (PR #177)
All seven checks green. Baseline established with 1131 backend tests (1128 main,
3 real pgvector), 21 skipped, 42 core tests, 354 UI tests. Backend 65.01% lines
and 54.20% branches; core 60.00% lines and 7.69% branches; UI 33.55% lines,
30.35% branches. ESLint reports 342 existing findings over 301 files, zero new.
The Hooks violation and associated dependency finding were repaired.
These floors prevent regression; they are not sufficient coverage for release
confidence in every learner journey.

## Contract decomposition (next release)
Extract the provider-specific authoring schema and validator from the HTTP
orchestrator, move private draft models/revision operations into a standalone
module, and move the learning-plan response/queue schemas out of service code.
Keep the historical imports, route names, and serialized models compatible.
Split evidence/citation and lesson content rendering into focused components.
Correct the citation badges to use each record's own date, and add regression
tests for HTML escaping, component registry transitions, and draft revision
conflicts. No change to provider calls, authorization, persistence, or grading
policy. Further orchestration and client adapter decomposition remain separate
slices. Full CI and the measured gates must pass before merging.

### Contract decomposition release (PR #178)
Seven checks green. 1130 ordinary backend tests, three isolated real pgvector
tests, 21 opt-in skips; 42 core tests and 358 UI tests. Backend 65.03%
lines and 54.22% branches; UI 34.20% lines and 30.85% branches. 305 files
linted with zero new findings (342 baseline findings remain).

## Browser acceptance release
The separate browser workflow builds Next, runs its standalone production
server plus the actual FastAPI application with disposable Postgres and Redis,
and exercises real Chromium registration/PIN login, a reference classroom,
private unsubmitted draft persistence, access denial for an unrelated learner,
actual account mismatch and logout/relogin. No production database, model,
payment, Supabase, or email credentials are used. Only scheduled background
seeding is disabled in the test backend. This is a software acceptance gate
with synthetic learners, not live paid generation or parent/child production
acceptance. The family identity-to-evidence-to-credit simulation remains in
the existing backend suite.

The first browser run built successfully but failed real learner registration:
the disposable schema had omitted the existing August username/PIN migrations.
Use those versioned migrations in the common CI database bootstrap (not a
fake user or a mocked sign-in). Production uses the Prisma deployment entrypoint;
the CI finding does not prove a production registration failure.

### Browser acceptance release (PR #179)
All eight checks green, including the independent built-app Chromium test.
1130 ordinary backend tests plus three isolated pgvector tests; 21 opt-in
skips; 63 core tests and 358 UI tests. Backend 65.03% lines / 54.22% branches.
Core 99.09% lines / 100% branches / 100% functions / 99.10% statements.
UI 34.20% lines / 30.85% branches / 29.99% functions / 33.99% statements.
Browser artifacts contain five passed checks, including signed identity, private
draft persistence across reload, unrelated-account denial, and logout/relogin
restoration. The CI test database registration migrations are restored.
This is not evidence of paid generation or production family sign-in.

### Validation and ratchet follow-up
Raise the shared-schema and UI non-regression floors to the measured results
(rounded down). Move onboarding and settings validators onto Pydantic v2 and
exercise malformed request data, consent, required fields, kindergarten,
interest limits and invalid subject/pacing values. This intentionally rejects
malformed JSON types at the request boundary before persistence. Keep valid
wire fields and consent rules intact.

Remaining debt: the frontend ESLint baseline still needs incremental reduction;
the UI and backend coverage totals are not comprehensive. In particular the
backend suite reports unawaited asyncpg pool maintenance and deprecated UTC
datetime calls; investigate fixture event-loop ownership and persistence
failures before concealing or suppressing those warnings. Expand the independent
browser gate to the parent and family portfolio/credit journeys, and complete
the paid and consented gates below. The two paid math attempts on 2026-12-29
were blocked by missing GitHub Actions OPENAI_API_KEY and GEMINI_API_KEY; no
provider request was made. Production sign-in requires an authorized test
household. Do not downgrade these gates or infer instructional effectiveness
from coverage metrics.

### Validation and ratchet release (PR #180)
All eight checks green. 1153 ordinary backend tests plus three real pgvector
tests, 21 intentional skips, 63 core and 358 UI tests. Backend 65.34% line /
54.90% branch coverage; 99 warnings rather than 114. Core and UI increased
non-regression floors pass. This does not close the production or learning gates.

## GenUI identity and formative evidence
Review of the database warnings uncovered legacy GenUI routes that accepted a
client-supplied learner identifier without the shared durable account-role
check, a missing old Prisma client import in telemetry, and widget callbacks
that could report success without a durable record. Apply learner-author
authorization to all learner-originated writes, and household access to
remediation. Widget correctness and claimed concept IDs are unverified
formative signals: preserve the legacy immediate feedback estimate, but do not
persist them as assessed mastery, spaced-repetition mastery, or transcript
credit. Preserve completion events separately without a grade or score.
Do not log arbitrary learner response state to logs or the telemetry context.
Use actual asyncpg telemetry inserts and a versioned, additive schema repair
from the existing component-interaction schema. Normalize recorded timestamps
to UTC in the existing TIMESTAMP column. Real database tests assert both
records and the absence of mastery/credit, not merely HTTP success. They
also exercise unrelated-learner and parent-write denial, and owned parent
remediation.
