# Visual notebook rollout

Baseline: main ba80941e1e8f43a2dd46404860a61cd6e719bf35. Existing v6
authoring already requires meaningful representations, has ten track recipes,
bounded native models, staged reveal, speech and independent evidence gates.
The classroom renderer still presents most notes as separate white cards;
the sealed-air model has numeric outputs but no spatial picture; the dashboard
uses a desktop sidebar at intermediate widths. Existing tests cover reveal,
fractions, signed charts, draft isolation and required responses.

Scope: presentation-only extension of the existing classroom pipeline, usable
with saved lessons of any track; no new provider calls, cache revision,
database mutation, curriculum identity, source inference, grading or parallel
lesson generator. New visual layout must never disclose unrevealed elements
or replace authored labels with guessed content. Original reading, evidence,
review, source materials and existing activity requirements remain available.

## Scope delivered and gate status

- Existing native figures are presented within a field-notebook layout; equal
  partitions and layer sketches use deterministic SVG geometry and exact
  labels; the air-volume lab draws a fixed quantity of dots with proportional
  chamber width. The existing model still owns pressure and trial evaluation.
- Notebook, reading, and guided presentation modes share a lesson, response
  editor, narration and required-attempt gates. Print is available after staged
  reveals and excludes account controls, chat and response fields by scope;
  source links remain with notes. The public sample uses the same renderer.
- No schema, backend, storage, prompt revision, or model-provider behavior
  changed. This is not a new generated-illustration author, new simulations
  across ten disciplines, or family-canonical renderer rewrite. Old text-only
  lessons still need better authored representations; they are not relabelled
  as illustrated lessons. No new factual claims are inferred from text.
- Existing targeted tests (43) passed; added tests bring focused suite to 55.
  Full UI suite: 67 files / 451 tests passed. These are synthetic software
  checks, not teacher review of actual generated instruction. Core build,
  TypeScript and frontend lint passed. Next build compiled and type-checked,
  generated static pages, then exited nonzero with a Next.js security advisory
  on the existing dependency. No advisory workaround or dependency update was
  applied. Independent review prompted fixes to print expansion, substantive
  visuals only, layer label alignment, and syringe geometry.
- Browser acceptance not evaluated: local dev server failed on network
  interface access; installed Chromium launcher had no executable. Production
  release remains blocked until a clean build, CI, and deployed verification.
  No paid generation or real student access occurred. No database migration or
  recovery step is needed for this presentation-only patch.

Preview follow-up: Vercel built the first candidate successfully, but its
canonical-origin middleware redirected even the public sample to production.
The preview-only exact /sample-lesson exception preserves all production and
protected route redirects; an isolated middleware test covers these boundaries.
This does not permit preview sessions or real student access.
