# Dear Adeline universal instructional engine — execution plan
Baseline: main b7850a339115fd698a4f255aac720a4919ab9818 (2026-12-29).
This plan supersedes the tactic of manually authoring a new standalone lab for
each possible topic; it does not replace PLATFORM_NORTH_STAR, the canonical
curriculum contract, source policy, ten-track enum, or evidence ledger.

## Product outcome
A broad family question opens a coherent, editable investigation map. Parents
select chapters, four-day pacing and real-life resources. Each learner receives
a readiness-appropriate path through the same shared question, with substantive
different work. Adeline chooses the best available representation and a real
action; the learner demonstrates understanding independently. Evidence changes
the next lesson, not the learner's identity or the historical record. A parent
can inspect and approve course equivalency. No busywork, time-based awards,
invented standards, or forced ten-track connections.

The ten tracks remain Creation Science, Health/Naturopathy, Homesteading,
Government/Economics, Justice/Changemaking, Discipleship, Truth/History,
English/Literature, Applied Mathematics, and Creative Economy. A relevant
cross-track task may integrate more than one; no lesson must check all ten boxes.

## Current implementation audit (code, not marketing)
| Layer | Found in repository | Remaining gap |
|---|---|---|
| Knowledge map | unit_maps.py has editable on-demand maps, a 31-question Energy example, prerequisite references, grades, guide and family assignment; learning_plan and curriculum graph hold progression | Generated maps are not necessarily complete or anchored to the same verified curriculum graph as the plan; topic-map edges are proposed, not official prerequisites. |
| Readiness | curriculum_state, skill_path, unit-map alignment, classroom review and plan refresh are present | Direct classroom/library paths previously passed descriptions but did not uniformly read transitive learner-owned evidence-backed readiness before authoring. Separate unit-map prerequisite query could treat a state label as proof. |
| Instructional design | Blueprint, scene briefs, independent attempts, rubrics, source router, quality review and repair exist | No empirical assurance of design effectiveness; need actual target-to-independent-task coverage validation, not just plausible prose. |
| Visual delivery | 16 code-owned mechanisms, native chart/number line/fraction/process/timeline/image renderers, controlled predictions/trials and narration | Existing authoring can select these, but real provider outputs and accessibility/grade suitability need measured tests; unsupported phenomena should use source/task, not fictitious simulation. |
| Family differentiation | Guide lanes and assigned learner-specific maps; classroom roles and structured grades | Shared investigation and independent contribution must be executable with one shared canonical and individual readiness; avoid grade assumptions; verify parent-to-siblings flow. |
| Adaptation | reviewed skill state, concrete practice, adaptive/next, and a due-review indicator | No universal cross-unit revisit scheduler or reliable automatic misconception diagnosis for every entry point. |
| Evidence/credit | append-only attempt/evaluation ledger, course scope and transactional parent approval | Not all older experiences converge on these paths; authentic learner end-to-end acceptance and transcript export/coverage still necessary. |
| Sources | supplied resource IDs, rights policy, reviewed citations, primary-source/Scripture rules | No blind trust in model or provider; stronger claim-level traceability, opening/access checks, source-limited claims. |
| Operations | CI, resumable scene checkpoints, provider fallback, deployments | Live provider, signed-in learner and family acceptance, generation latency/cost, quality monitoring and recovery need verified baselines. |

## Delivery sequence and acceptance gates
No phase is marked complete merely because a schema, button, or prompt exists.
Each release is on a tested branch from main, with the relevant commit verified
in production; no deletion of historical records.

1. **Audit and unify the instructional context.** Identify all active entry points
   (Today, library, mapping, follow-up, direct exploration, parent assignment,
   older experience routes). Establish a single server-side readiness snapshot
   for new classroom generation at the exact target IDs. Verify that no sibling
   sees another's evidence or canonical prewritten to their readiness. Use only
   actual reviewed prerequisite edges and ledger-backed state. Unknown is not
   failure; diagnose then teach. Developing calls for a different representation,
   demonstrated for retrieval/transfer. Keep saved versions unchanged. This
   release implements the fresh-classroom context, reuses it in unit alignment,
   adds cycle validation and a compact plan explanation; older experience routes
   and all authenticated journeys remain to be inventoried/tested.

2. **Connect broad topics to real learning sequences.** Retrieve actual graph and
   library candidates (grade bands, related concepts, sources, verified relations)
   for the requested topic across ten tracks. Build a map with chapter question,
   intended understanding, relevant standards/concepts, source and independent
   demonstration. Mark inferred pedagogical edges vs reviewed prerequisite edges
   distinctly. Require exact ID allowlist; do not equate semantic relevance with
   official standard coverage. Validate DAGs, missing/duplicate nodes, selected
   prerequisites, branch expansion, and partial units. Preserve parent choice.
   Test Energy plus previously unseen broad topics (water, civil rights, food
   production, money, storytelling, Scripture and art), short/long study lengths,
   and all ten tracks. No giant one-lesson response. Existing generic outline is
   a starting point; grounding and its coverage test are not yet complete.

3. **Plan instruction from understanding backward.** Use actual target and
   readiness context and one common investigation. Explicitly map each selected
   target to a fresh independent demonstration, suitable representation, source
   and revision path. Enforce actual scene/task IDs, not keywords. If a target
   cannot be genuinely integrated, provide an individual mini-unit. For unscoped
   explorations, propose candidate mappings using the actual planned task and
   evidence; leave uncertain targets unmapped. No guessed awards. Validate
   dense prerequisites, open disciplines, differing learner levels, and
   accessibility. Avoid making a new lesson engine beside the existing one.

4. **Representation and activity composition.** Use the installed capability
   registry with its actual parameter domains/assumptions; choose appropriate
   native charts, models, manipulatives, source comparisons, hands-on work,
   discussion or construction. Prefer a reusable typed mechanism where valid;
   no arbitrary generated JS, unsupported simulations, or decorative visuals.
   Add narrowly scoped mechanisms only when real teaching coverage requires them.
   For every track test a fresh generated lesson for conceptual accuracy,
   fit of representation, keyboard/touch usability, exact labeling, alternative
   text, and independent task not spoiled by narration. Review content against
   primary sources or independently computed model results. Optional narration
   and later animation must teach, not just decorate.

5. **Family and learner delivery.** Parent sees shared four-day inquiry, materials,
   selected chapters and separate learner work (not four duplicated lesson plans).
   Each child's identity, working level, accessibility, prerequisite needs,
   saved revisions and individual evidence remain separate. Same-grade siblings
   can need different scaffolding. Support authentic cooperative work and
   individual demonstrations; never treat group completion as individual mastery.
   Test 1st/6th/11th grade, siblings with different state and two same-grade
   learners, missed days, parent edits and interrupted sessions. No private
   profile information in shared source content or another learner's canonical.

6. **Evidence, remediation and retrieval loop.** Review actual independent
   artifact/response against exact target; distinguish unknown, developing,
   demonstrated, secure, and awaiting review. Check misconceptions with a neutral
   probe; select a different representation, guide practice, then a fresh
   independent task. Schedule spaced retrieval based on evidence/due state across
   units; preserve shared dated family work. Show why a recommendation changed;
   retry provider outages without losing evidence. Test initial attempt → review →
   missed prerequisite → reteach → fresh transfer → next plan → delayed review,
   including no credit for clicks or elapsed time.

7. **Curriculum coverage and records.** Audit official and internal objective
   coverage across PK–12 and ten tracks, not just row counts. Show unmapped and
   untested requirements. Maintain ordered math/reading and separate science
   foundations. Portfolio projects, real-life work and learner evidence feed
   review. Parent scope approval reserves objectives exactly once, with traceable
   transcript; no automatic grade, course award or guarantee of external
   acceptance. Test learner and parent access, idempotency, competing awards,
   inability to award from completion, and evidence after revision. Do not
   manufacture missing graph edges or credits.

8. **Source quality, rights and safety.** Each external assertion must trace to
   supplied relevant material when source-dependent; distinguish source, inference,
   translation, tradition and uncertain fact. Support primary-source comparisons
   and original-language Scripture policy. Respect link-only rights, no invented
   quotation or provider capability. Health and practical work must be safe for
   age and setting; do not substitute instruction for diagnosis. Validate source
   provenance and inaccessible material behavior across tracks.

9. **Reliability, release and accessibility.** Track generation at each persisted
   phase, provider retry/fallback, cost/latency, rate limits, duplicate prevention,
   responsive presentation and screen-reader modes. Test current production
   parent/student authentication and route matrix using authorized test accounts;
   verify source access, saved work and records across reopen/device. Existing
   static references should remain accessible when providers are down. Verify
   production API/UI matched commit and recovery. Gate on CI, not demonstration
   screenshots. Include failure and rollback tests.

10. **Educational validation.** Pilot real, newly generated lessons with consent
    from families: initial readiness attempt, assessment of fresh transfer,
    later retrieval, time-to-understanding, errors and engagement. Sample every
    track, varied ages and supports. Compare against baseline instruction and
    inspect failures; revise recipes/catalog and test again. Never label the
    engine a proven gold standard from software tests or a model's own rubric.
    This step requires actual learner participation, not fabricated outcomes.

## Release 1 acceptance
- One readiness query of verified graph edges and current evidence-backed state,
  including child ownership of the exact last attempt and evaluation; no mastery
  writes. Unsupported and unknown mappings remain explicit.
- Context passed to blueprint, scene authoring and repair/review; new canonical
  hashes include context and targeted authoring remains per learner. Old
  saved plans reopen without reauthoring.
- All ten tracks have suggested representation/task strategies; no forced
  mechanism and no invented target. Unit map and follow-up reuse the readiness
  query. Illegal cycles rejected; display reordering permitted.
- Focused unit and actual PostgreSQL integration tests for review-backed graph,
  siblings, unreviewed edges, missing target, retrieval, bounded traversal and
  canonical isolation. Software verification does not prove provider quality.
- Pending: automated task-to-curriculum alignment for every unscoped exploration,
  reliable live provider generation, full older-path convergence, and phases 2–10
  acceptance above. Update this ledger after each verified release.

## Constraints and progress policy
Do not silently change the user’s original ten tracks, reauthor their saved
lessons, alter real students' grades or delete evidence, or burn paid model
credits to generate speculative lessons in bulk. Use controlled fixtures in CI,
then bounded provider and authentic acceptance runs separately. A phase that
requires a real signed-in test account or a learning pilot remains open rather
than falsely marked complete.


## Release 2 — curriculum-grounded map draft
Release 1 was merged as #169 after all seven CI checks passed, including
the family-journey fixtures with a fresh post-assessment canonical identity.
Release 2 extends the existing outline/guide/unit builder rather than starting a
new lesson author:

- Generic comprehensive outlines require at least sixteen substantive nodes
  across five distinct sections; every node identifies intended understanding
  and an independent evidence task. A selected branch may be narrower. This
  structural gate does not prove exhaustive subject coverage.
- The original 31-node Energy reference remains a provider-free outline.
  Both Energy and new topics now query the actual curriculum catalog using one
  bounded lookup across the whole outline. Each node gets up to five real
  candidate concepts or standards, labeled as suggestions (not verified
  alignments). Generated IDs are discarded even if they look plausible.
  Missing matches or catalog outage are explicit, and maps remain editable.
- The starting track and learner level reach the outline authoring call. The
  guide uses the intended understanding and independent task; individual plans
  prioritize the actual lane proof. Manually picked candidate IDs must pass the
  same exact-task/proof-quote alignment gate as automatic suggestions.
  Multi-grade shared classroom generation does not promote a single proposed
  candidate into an assessment target for everyone.
- Proposed teaching-order edges remain distinct from verified curriculum graph
  foundations. Scope is not mastery. Parent selection remains explicit.

Still open: expert topic-coverage/reference validation and real provider probes
for varied topics, authoritative target-to-final-scene binding, shared canonical
delivery for siblings, universal cross-unit retrieval and existing-backend
convergence. Do not label phase 2 exhaustive coverage or actual educational
effectiveness verified merely from these changes.


## Release 3 — task-bound curriculum evidence
Release 2 merged as #170 after seven successful CI checks (1,040 full backend
tests passed; the separate evidence-to-credit job passed 237 tests). Both
Vercel and Railway served its matching main commit.

The new-classroom authoring contract now supplies exact per-scene review target
IDs from the server's existing curriculum allowlist. A targeted classroom must
have a fresh open project independent check or application, because a selected answer cannot
independently demonstrate a skill under the existing evidence contract. Review
target IDs are validated for exact membership, uniqueness and task purpose.
Independent application bindings also require an open project. Actual
scene-level review receives only the intersection of requested targets and this
scene's binding; saved unbound work is still reviewable as an artifact, not
automatically assessed against unrelated objectives. The plan exposes requested
objectives not attached to a fresh independent task. Existing documents and
historical reviews remain readable; no migrations or automatic awards.
The quality reviewer checks the actual scene task against its bound description.
This is structural and evidence-policy enforcement, not a guarantee of model
semantic accuracy or learning efficacy.

Still open: automatic selection of curriculum targets for arbitrary unscoped
single lessons (maps provide suggestions and task-based matching today), long
multi-objective sequencing/bridging and all remaining phase acceptance gates.

## Remaining release sequence — acceptance ledger (2026-12-29)

Continue from #171 rather than replacing the curriculum, lesson player, or
evidence records. Separate *implemented*, *CI-verified*, *deployed*, and
*educationally validated*. In particular, a passing provider smoke test is not
a demonstration of better student learning.

### Release 4: better teaching selection, grade lanes, automatic review discovery
- Use a code-owned ten-track reasoning/representation/task recipe with the
  installed native teaching capability list in every new authoring request.
  Verify the recipe has real supported visual choices and an independent task;
  never advertise unsupported simulation or require visuals merely for decoration.
- Parse the normal family grade-list input consistently in the backend and
  frontend, including ordinal grades, K and PK; ages alone are not grade
  placement. Respect structured preferences. Update a guide when family grades
  change but preserve existing assigned copies and previously prepared lessons.
- Today reads a bounded, learner-owned cross-unit queue directly from the
  existing latest evidence/evaluation and skill state. Show developing skills
  for reteaching and demonstrated/secure skills after the existing 14-day
  interval. Alternate the two categories so one cannot starve the other.
  Stable review IDs are derived from learner, objective and evidence revision;
  author only when selected and use the exact server-owned objective and action.
  No scheduler writes, BKT promotion, duplicate work, or automatic credit.
- Acceptance: explicit grade parsing on both platforms; ready queue must hide
  other learners' evidence, stale or unreviewed states, recent demonstrations,
  and nonexistent catalog IDs. Mounted authenticated real-Postgres fixture
  checks stable IDs, a rejected wrong-account review and re-evaluation.
  UI verifies error/retry, review link and no misleading mastery claim.
- A provider-only, opt-in ten-track corpus samples a fresh blueprint, actual
  explanation and bound independent scene without real learner records.
  Command from adeline-brain:
  `RUN_LIVE_TRACK_AUTHORING=1 pytest tests/test_live_track_authoring.py -k APPLIED_MATHEMATICS -s`.
  Supply configured provider credentials outside source control; start with one
  case, manually inspect, then run remaining cases with the filter removed.
  Review complete generated lessons under the existing quality gate separately.

### Release 5: family differentiation and full evidence convergence
- Inventory all live learning entry points and grade/age inputs; test each
  through the same server-owned target and readiness contract. Extend the
  shared-guide path with a per-learner readiness lane and same-grade siblings
  needing distinct scaffold and independent artifact. Preserve shared materials,
  dated family plan, assigned copies, and source context. Confirm the four-day
  and interrupted-session flows with synthetic accounts.
- Add review completion/review-pending state, fresh independent transfer and
  delayed retrieval acceptance; verify queue changes only on reviewed work.
  Add separately targeted mini-units for unmapped goals; distinguish candidate,
  aligned, demonstrated and parent-approved credit.

### Release 6: curriculum coverage, source provenance and release readiness
- Build an explicit PK–12, ten-track catalog coverage audit of assignable
  objectives, missing grade allocations, unreviewed mappings and unavailable
  prerequisites; compare published standards to verified official versions.
  Report gaps instead of generating invented standards or assuming a count
  proves completeness. Check portfolio and transcript with real parent/learner
  account access and duplicate-credit prevention.
- Validate source provenance, rights, actual accessible supplied passages and
  claim-level distinctions (source vs inference vs clearly illustrative data),
  with special review of Scripture translation and health/safety.
- Run bounded live provider generation with teacher review of each track,
  production authenticated browser journey on a disposable authorized
  family account, mobile/keyboard/screen-reader and save/reopen checks.
  Record provider latency, fallback, cost, failed outputs and recovery; verify
  matching frontend/backend production commits after all automated tests.
- Complete consenting learner pilot (baseline, independent transfer, delayed
  review and failure analysis across track and age). This needs participants,
  not a synthetic score or software-only declaration of the gold standard.

Release 4 also includes the first read-only catalog allocation audit (ten tracks
by fourteen PK–12 levels), with published objectives, local subskills, contextual
entries, local grade-banded concepts, unassignable terminal rows, missing source
metadata, flexible-level concepts, invalid allocation and dangling reviewed edges
reported separately. Library progress and prerequisite status now require the
learner's matching latest evidence/evaluation rather than state labels alone.
This is a catalog integrity report, **not** an external standards completeness
audit, a mastery report, or proof that every objective has a good lesson.
Source-linked material visibly distinguishes metadata/links from the original
source and from authored illustrative examples; the author must not claim it
read an original document just because a title and description were supplied.

## Release 5 — source baseline and authentic acceptance harness

Compare exact live catalog objective identifiers to the shipped, hash-anchored
reviewed primary-source seed, with per-subject missing IDs and grade/track
allocation differences surfaced in coverage. No new official objectives or
automatic corrections are invented. A missing seed is an unavailable audit,
not a 100% result. The seed is a documented historical source baseline, not
a new external review.

For new scene source uses, distinguish an invitation to inspect the original
from a metadata-supported claim. The latter must carry an exact substring
verified against supplied title or description; visible UI labels that quote
as metadata, never the full original. This is an exact-text gate, not proof
that the excerpt entails the claim; the independent quality reviewer and
human review remain necessary.

The [instructional acceptance runbook](INSTRUCTIONAL_ACCEPTANCE_RUNBOOK.md)
and a manual, bounded per-track workflow provide reproducible live provider
and production acceptance steps. No synthetic run claims authentic student
learning. Actual provider credentials, a signed-in authorized test household
and consenting learners are needed to finish those remaining gates.
