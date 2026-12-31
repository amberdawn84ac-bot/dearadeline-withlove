"""Catalog integrity and allocation audit, not a claim of curriculum sufficiency."""
from collections import Counter
from functools import lru_cache
import json
import logging
from pathlib import Path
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
        "scope": "Catalog entries and current grade allocations only (a grade-band source may be assigned to one representative grade). A cell with entries is not proof of complete standards coverage, sequence validity, lesson quality, or learner mastery.",
    }


@lru_cache(maxsize=1)
def shipped_source_baseline():
    """Only objective definitions anchored to the repository's reviewed source snapshots."""
    path = Path(__file__).resolve().parents[2] / "data" / "seeds" / "oas_to_8track.json"
    rows = json.loads(path.read_text())["mappings"]
    baseline = {}
    for row in rows:
        source = row.get("source_record")
        if not source or row.get("authored_subskill") or not source.get("sha256"):
            continue
        node = row.get("standard_node") or row.get("neo4j_node")
        identity = node["properties"]["id"]
        baseline[identity] = {"subject":row["subject"], "track":row["track"], "grade":row["grade"],
                              "version":source.get("version"), "sha256":source["sha256"]}
    return baseline


def compare_source_baseline(expected, standards):
    actual = {row["id"]: row for row in standards}
    grouped = {}
    missing = []
    changed = []
    # An exact ID match is not evidence that the objective can be assigned.
    # These categories are mutually exclusive and account for every present ID.
    statuses = {key: [] for key in ("nonterminal", "invalid_allocation", "not_assignable",
                                    "assignable_missing_source_metadata", "assignable_with_source_metadata")}
    for identity, source in expected.items():
        subject = source["subject"]
        summary = grouped.setdefault(subject, {"expected":0,"present":0,"missing":0,"allocation_differences":0})
        summary["expected"] += 1
        row = actual.get(identity)
        if row is None:
            summary["missing"] += 1
            missing.append(identity)
        else:
            summary["present"] += 1
            if (row["track"], row["grade"]) != (source["track"], source["grade"]):
                summary["allocation_differences"] += 1
                changed.append(identity)
            if not row["terminal"]:
                key = "nonterminal"
            elif row["track"] not in TRACK_NAMES or row["grade"] not in range(-1, 13):
                key = "invalid_allocation"
            elif row["review_status"] not in ASSIGNABLE:
                key = "not_assignable"
            elif not (row["source_title"] and row["source_url"] and row["source_version"]):
                key = "assignable_missing_source_metadata"
            else:
                key = "assignable_with_source_metadata"
            statuses[key].append(identity)
    return {
        "available": bool(expected),
        "expected": len(expected),
        "present": len(expected)-len(missing),
        "missing": len(missing),
        "allocation_differences": len(changed),
        "subjects": [{"subject":subject, **summary} for subject, summary in sorted(grouped.items())],
        "sample_missing_ids": sorted(missing)[:20],
        "sample_changed_ids": sorted(changed)[:20],
        "present_status": {key: len(ids) for key, ids in statuses.items()},
        "sample_present_status_ids": {key: sorted(statuses[key])[:20] for key in
                                      ("invalid_allocation", "not_assignable", "assignable_missing_source_metadata")},
        "scope": "Exact identifiers anchored to the repository's reviewed primary-source snapshots; not a fresh external standards review. The status breakdown reports catalog eligibility and metadata presence, not verified source contents, learner mastery, earned credits, or graduation eligibility.",
    }


async def audit_catalog(conn):
    standards = await conn.fetch('''SELECT code AS id,track,grade,"progressionReviewStatus" AS review_status,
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
    report = coverage_report(standards, concepts, gaps)
    try:
        report["source_baseline"] = compare_source_baseline(shipped_source_baseline(), standards)
    except (OSError, ValueError, KeyError, TypeError):
        logging.getLogger(__name__).warning("Reviewed source baseline unavailable", exc_info=True)
        report["source_baseline"] = compare_source_baseline({}, standards)
    return report
