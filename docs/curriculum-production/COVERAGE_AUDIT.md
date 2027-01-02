# Curriculum rebuilding: coverage register and queue

Owner direction: January 2, 2027. Rebuild all ten tracks, retire old unreviewed teaching material, and require independent review of every replacement before publication. This is the exact-ID production worklist, NOT evidence of complete lessons, source verification of every original, mastery, or live database state.

## Repository audit

Source commit `ba80941e1e8f43a2dd46404860a61cd6e719bf35`. The source seeds contain 4,129 distinct mapped records. Of 2,861 source-verified official identities (seed source metadata and text matched), 330 are headings/nonterminal; 2,531 are terminal official objectives. 31 verified authored literacy subskills and 70 contextual objectives are additional assignable IDs; 850 legacy/container and 317 supporting records are not separate assignments. 80 separate local concepts must remain in the planning register. These are not 2,712 distinct lessons: one well-scoped lesson may teach multiple outcomes, and one complex outcome may require several lessons. No duplicate claims; each ID needs evidence of instructional depth and assessment.

| Track | Official terminal | Local/subskill/contextual | Local concept anchors | Planning IDs |
|---|---:|---:|---:|---:|
| Applied Mathematics | 503 | 0 | 8 | 511 |
| Creation Science | 203 | 0 | 8 | 211 |
| Creative Economy | 120 | 35 | 8 | 163 |
| Discipleship | 31 | 35 | 8 | 74 |
| English Literature | 768 | 31 | 8 | 807 |
| Government Economics | 176 | 0 | 8 | 184 |
| Health Naturopathy | 170 | 0 | 8 | 178 |
| Homesteading | 42 | 0 | 8 | 50 |
| Justice Changemaking | 37 | 0 | 8 | 45 |
| Truth History | 481 | 0 | 8 | 489 |
| **Total** | **2,531** | **101** | **80** | **2,712** |

2,719 relationships (865 hard, 1,854 flexible) passed duplicate, endpoint, cycle and count consistency checks. 1,318 assignable targets require diagnosis, 883 flexible support, 431 reviewed prerequisites. 80 concepts are broad anchors, not an atomic coverage guarantee: none of the old concept code strings matches the current official raw codes or canonical IDs exactly. Reconcile meaning using actual objective text and source; do not replace stable IDs. 330 official nonterminal items require verified child-to-parent rollup rather than independent artificial lessons. Retain nonassignable identities for history, do not invent new required work.

`production_queue.json` lists every ID once under its original track/category, with immutable source hashes and whole-inventory NOT_EVALUATED lesson/review status. It is not a second authoritative curriculum database. Reproduce with:

```sh
python docs/curriculum-production/tools/build_curriculum_queue.py --repo . --ref ba80941e1e8f43a2dd46404860a61cd6e719bf35 --output /tmp/dearadeline-queue.json
CURRICULUM_QUEUE_REPO="$PWD" PYTHONPATH=docs/curriculum-production/tools python -m unittest -v test_curriculum_queue
```

The four deterministic offline tests were run against an isolated source checkout: all IDs once and correct category counts, duplicate rejection, unknown-edge rejection, original seed-source text mismatch detection. This does not read or test the live database. Actual source PDF line-by-line validation, learner-ready inventory, every standard's actual teaching, and all mastery remain separate gates.

## External standards completeness is OPEN

The [Oklahoma standards index](https://oklahoma.gov/education/services/standards-learning/oklahoma-academic-standards.html) confirms these sources beyond the five subject families in the seed. An omitted framework may be partially taught within a track; do not mistake a theme for full objective-level alignment.

| Framework / version | Action | Candidate integration, not completed mapping |
|---|---|---|
| ELA 2021, math 2022 | Audit all IDs; distinguish nonterminal and ordered subskills; additional course competencies | ELA, math |
| Science 2020 and 2026 | Preserve both versions; map transition and grade/course targets | Science, homesteading, health |
| Social Studies 2019 and 2026 | Preserve transition and crosswalk | History, government, justice, creative economy, discipleship where allocated |
| Health 2026 | Verify official grade-band applicability and mandated topics | Health; no unsafe treatment instructions |
| Computer Science 2023 | Obtain official hierarchy/IDs and audit | Math, creative economy, science |
| Fine Arts 2023 | Cover each discipline, not only visual arts | Creative economy, ELA |
| Personal Financial Literacy 2024 | Audit all competencies, actual evidence | Government, creative economy, math |
| World Languages 2022 | Audit language proficiency objectives, listening/speaking/reading/writing | ELA and interdisciplinary work; scope decisions needed |
| Physical Education 2026 | Distinct from wellness knowledge; practical evidence, adaptations and safety | Health |
| Education Technology (ISTE 2016) | Framework and cross-track applied skills | All tracks |
| Information Literacy 2024 | Separate source evaluation, research and media literacy objectives | ELA, history, justice, all research-intensive tracks |
| Additional math/public speaking course competencies; accessibility/alternate expectations | Obtain official source; map appropriate pathways and accommodations without lowering expectations | Math, ELA, others as applicable |

Version evidence: [October 2026 Oklahoma assessment guidance](https://oklahoma.gov/content/dam/ok/en/osde/documents/services/assessments/assessment-webinar-recordings/26-27-assessment-updates/October%202026%20Assessment%20Updates.pdf), pp. 15–16 (science 2020 and US History 2019 assessment versions); [new standards page](https://oklahoma.gov/education/services/standards-learning/oklahoma-academic-standards/new-standards.html) for pending ELA revision. Verify adoption/implementation and effective versions before mapping. Current library filter uses a raw grade rather than all grades implied by health grade bands; correct this separately before claiming each grade can access all applicable goals.

Separate graduation/college readiness profile must compare the [Oklahoma graduation resources](https://oklahoma.gov/education/services/student-development/graduation-resources.html), enacted HB3021 and cohort eligibility/transfer memo, and [State Regents July 2026 policy](https://okhighered.org/wp-content/uploads/2026/07/Chapter-3-2026.pdf), including home-study route. Distinguish public-school and public-college benchmarks from the family's own homeschool plan; no accreditation, transcript eligibility, or legal-compliance assertion from a mapping. Include mandated-topic/admin requirements (public-school PFL, CPR/AED, citizenship, assessments, ICAP and cohort-specific requirements) as separate applicability/evidence records, not pretend certificates. Exact requirement verification remains open.

## Review and publishing gate

For every assignable ID and local anchor, use an explicit trace record: existing ID, source/version, scope and depth, prerequisite disposition, lesson ID/revision, directly taught vs partial/support, student work/evidence assessment, reviewer and independent findings, approved revision and review date, release verification. For official parent IDs, verify all relevant child targets. Unknown/unmapped source or uncovered objective is an open gap. Record actual graded depth, independent application and spaced retention separately; no marking coverage from a title, tag, historical lesson, activity completion or generated rubric. No auto credit or duplicate transcript entry.

Agents author in bounded batches from this queue, with each lesson requiring a primary-source claim ledger, illustrated and programmatic visuals, differentiated teaching and materials, independently assessed work, separate private key, accessibility/print, and exact-artefact independent review. No author self-approval; no published candidate if core requirement is missing. High-stakes content needs qualified human review. No paid provider calls or production data mutation from this queue.

The draft notes in this branch are development artifacts, not yet canonical runtime lessons or independently approved material; do not import them into the student-facing library. Keep old learner evidence and credits; see the [retirement boundary](LEGACY_LESSON_RETIREMENT.md). No metered AI generation, no production changes, and no production inventory verified.
