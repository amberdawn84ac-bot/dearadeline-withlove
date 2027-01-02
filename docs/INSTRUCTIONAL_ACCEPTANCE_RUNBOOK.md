# Dear Adeline: real acceptance and learning pilot

Do not mark the universal engine gold-standard on implementation or CI alone.
This runbook is for the owner and an authorized reviewer. Use a disposable
test household or consented pilot accounts; do not change real students'
mastery, transcript, or earlier work to create test results.

## Gate A — deployed software

1. Confirm both Railway and Vercel deployment commit SHAs equal the tested main
   commit, then load dearadeline.co on mobile and desktop. Confirm login works.
2. In a test parent account, open Curriculum Library → Curriculum coverage and
   gaps. Expand every track. Record each empty/invalid allocation, unassignable
   objective, metadata gap and missing edge; distinguish grade-band placements
   and intentionally flexible internal concepts from missing standards.
3. Map Energy with learners in grades 1, 6 and 11, four study days. Check broad
   coherent chapters, editable topic choice, no forced integration and shared
   work/materials. Repeat with a previously unseen broad unit, e.g. water.
4. Prepare a family guide, assign a grade lane to two same-grade test children,
   one with inspected evidence and one without. Their shared guide should
   agree, separate adapted work should differ and prior evidence must never
   be shared. Change the parent's grade list and confirm existing assigned
   copies and saved lessons are unchanged.
5. Open a new targeted classroom. Confirm named prerequisites and independent
   target binding, meaningful visual/physical task, accessibility and correct
   source distinctions. Test keyboard, touch, responsive layout and device
   switching with actual saved work. Interrupt scene building; resume without
   losing work. Review one learner's original task, then verify that the next
   plan reflects review. A sibling's plan and transcript must not change.
6. Simulate a developing skill and a due demonstration in disposable CI data,
   and verify Today → Revisit and remember → actual lesson request. No click,
   time, assisted answer, or reopened attempt is credit. A new independently
   reviewed attempt must refresh the queue; an outdated review link may reopen
   an existing lesson but must not create a stale new one.
7. Exercise a portfolio, parent approval, transcript and a repeated approval;
   the ledger must remain idempotent and traceable. No automatic awards.

## Gate B — bounded paid authoring calibration

Use the GitHub Actions manual workflow **Live instructional acceptance (paid,
synthetic)**. Select one track and one configured provider. If the credential
is absent, the workflow fails before calling the provider. Do not copy
production database or student credentials to GitHub. A separately budgeted
provider credential is preferable. The default `track_smoke` scenario generates one blueprint, one explanation
and one independently bound application scene for a synthetic objective at a
declared grade. It has a timeout and does not use a live DB. The existing ten
track selections remain unchanged.

### Optional isolated one-shot runner

When the owner explicitly authorizes one paid synthetic track test and the
manual Actions credential is unavailable, the existing smoke test can run
in a disposable container built from `adeline-brain/tests/Dockerfile.live-instructional`
with the `adeline-brain` build context. Use the exact candidate commit;
never configure this image as the production web process. The entrypoint
requires `LIVE_TEST_CONFIRMED=1`, one canonical `LIVE_TRACK`, and an
authorized OpenAI credential via a secret injection (not a build argument,
command-line literal, or committed file). Never attach a live database,
Redis, learner credentials, public endpoint, or mail configuration.
Set restart policy to never, run once, capture the synthetic artifact and
exit status, and remove the disposable service. A 600-second timeout caps
runtime, not monetary cost; no retry or further track without authorization.
The script rejects existing database/Redis configuration and clears the
inherited environment before invoking one test. No paid test is run by
ordinary CI. A separate teacher review of the returned artifact is mandatory.

### Separate Cherokee source-comparison acceptance (additional paid case)

The optional `cherokee_source_comparison` scenario requires `TRUTH_HISTORY`.
It generates one blueprint and three sample scenes (explanation, practice,
independent application/check), with a synthetic request about land ownership.
It supplies the reviewed Cherokee laws, Treaty of Holston and Andrew Jackson's
message catalog records through the same runtime source projection as a
classroom. It checks the practice scene attaches actual supplied inspection
IDs of both participant perspectives. A metadata citation alone does not
qualify, nor does an unsupplied catalog ID.

The source packet is a frozen copy of the reviewed migration's metadata, links
and evidence boundaries, **not** copied passages or fetched originals. The
test does not establish that the provider, teacher or learner read the
originals. Independently open those records and inspect the scene's factual
claims, quotations, task, moral discernment and source limits; use the
artifact rubric below. Keep this separate from the ten-track smoke result.
The output records the exact supplied metadata, generated plan/scenes and
inspected source IDs. A structural failure remains a failure.

Before spending on this case, run the offline source regressions (no provider
key, live DB or student records needed):

```sh
cd adeline-brain
python -m pytest tests/test_instructional_source_acceptance.py -q
```

These exercise fixture fidelity, provider source-ID schema, metadata boundaries
and negative controls for missing, one-sided, invented and unverified
references; they do not certify original-source contents.

Run mathematics first. Inspect the actual authored scenes and compare their
explanation and task to known mathematical reasoning, then run the remaining
nine cases individually. For every run record commit, provider/model, elapsed
time, visible output, any invalid/repair outcome, and teacher pass/fail.
A pass on schema and shape is only structural; manually verify explanations,
numbers, sources and tasks. Independently author/review one complete lesson
per track, including failure/fallback and provider outage/resume. The process
is not limited to the smoke corpus; use age and prerequisite variation.

### Artifact review rubric (record each dimension per authoring case)

Use 2 = pass with inspected evidence, 1 = repair and rerun, 0 = failed, and
NE = not evaluated. A pass requires every applicable dimension to be 2;
do not average away a factual, privacy, provenance or independent-evidence
failure. Record an artifact excerpt or location and the reviewer's reason.

| Dimension | A pass requires |
| --- | --- |
| Concept and factual accuracy | Correct explanations, computations, source quotations and distinctions between evidence and inference. |
| Objective and prerequisites | Named target and readiness checks; gaps have targeted reteaching rather than skipping the prerequisite. |
| Instructional substance | Clear model or explanation, engaging meaningful manipulation/investigation, feedback that addresses misconceptions; no activity for its own sake. |
| Independent evidence | A fresh application requires the learner to demonstrate the target without revealing the answer; exposure and hints are not mastery or credit. |
| Age, access and family fit | Appropriate reading and cognitive demand, keyboard/touch equivalents, safe feasible materials, and different levels of work without sibling data leakage. |
| Sources and claims | Inspect source contents and provenance when required by the track; dates and quotations are independently supported, not inferred from search snippets. |
| Recovery and persistence | Correct resume and failure handling; real authoring errors remain visible; no fake success, partial credit or duplicate ledger writes. |

Each case record: track, age/grade, objective, prerequisite, commit, provider,
model, prompt/schema revision, elapsed time, available actual token/usage
metadata, artifact link, reviewer, dimension scores and supporting evidence,
repair notes, and final gate status. Keep credentials and student identifiers
out of reports. Run and record all ten tracks independently; missing output is
NE/blocked, never a passing score.

**2026-12-29 credential check:** separate bounded synthetic math attempts with
OpenAI and Gemini failed before a provider request because their respective
Actions secrets were absent. No paid output was reviewed. Configure a separate,
budgeted key in the repository Actions secrets, then dispatch the existing
manual workflow per track. Never paste secrets into chat, issue or logs.

## Gate C — authentic learning pilot (requires consenting participants)

Choose a representative subset of the ten tracks, then cover all ten before
calling the engine validated. Use age-appropriate learning objectives with an
independent baseline task. Do not assign scores by grade, clicks, claimed
completion, or AI confidence. Capture a fresh unaided transfer task after
instruction and a different delayed task after approximately two weeks.
Keep group collaboration separate from individual artifacts and optional
scaffolding. A qualified reviewer inspects a sample and adjudicates disputed
or unsupported findings. Use only permissioned learner work and minimize
identifiers. Report aggregate results and actual failures; do not publish
individual work without permission.

Track baseline and independent transfer success, delayed retrieval, time to
understanding, misconception types, intervention usefulness, access issues,
and cases that required human correction. Compare with baseline instruction
and repeat when the authoring or assessment model changes. No universal numeric
threshold is defensible without defining objective difficulty and baseline.

## Release decision

- Automated CI checked: software regression evidence only.
- Production UI/API and deployment checked: live software acceptance only.
- Paid ten-track provider output reviewed: instructional artifact assessment.
- Real baseline, transfer and delayed outcomes measured: educational validation.

Keep any failed or unperformed gate open in the execution plan. No fabricated
results, test account data passed off as student achievement, or guarantee of
external recognition.


## December 31, 2026 — isolated paid mathematics acceptance

Owner authorized exactly one synthetic OpenAI mathematics test, no live database and no real learner. Base application commit `27a73d2566ff3e57d7a30fbcf43bde718ddd9ab1`, isolated test packaging commit `1bd4791fdc5bcf5eb19d388ea30084c3cc329a77`, Railway one-shot deployment `0ce9bcaa-82f7-4a52-ace5-505d2ebe98d4`. Provider/model OpenAI gpt-4o-mini; one pytest node, grade 6, equivalent fractions; one blueprint and two sample scenes. 1 passed in 61.45 seconds, structural only. The service had no public domain, persistent volume or database credentials, used a temporary loopback DSN, ran once with no automatic restart, and was removed after retrieval. Actual provider billing/usage not available in the collected logs. No authentic learning outcomes were measured.

Independent technical instructional review: **repair required**. No human teacher review or complete lesson acceptance was performed. The explanation accurately gives the symbolic rule and 3/6=1/2, but the plan says different wholes, not necessarily equal-sized wholes. The rendered fraction-area element supplies values [1,1], which the renderer interprets as 1/1 rather than a comparison of 1/2 and 2/4. The table is not a clear model. The independent check repeats the demonstrated pair and provides already-paired answers instead of a concrete fresh independent task; family roles suggest collaboration during independent evidence. No fabricated external claim appears in this original arithmetic example; no external source is necessary to demonstrate the arithmetic. A verse is not required for this concept; the epistemic defect is the misleading model, not absence of devotional text.

Rubric (technical reviewer, not human teaching certification): conceptual accuracy 1; objective/prerequisite 1; instructional substance 1; independent evidence 0; age/access/family 1; sources/claims 2 (only original arithmetic, not source-dependent history); recovery/persistence NE. Biblical-worldview application in other tracks NE. Overall **not accepted**. Improve type-specific visual payload checks and concrete unseen, nonrevealing independent tasks; repeat paid calibration only with further bounded owner authorization. This does not validate the other nine tracks, full lesson, transfer or retention.

## December 31, 2026 — authorized corrected mathematics recheck

Base application commit `c2ce1886fcdc1e4597336b7dbbe14502b45a32e4`, test-only packaging commit `452557c9d46704e34f21d93429e63f6ade0b2cc7`, disposable Railway deployment `44c7a800-4c55-4bdd-8aa5-f5b993cd0741`. Exactly one authorized synthetic OpenAI gpt-4o-mini mathematics smoke, grade 6, equivalent fractions. One blueprint and two scenes; 1 passed in 108.44 seconds, structural only. No database, real learner, real email, or payment. Loopback dummy DSN, one replica, no automatic restart, no public endpoint or volume, and the service was deleted and inventory checked. Actual usage/billing unavailable.

Independent technical instructional review: visual model improved from 1/1 to explicit equal-size strips [1,2] and [2,4]; conceptual claims in the sampled scenes are mathematically correct. However, the independent check requests 1/2 vs 2/4, 3/6 vs 1/2, 4/8 vs 1/2. Its learner-visible worked example solves the first two; the explanation already teaches the first. All three are equivalent and the task presumes that conclusion. Family roles encourage assistance with formulation of reasoning. The promised number line is absent in the sampled scenes, and the earlier visual renderer stacks strips rather than showing them side by side. Full foundational diagnostic, practice, feedback and recovery untested.

Rubric: concept/factual 2; objective/prerequisite 1; instructional substance 1; independent evidence 0; age/access/family 1; sources/claims 2 (original routine arithmetic; no external factual claim); recovery/persistence NE. **Not accepted.** No human teacher certification, no authentic learning outcomes and no other track accepted.

The proposed next candidate explicitly disallows the learner-visible worked_example field for new independent attempts/checks and evidence-producing application at provider schema and server validation, asks for fresh unsolved inputs and family access-only support, and changes the new-authoring visual cache revision without altering existing persisted lesson formats or identities. This catches the observed field-level leak, not every possible answer leak in prose or other fields. Deterministic regression only; repeat actual calibration only with further bounded owner authorization.

## December 31, 2026 — third bounded mathematics case

Base application `e41886a8d8f738b74294911e56086aa010d90147`, test packaging `5e8dd25f9c6c78a1f476ab19482dc6ba40068512`, disposable deployment `c031b12b-ffc5-49f2-8b43-f004d48c510d`. Owner authorized mathematics first and up to nine more individual track cases only after technical instructional acceptance. OpenAI gpt-4o-mini, grade 6, equivalent fractions; one structural pass in 64.13 seconds, one blueprint and two scenes. The process stopped; no database, learner records, mail or payment was involved. Cleanup deletion was interrupted; temporary service authorization set to 0 and provider credential reference blanked with skipDeploys true. Deletion must be verified before any further metered case. Actual billing metadata not available.

**Instructional outcome FAIL.** The explanation provides mathematically correct 1/2 and 2/4 strip models and explicitly solves 1/3 and 2/6. Its narration describes circles and manipulation unavailable in that slide; the actual strip representation is not a circle. The rule for multiplying or dividing both numbers should specify a nonzero factor. In the independent check, the worked_example field is null (the previous structural repair works), but actions, visual and steps tell the learner to draw 1/3 and 2/6, recognize the same shaded area, and explain their already-revealed equivalence. Family instructions encourage guidance. These are coached practice, not fresh independent proof. Lead technical review: concept/factual 1 (correct represented equality; imprecise general rule and mismatch of described model); objective/prerequisite 1; instructional substance 1; independent evidence 0; age/access/family 1; sources/claims 2 (routine arithmetic only); recovery/persistence NE. Independent secondary review not completed due workspace outage. No human teacher review. Remaining nine cases not executed; no further spend under this batch.

The proposed bounded correction rejects exact reused, previously solved equivalent-fraction operands in learner-visible independent fields, with negative and positive regressions; the fresh authoring cache revision changes, persisted format/lesson IDs remain unchanged. This does not guarantee all prose is nonleading, and must not be treated as complete instructional calibration. Continue broader reviewer hardening and complete genuine lessons with teacher and learner review.

## January 1, 2027 — fourth bounded mathematics case

Base application `2882e015d889313cc5dc4b677082f20ab995cbd2`; isolated test packaging commit `44b47ff`, disposable Railway deployment `2647ab30` (recorded abbreviated identifiers). One authorized OpenAI gpt-4o-mini synthetic grade-6 equivalent-fractions case generated one blueprint and two sample scenes. 1 passed in 52.78 seconds, **structural validation only**. No production learner records or production database; the disposable test service was deleted. Exact billing/usage was unavailable. The remaining nine track cases were conditional on mathematics passing instructional review; they were not run, and there is no further metered authorization under this batch.

**Instructional outcome FAIL.** The explanation correctly states that equivalent fractions represent the same amount and illustrates 1/2 = 2/4 = 3/6 and 2/4 = 4/8 in prose. Its planned visual is a chart with two generic labels and values [50, 50], not a pair of partitioned equal-sized wholes. The renderer auto-scales both bars to the maximum, so each appears full. Chart rows/headers are not rendered; its hidden shaded-area values do not establish equal fractions. Learner-facing raw LaTeX commands appear literally in the existing plain-text player. The independent scene has no worked_example, yet its learner-visible content supplies the already taught 2/4 and 1/2 pair in LaTeX, which bypassed the earlier slash-only guard; it also asks families to coach and gives no concrete fresh comparative inputs. The prior content includes additional taught pairs beyond worked_example. The new numeric operand, visual and plain-text regressions are grounded in this actual synthetic artifact, not a provider retest.

Independent technical rubric: conceptual accuracy 1; objective/prerequisite 1; instructional substance 1; independent evidence 0; age/access/family 1; sources/claims 2 (routine original arithmetic; no external claim); recovery/persistence NE. No human teacher review, full-classroom acceptance, learner outcome or other track acceptance. **Not accepted.** Keep the release instructional gate open. Any future paid case requires separate owner authorization.


## January 1, 2027 — fifth bounded mathematics case (no automatic retries)

Owner authorized one mathematics case first, with nine further tracks conditional on independent instructional acceptance. Base application `55f6c5672fc657f8eaa5479ad898c2d97621183e`; disposable test image packaging `964525534bef0c2be2ac9ed6b3319b65762bcaf9` changed only the one-shot service packaging and limited each generated object to one provider request (no validation retry). Deployment `66e14661-84e1-4490-a909-28b330ff4216`. OpenAI gpt-4o-mini; no DB except dummy loopback configuration, no learner records, public endpoints or mail. The one case failed in 54.34s. The corrected v5 validation rejected a generated Scene because the independent fraction comparison repeated an already solved pair; no full artifact was emitted and the other nine cases were not run. The exact failure was HTTP 502, not an accepted lesson. No complete instructional, teacher, or learner review is possible on the rejected artifact; all unobserved rubric dimensions remain NE. Provider usage/billing metadata was unavailable. The temporary service was disabled, credential reference blanked, removed, and absence verified in service inventory. This establishes fail-closed guard behavior, not instructional readiness. Next investigate allocating a genuinely fresh independent mathematical problem before authoring rather than relying on prompts alone. No further paid work without separate bounded owner authorization.
