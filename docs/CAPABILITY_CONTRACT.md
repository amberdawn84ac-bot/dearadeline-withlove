# Dear Adeline capability contract

This file is the honest boundary between product intent and verified behavior.
“Present” means code exists. “Verified” means an automated test proves the full
identity-to-record journey. A page rendering is not end-to-end verification.

| Capability promised by the repository | Current truth | Acceptance contract |
|---|---|---|
| One student identity across lessons, reading, projects, portfolio, mastery, and credits | Partial | One authenticated learner ID must survive every write and appear in the parent record. |
| Parent owns multiple learner profiles | Partial | Parent token can create/claim/list only its children; learner tokens cannot open parent records. |
| Siblings share one family investigation with different individual work | Partial | Same household/week resolves one canonical experience; adaptations, evidence, mastery, and credit remain learner-specific. |
| Exact-grade public-school-equivalent coverage | Present, not end-to-end verified | Every required concept is mastered or scheduled; no other learner's plan leaks into the profile. |
| Living adaptive plan | Partial | Completion, struggle, interests, placement, and review needs change the next selection without erasing requirements. |
| Today is the actionable view of the internal plan | Present | Today's experience resolves from the current plan and refreshes after reviewed evidence. |
| One canonical experience pipeline | In progress | No hard-coded lesson route, repository lesson, chat shortcut, or legacy generator may bypass the approved canonical store and adapter. |
| Experience-first learner presentation | In progress | Every experience has a meaningful invitation, action/creation, and reviewable demonstration; narrative is never the default container. |
| Canonical investigation to printable, interaction, and record | Present, not end-to-end verified | One adapted canonical supplies the screen and field dossier; the learner preserves an individual contribution; journal mastery, portfolio history, and any credit all reference that learner's evidence. Standards remain internal. |
| Resource Router with rights-aware use | Partial | Provider result includes item URL, rights, attribution, access mode, age/type match, and availability; unknown rights means link only. |
| Outside games and game-building tools tied to curriculum | Partial | The Resource Router selects an approved playable game or builder, preserves provider terms, and brings the resulting work back as learner-owned evidence. Dear Adeline does not synthesize a replacement game. |
| Evidence-based mastery | In progress | Reflection records exposure; artifacts, scored demonstrations, or reviewed observations advance proficiency. |
| Traceable credit and graduation records | Partial | Credit points to evaluated evidence and cannot be sealed by generation, elapsed time, keywords, or a completion click. |
| Portfolio of accomplishments | Partial | Artifact is retrievable, owned by the learner, linked to concepts and any resulting credit, and visible to the parent. |
| Reading Nook with working shelf and reader | Partial | Add → shelf → start → reader → progress → reflection → reviewed record succeeds with one learner identity. |
| Daily Bread as a distinct Bible lesson | Present, not end-to-end verified | Deep Dive opens as a lesson; source text is sanitized; original-language/source distinctions are retained; credit requires evidence. |
| Original-language Scripture discipline | Partial | Source text, translation, interpretation, tradition, and uncertainty remain distinguishable and citations are never invented. |
| Ten-track coverage | Present | Track enum is identical across core, Brain, planner, UI, games, transcript, and database. |
| Production auth hardening | Partial | Student, parent, and admin route matrix is integration-tested; every student-ID endpoint enforces ownership. |
| Production readiness | Not verified | CI builds both frontends and runs the unskipped critical journeys against migrated Postgres and Redis. |

## Release rule

README feature status may say **Verified** only when its acceptance contract has
an enabled CI test. Until then use **Partial**, **Prototype**, **Present**, or
**Planned**. This prevents documentation from becoming a second fictional app.

## Automated acceptance coverage (December 2026)

These are bounded acceptance checks, not blanket verification of the entire product.
The mounted externally accessible API and migrated PostgreSQL are tested with
synthetic, signed identities; selected journeys also rebind real disposable Redis.

| Journey with enabled CI coverage | Evidence and boundary |
|---|---|
| Family classroom, private records, portfolio, evidence-to-credit | `adeline-brain/tests/test_family_journey.py` exercises shared instructions, individual evidence, mastery gates, persistence and retries. Not a live AI quality or browser test. |
| Curriculum library and cross-unit review | Same file: learner-scoped read-only coverage and due objectives backed by current evaluated learner evidence. Not full coverage of every official standard. |
| Student project and review writes | `tests/test_projects_api.py`, `tests/test_spaced_repetition.py`: real account roles, rejected cross-learner submissions, persistent journal/card rows and no automatic credits. Self-rated SM-2 cards remain distinct from demonstrated mastery. |
| Bookshelf and conversation | `tests/test_e2e_bookshelf.py`, `tests/test_conversation_api.py`: route/provider-boundary behavior and authentication; durable reading/checkpoint and chat flows in `test_family_journey.py`. External library availability, live model output and signed-in browser flow still separate. |
| Research provenance and retrieval | Restored Witness and parser/Sefaria tests; isolated real pgvector duplicate/source-type tests. A retrieval threshold measures relevance; it does not prove semantic entailment or accuracy. |
| Built learner browser | `.github/workflows/browser-acceptance.yml` runs a real standalone build, FastAPI, disposable Postgres/Redis and Chromium across registration, private draft, unrelated-account denial and logout/relogin. No paid generation or parent sign-in. |
| Formative interactions | `tests/test_genui_callback.py` verifies actual database records, ownership, privacy-preserving telemetry, failed-write reporting and no unverified mastery or transcript credit. |

### Production learner acceptance, 2026-12-29

A permissioned synthetic learner signed in on the real domain. The library
reported ten tracks and 2,712 available objectives/concepts, not a guarantee
that every standard is covered. The fractions reference classroom opened; an
explicitly labeled **unsubmitted** question draft survived a reload and was
cleared, with cleanup verified after a second reload. Saved work and credit
were shown separately in the portfolio; some existing records had no linked
curriculum target. Family Room, Reading Nook, and the opportunities board
loaded. Opportunity results were directory links, not verified open applications.
No answers, grades, credits, or real student work were submitted or changed.
Daily Bread opened but incorrectly claimed source availability when no Hebrew
was displayed; the source/retry/label repair must be tested on the live domain.
This smoke test does not verify the complete parent or instructional journey.

Do not promote the production-readiness row without live signed-in acceptance, real
provider calibration, recovery evidence, and appropriate educational validation.
