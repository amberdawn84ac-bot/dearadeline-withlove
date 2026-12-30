# Student-chosen learning journeys — implementation and release plan

## Product promise
A learner chooses a topic, question, project or destination. Adeline maps the whole domain, lets the learner select branches, inserts meaningful foundational work, and uses the existing interactive classroom to teach and independently assess their chosen path. The ten-track curriculum and learner-owned evaluated evidence remain the source of academic truth. This feature complements four-day shared family investigations; it does not replace the family sequence.

## Architecture and sequence
| Phase | Implementation | Acceptance gate |
|---|---|---|
| 1 Discover | Student Today, sidebar and My Journeys page. Optional starting perspective, actual profile level, study depth and broad or narrow topic; store in existing account-owned family_unit_maps. | Student can enter an arbitrary topic, map it without selecting a track first, retry errors, and resume a saved map. |
| 2 Map and choose | Full topic outline and expandable branches, count selections, branch selection, editable order and transitive suggested prerequisites, short-route selections without deleting the map. Academic candidates and saved plan priorities distinguish relevance from alignment. | Energy outline retains all 31 investigations; an unrelated topic uses the existing generic outline contract. No forced ten-track coverage. |
| 3 Personalize | Existing guide and adaptive alignment create evidence tasks, only real candidate IDs, exact matched teaching perspective; current instructional_readiness returns ledger-backed targets and verified foundations. Stable per-part targeted detours and return links. | Known vs unknown vs developing not conflated; absent graph data surfaced. A foundation detour carries exact skill ID, working level and return link. |
| 4 Teach and adapt | Existing on-demand classroom blueprint/scenes and runtime models, independent attempts, saved work, existing adaptive/next and scheduled reviews. Reopen the journey to see current readiness and latest reviewed work. | No mastery or credit for navigation, setting aside a topic, group output, or elapsed time. Failed generation preserves the guide and lesson pointer for retry. |
| 5 Academic record | Existing curriculum_state, assessment, evidence ledger, course scope, parent credit approval, graduation plan and portfolio. Saved course/standard gaps inform recommendations but do not award credit or lock interest. | An actual independent evaluation can advance the exact target; legacy map scores are planning signals, not proof. No new ledger, credit writer, or fabricated standard. |
| 6 Family and security | Copy selected family route and suggested dependencies for each child, with grade-specific guide when available, preserving identity and previous copies. Authenticated owner reads and parent relationship checks, optimistic revision, concept-map access verification. | Two children (including same-grade siblings) have separate lesson/attempt IDs; outsider denied; repeated assignment preserves existing work; no shared evidence. |
| 7 Release | Unit tests, backend authorization/readiness contract, syntax/type tests, CI on main, Vercel/Railway deployment verification and authenticated acceptance. | Tests green, deployment confirmed, real (or test-account) end-to-end journey incl. evidence->course review verified. |

## Student screen sequence
1. Discover → topic, goal, pace, optional perspective. No standards picker required.
2. Branches → select a complete domain or specific investigations, expand missing detail, add own questions.
3. Build my journey → proposed route, optional academic priority hints from current saved plan. Save/reopen the route.
4. Personalize an investigation → generate the grade lane, align specific independent tasks, show current verified foundations. Detour into an exact skill or diagnose inside the classroom.
5. Begin investigation → existing classroom generation, interactive lab, primary sources and observable independent evidence. Existing accessibility and source policies apply.
6. Review → existing assessment and corrective follow-up. Return to journey; reload live evidence-backed readiness. Set aside areas or choose another branch, without claiming academic completion.

## Invariants
- All ten canonical tracks remain unchanged. Initial perspective is optional; learner journey catalog search is interdisciplinary and final task alignment uses real catalog IDs.
- Proposed teaching-order edges are distinct from verified graph prerequisites. Grade and legacy probability never establish evidence-backed mastery. Unknown doesn't mean failed.
- Keep child work append-only, assessment independent, credit approval transactional. The journey never writes to the evidence or credit tables.
- Account ownership, active account consistency and revision conflicts must be honored. Never copy family work or parent evidence into learner records.
- Generate only the chosen lesson, not every lesson at outline time. Avoid paid bulk generation and uncontrolled simulations.
- The web journey is for learning; do not introduce a second curriculum, second academic record, or forced game interface.

## Acceptance checklist (run on a test account)
- Energy at grades 1, 6 and 11: verify breadth, different language/representations/tasks/proof; choose only Electricity, inspect proposed prerequisites, expand subtopics.
- Unseeded topic (e.g. planning a horse ranch): broad coverage, multiple authentic tracks, no invented curriculum IDs.
- Existing evidence at different levels: compare target readiness for two learners; confirm unknown triggers a diagnostic rather than presumed failure; follow foundation, submit independent evidence and return.
- Mark aside then restore a branch: no new evidence, mastery or credit. Independently demonstrate a skill; refresh current readiness and inspect traceable saved work; check parent approval and transcript do not duplicate.
- Retry provider outage and unit revision conflict; verify original map/guide/lesson preserved; reload after navigation and account switch.
- Assign same shared route to two children, same grade if possible; verify isolated grade lanes, personalized readiness, independent work, no overwrite on repeat; deny unrelated learner.
- Check mobile/narrow layout and keyboard navigation, parent route, existing curriculum map, and all existing classroom and portfolio entry points.

## Release status
This change implements the web journey workflow and adds regression tests. The remaining acceptance gate is deployment and authentic provider/database/browser verification; neither generated teaching quality nor live academic credit awards can be certified by source inspection alone. The route is not an autonomous curriculum scheduler: learner choices and assessment-driven follow-up remain explicit; the existing adaptive classroom/readiness and daily plan services govern next work. Native mobile game UI remains untouched.
