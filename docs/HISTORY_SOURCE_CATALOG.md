# The History Between the Lines source catalog

The reviewed historical source links are stored in Postgres by the
`20261226_history_source_catalog` migration. This is a link catalog, not
copied archival text or fabricated vector embeddings. The existing resource
router reads matching topic packs for Truth & History, Justice & Changemaking,
and Government & Economics. The 24 initial records cover 12 investigations;
22 are item-level primary-source records and two are clearly labeled contextual
reading/finding-aid links. All links are stored with dates, creators/issuers,
identifiers, hosting archives, evidence limits, rights caution and investigation
prompts. The date of review is December 26, 2026.

The linked archive may include historical slurs, disturbing testimony or
sensitive context. Parents should select non-graphic excerpts and avoid role-play
as victims or perpetrators. Separate contemporary testimony, official claims,
retrospective recollection and later interpretation. Government documents
establish what officials recorded, not that their claims were correct.

No full copyrighted documents, modern translations, images, personal medical
records, student records from the live app, or embeddings are imported.
Existing Hippocampus entries are not altered. The archive router gives narrowly
matched item-level records priority and distinguishes contextual links from
primary evidence. Missing catalog data is treated as a provider failure.

Future additions should be appended via a new migration; use stable IDs,
verified item links and original metadata summaries. Update topic aliases where
needed and increment the resource-router cache version when routing changes.

## Bounded learner-visible source excerpts

The catalog remains a link-and-description store. Separately, the classroom
resource projection now attaches two short, public-domain primary-source
passages when their exact reviewed catalog identity, URL and provenance match:

| Record | Checked text and provenance |
| --- | --- |
| Cherokee Phoenix, printed May 6, 1828 | Article 1, first sentence, [Western Carolina University transcription](https://www.wcu.edu/library/DigitalCollections/CherokeePhoenix/Vol1/no11/cherokee-laws-page-1-column-1b.html). The surrounding text distinguishes common territory from individual improvements; the excerpt alone is not the complete legal system. |
| Treaty of Holston, July 2, 1791 | Article VII, [Oklahoma State University transcription](https://treaties.okstate.edu/treaties/treaty-with-the-cherokee-1791-0029), independently cross-checked against [7 Stat. 40 (GovInfo)](https://www.govinfo.gov/content/pkg/STATUTE-7/pdf/STATUTE-7.pdf#page=54). Article IV supplies the cession/boundary context. Written guarantees do not establish their fulfillment. |

These are historical words, not the archive's modern editorial summaries or a
modern translation. Both were checked on December 30, 2026. The learner sees
the actual excerpt, its locator, rights basis, original link and existing
claim boundary, separately from the catalog's metadata. Only attached source
IDs receive this supplement; older saved scenes and student work are not
rewritten. Ordinary source links still display metadata only.

The authoring and quality-review model inputs remain link metadata for these
records. Saved materials may be available to later coaching as scene context;
this addition does **not** establish that a provider independently read the
original document or verified a historical claim. No live external document
fetching, full-text ingestion, source-use schema change, or paid generation
was added. Existing metadata quote validation, source-inspection, and
participant-comparison requirements remain in force. An owner/teacher must
still inspect the complete record and actual generated lesson before accepting
instructional quality. Test the learner projection and mismatched provenance
controls in `tests/test_reviewed_source_excerpts.py`, the existing source
acceptance suite, and the classroom player resource rendering test.

