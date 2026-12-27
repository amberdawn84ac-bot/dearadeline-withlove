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
