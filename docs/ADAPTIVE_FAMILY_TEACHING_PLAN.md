# Dear Adeline — adaptive family educator completion plan

## Product acceptance standard
A parent opens the family dashboard and can teach without assembling a curriculum.
Children choose meaningful learning routes. Adeline teaches the actual material, checks
readiness, adjusts what comes next, and keeps individual evaluated evidence connected to
the ten-track curriculum and graduation record. Neither attendance nor clicking through
a plan establishes mastery.

## Implementation phases
| Phase | Change | Acceptance |
|---|---|---|
| 1. Teaching contract | Shared family guide now contains a full original reading, sequence of teaching steps, materials, differentiated teaching/assignments, independent proof and optional Scripture reference. Parent mode requires an answer key. | Parent can teach directly without using a search engine to discover the explanation. Grade-specific answer exemplars are not copied to children. |
| 2. Current planning context | Read the actual active FamilyUnit experience, existing saved individual plans, evidence-backed next skills and reviewed course credits. Keep missing records explicit. | No calendar-driven promotion, guessed grade, fabricated mastery, or invented credit. Current active investigation is distinct from a parent-chosen detour. |
| 3. Four-day preparation | Build and persist a complete editable four-day unit in family_unit_maps. The original Energy, Heat & Survival reference runs without a provider. Other topics use the existing classroom author and a separate review pass; rejected packs are not published. | Distinct days, exact grade lanes, clear steps, concrete evidence, separate teacher exemplars, no missing necessary source masquerading as a reading, no fabricated experiment data. |
| 4. Sunday delivery | Parent-controlled opt-in. Central-time Sunday scheduler runs at 7, 8 and 9 a.m., with a cross-worker lock and bounded batch. Existing drafts never get overwritten. | Repeated prepare/open is idempotent. Unavailable active unit or provider preserves earlier work. |
| 5. Responsive replanning | Re-read learner priorities when the parent opens or returns to the dashboard. Changed context is visible. Parent conversation can prefill an editable direction; a revised draft is explicit and preserves previously assigned journeys. | Parent can continue the active sequence or choose a new question; no silent replacement, billing surprises from unlimited replans, or automatic mastery changes. |
| 6. Academic loop | Existing journey readiness, assessment, reviewed evidence, course scope, approved credit and transcript remain authoritative. Assign each child their own route, then check the learner's current skill data when opening it. | Independent learner work remains isolated, answer keys private from learner copies, course review requirements held, no credits created by weekly preparation, navigation or assignment. |
| 7. Release | Add unit and mounted real-database tests. Run existing CI, browser acceptance, deployment checks and authenticated family acceptance on production/test accounts. | Verified Sunday job, generated and reference pack, parent chat-to-plan, two child accounts, interrupted generation recovery, evidence/reteaching/approved-credit round trip. |

## Parent workflow
1. Open **Your teaching week** on the parent dashboard.
2. Review current family unit and each child's learning and graduation priorities.
3. Prepare this week, open a saved pack, or explicitly choose a different question.
   For an instant reference, select the energy and winter investigation.
4. Open the four days. Read, investigate, apply and demonstrate; consult the parent
   answer key only after independent work. Change the map/pace as needed.
5. Assign selected family route to each connected child. Their existing copy, submitted
   evidence and evaluated mastery are never overwritten by a new parent draft.
6. If the current learning context changes, refresh and create a revised draft where
   needed. From the parent conversation, use a question as an editable planning direction.
7. Enable Sunday preparation if desired. The scheduler uses the active unit only.

## Constraints and remaining release gates
- This is a teaching-pack authoring path within the existing family/journey unit map,
  not a new curriculum or academic ledger. The course review and transcript systems stay
  separate. No bulk pre-authoring or automatic academic credit writes.
- Original readings are not attributed to outside sources. The shared resource router supplies verified item links and catalog descriptions. The server binds only selected supplied source IDs, never model-authored source links. History packs require a verified primary-source item; catalog metadata is clearly labeled, not represented as an original document. Missing required material must fail review. The model-based review is a quality safeguard, not proof of
  factual perfection or an independent licensed curriculum review.
- The scheduler is Central time and opt-in. It has a bounded batch per run; scaled rollout
  needs durable job queues, delivery/telemetry, per-household timezone preferences and
  explicit generation budgets. A parent can still prepare a pack directly.
- Readiness and priority context updates automatically on returning to the page; a new
  full pack is generated only on explicit revision or opted-in Sunday preparation. Revised
  drafts don't overwrite private learner records or auto-advance a family queue.
- Full provider, authenticated browser, scheduler and credit-ledger acceptance must be
  observed in CI/production before claiming launch readiness. Reference lessons and
  mocked tests alone do not establish complete real-world teaching quality.
