# Visual-first teaching (slice 2)

The existing lesson author and player now support original native number lines, equal-area fraction strips, ordered process diagrams, and chronological BCE/CE timelines, in addition to sourced images, tables, cross-sections, and installed activities. The chart renderer uses a true signed scale, shows exact values and full labels, and never draws a nonzero bar for zero. Figure layouts work with touch and keyboard and do not depend on animation. Text alternatives remain visible, and staged reveals preserve hidden material.

New authoring selects a representation and explains its pedagogical reason on explain briefs. Math/science must include at least one actual visual explanation or supported model; a textual worked example can still suit other objectives. The authoring validator rejects a missing planned representation, invalid numeric domains, and uncited planned timelines. The review receives the actual visual data and checks content alignment and accuracy. This is not proof of accuracy for every generated lesson: numeric domains are validated; source claims and conceptual correctness still require review. Existing saved classrooms and plans retain their version, and the runtime capability fingerprint changes new canonical reuse.

The reference lesson `/dashboard/lesson/reference-visual-fractions` is an original, hand-authored four-scene lesson on the actual grade-three Oklahoma objective MATHEM_G3_3.N.3.4. It opens through the normal saved classroom route without authoring calls, keeps independent-check answers private, and stores attempts separately per learner. It is available from the learner Curriculum Library. Tutor and evidence assessment are still existing services and may call a model.

Next after the energy lab below: additional code-owned manipulatives, richer source-based diagrams, and curriculum-specific visual authoring acceptance with actual provider outputs. Optional narrated animation and games remain later work, not implied by this release.


## Slice 3 — Mechanical energy family lab

The code-owned `energy_ramp` mechanism is available to the existing authoring and classroom player across all ten tracks. It models a sled released from rest from 0.5–5 m, with mass 0.5–10 kg, descent 0–100% and a prescribed thermal share of 0–80% of the released gravitational energy. The learner can measure the change in potential, kinetic and thermal energy, speed, and the total accounted energy. Both the UI and server use g = 9.8 m/s². The server accepts only bounded numeric inputs and recomputes saved trials; predictions, observations, and learner identity use the existing evidence workflow. This is an illustrative energy-accounting model, not a coefficient-of-friction, collision, timing or force simulator.

The original family reference lab `/dashboard/lesson/reference-energy-ramp` is linked from the learner Curriculum Library. It uses a first attempt, visual energy accounts, controlled trials and a fresh independent comparison. It opens without authoring model calls and integrates Creation Science and Applied Mathematics. It is a concept exploration without an asserted official standard ID or automatic credit. The new capability fingerprint prevents incompatible canonical reuse; no migrations or resets are needed.


## Slice 4 — Electric circuits and equivalent fractions

Two additional deterministic mechanisms extend the authoring contract to sixteen activities (the curriculum still has ten tracks).

- `dc_circuit`: virtual ideal voltage source (1–12 V), two ideal resistors (10–100 Ω), series/parallel topology and source-path switch. The server computes connected-load resistance, current in the source and each resistor, voltage drops, and power. The open switch interrupts current but the ideal source retains its voltage. A schematic and labeled measurements change with the inputs. This is an ideal steady-state model, not real wiring instructions or a model of equipment ratings, temperature or transients.
- `fraction_compare`: two equal-sized wholes, each divided into 1–12 equal parts and shading 0 to the denominator. The browser clamps shading atomically when reducing a denominator; the server rejects invalid partition counts. A common denominator and integer equivalents provide exact comparisons.

Both use prediction-before-exploration, learner-owned recorded trials and observations, server-side recomputation, private independent checks, and existing reviewed-evidence policies. Authoring may select them across all ten tracks when pedagogically appropriate. The original ready-to-open family labs `/dashboard/lesson/reference-electric-circuit` and `/dashboard/lesson/reference-fraction-equivalence` are linked from the learner Curriculum Library. They are concept explorations, not claims of complete official-standard coverage or automatic credit. The reference registry removes the growing conditional branches and keeps all existing reference IDs, scopes and sources stable. No database migration or reset.
