"""Catalog integrity and allocation audit, not a claim of curriculum sufficiency."""
from collections import Counter
from app.services.curriculum_library import ASSIGNABLE, TRACK_NAMES, _band_range, grade_label


def coverage_report(standards, concepts, gaps):
    """One cell per track/grade; flexible concepts are not credited to every grade."""
    cells = {(track, grade): Counter() for track in TRACK_NAMES for grade in range(-1, 13)}
    flexible = Counter()
    invalid = Counter()
    categories = Counter()
    for row in standards:
        track, grade, status = row["track"], row["grade"], row["review_status"]
        if not row["terminal"]:
            categories["containers"] += 1
            continue
        if track not in TRACK_NAMES or (track, grade) not in cells:
            invalid["standards"] += 1
            continue
        cell = cells[track, grade]
        if status in ASSIGNABLE:
            key = {"VERIFIED_IDENTITY": "published", "VERIFIED_SUBSKILL": "subskills", "CONTEXTUAL": "contextual"}[status]
            cell[key] += 1
            if not (row["source_title"] and row["source_url"] and row["source_version"]):
                cell["missing_source_metadata"] += 1
        else:
            cell["not_assignable"] += 1
    for row in concepts:
        track = row["track"]
        if track not in TRACK_NAMES:
            invalid["concepts"] += 1
            continue
        band = _band_range(row["grade_band"] or "")
        if not band:
            flexible[track] += 1
            continue
        for grade in range(band[0], band[1]+1):
            cells[track, grade]["local"] += 1
    tracks = []
    for track, name in TRACK_NAMES.items():
        grades = []
        for grade in range(-1, 13):
            cell = cells[track, grade]
            grades.append({
                "grade": grade, "label": grade_label(grade),
                **{key: cell[key] for key in ("published","subskills","contextual","local","not_assignable","missing_source_metadata")},
                "no_allocated_objective": not any(cell[k] for k in ("published","subskills","contextual","local")),
            })
        tracks.append({"id": track, "title": name, "flexible_concepts": flexible[track], "grades": grades})
    return {
        "tracks": tracks,
        "unallocated_or_unknown_track": dict(invalid),
        "nonterminal_containers": categories["containers"],
        "dangling_reviewed_edges": int(gaps),
        "scope": "Catalog entries and current metadata only. A cell with entries is not proof of complete standards coverage, sequence validity, lesson quality, or learner mastery.",
    }


async def audit_catalog(conn):
    standards = await conn.fetch('''SELECT track,grade,"progressionReviewStatus" AS review_status,
        "progressionIsTerminal" AS terminal,"progressionSourceTitle" AS source_title,
        "progressionSourceUrl" AS source_url,"progressionSourceVersion" AS source_version
        FROM "OASStandard"''')
    concepts = await conn.fetch('SELECT track::text,"gradeBand" AS grade_band FROM "CurriculumConcept"')
    gaps = await conn.fetchval('''SELECT count(*) FROM (
        SELECT 1 FROM "CurriculumConceptPrerequisite" e
          LEFT JOIN "CurriculumConcept" a ON a.id=e."conceptId"
          LEFT JOIN "CurriculumConcept" b ON b.id=e."prerequisiteId"
          WHERE e."reviewStatus" IN ('INTERNAL_CURATED','VERIFIED') AND (a.id IS NULL OR b.id IS NULL)
        UNION ALL
        SELECT 1 FROM "OASStandardRelation" e
          LEFT JOIN "OASStandard" a ON a.code=e."fromStandardId"
          LEFT JOIN "OASStandard" b ON b.code=e."toStandardId"
          WHERE e."reviewStatus"='VERIFIED' AND e."relationType"='PREREQUISITE_FOR'
              AND (a.code IS NULL OR b.code IS NULL)
    ) gaps''')
    return coverage_report(standards, concepts, gaps)
