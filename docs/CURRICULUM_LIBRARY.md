# Curriculum Library

The authenticated table of contents at `/dashboard/library` is a read-only view of the existing ten-track curriculum. It includes terminal VERIFIED_IDENTITY, VERIFIED_SUBSKILL, and CONTEXTUAL objectives and local CurriculumConcept entries. Historical records, containers and support-only mappings remain in the database but are excluded from assignable topics. Counts are objectives and concepts, not prebuilt lessons.

- Search and filter by grade (Pre-K to 12), subject and chapter; pages of 24.
- Chapter labels organize reviewed source lanes for browsing, not new prerequisite rules.
- Catalog responses never include another learner's work. Scoped learner responses indicate their own skill status, saved classroom, and unmet verified prerequisites.
- Opening a target resolves the real catalog identifier and an immutable item ID. Generating a lesson is an explicit action through the existing classroom engine. General catalog reads and target resolution never invoke a generation provider.
- Parents can begin an existing multi-age family unit from a selected topic; learners can reopen their own previously saved classroom or plan a target-linked lesson.
- Local subskills, contextual curriculum and concepts are not represented as identical published objectives.

Next work: curated titles/chapters based on actual source documents, more pedagogy-specific visual components, visual lesson quality evaluation, and original learning games. This release does not pre-author thousands of lessons or replace the mastery graph.
