"""Read-only curriculum library over reviewed standards and existing concepts.

The index is a presentation taxonomy, never a new mastery graph or a lesson count.
Only actual catalog identifiers are passed to the classroom engine.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict

from app.curriculum.progression_placement import reviewed_placements
from app.curriculum.classroom import CLASSROOM_VERSION

TRACK_NAMES = {
    "CREATION_SCIENCE": "Science & Creation",
    "HEALTH_NATUROPATHY": "Health & Natural Medicine",
    "HOMESTEADING": "Land & Self-Sufficiency",
    "GOVERNMENT_ECONOMICS": "Civics & Economics",
    "JUSTICE_CHANGEMAKING": "Justice & Social Change",
    "DISCIPLESHIP": "Faith & Character",
    "TRUTH_HISTORY": "History & Truth",
    "ENGLISH_LITERATURE": "Language & Literature",
    "APPLIED_MATHEMATICS": "Real-World Mathematics",
    "CREATIVE_ECONOMY": "Creative Economy",
}
ASSIGNABLE = ("VERIFIED_IDENTITY", "VERIFIED_SUBSKILL", "CONTEXTUAL")
MATH = {
    "N": "Numbers & Operations", "A": "Algebra & Patterns",
    "GM": "Geometry & Measurement", "G": "Geometry", "2D": "Plane Geometry",
    "3D": "Solid Geometry", "D": "Data & Probability", "DA": "Data Analysis & Statistics",
    "F": "Functions", "P": "Probability", "PR": "Probability",
}
SCIENCE = {
    "PS1": "Matter & Chemical Reactions", "PS2": "Forces & Motion",
    "PS3": "Energy", "PS4": "Waves & Information",
    "LS1": "Living Things & Their Structures", "LS2": "Ecosystems",
    "LS3": "Heredity & Variation", "LS4": "Biological Change & Diversity",
    "ESS1": "Earth, Space & the Universe", "ESS2": "Earth Systems",
    "ESS3": "Earth & Human Activity", "ETS1": "Engineering Design",
}
ELA = {
    "1": "Listening & Speaking", "2": "Reading & Writing Foundations",
    "3": "Critical Reading & Writing", "4": "Vocabulary",
    "5": "Language & Grammar", "6": "Research",
    "7": "Multimodal Literacy", "8": "Independent Reading & Writing",
}
SOCIAL_COURSES = {
    "AWH": "Ancient World History", "WH": "World History", "USH": "United States History",
    "USG": "United States Government", "OKH": "Oklahoma History",
    "WG": "World Geography", "E": "Economics", "PFL": "Personal Finance",
}
MATH_COURSES = {
    "PA": "Pre-Algebra", "A1": "Algebra I", "A2": "Algebra II",
    "G": "Geometry", "PC": "Precalculus", "S": "Statistics",
}
BANDS = {"k2": (0, 2), "35": (3, 5), "68": (6, 8), "912": (9, 12)}


def library_item_id(target: str) -> str:
    return "library-" + hashlib.sha256(target.encode()).hexdigest()[:32]


def grade_label(grade: int) -> str:
    return "Pre-K" if grade == -1 else "Kindergarten" if grade == 0 else f"Grade {grade}"


def _band_range(band: str) -> tuple[int, int] | None:
    known = BANDS.get(band.lower().replace("-", ""))
    if known:
        return known
    if re.fullmatch(r"(?:PK|K|\d{1,2})\s*[-–]\s*(?:K|\d{1,2})", band, re.I):
        lo, hi = re.split(r"\s*[-–]\s*", band.upper())
        start = -1 if lo == "PK" else 0 if lo == "K" else int(lo)
        end = 0 if hi == "K" else int(hi)
        if -1 <= start <= end <= 12:
            return start, end
    return None


def _chapter(row: dict) -> str:
    subject = row["subject"]
    if row["kind"] == "concept":
        return "Dear Adeline Investigations"
    if row["review_status"] == "CONTEXTUAL":
        return "Contextual Studies"
    # Reviewed lane preserves the source objective's course/strand even when the
    # historic compound ID has an old grade allocation. Use readable group names,
    # not invented mandatory prerequisite sequences.
    parts = row["lane"].split(":")
    prefix = parts[1].upper() if len(parts) > 1 else ""
    strand = parts[2].upper() if len(parts) > 2 else ""
    if subject == "Mathematics":
        topic = MATH.get(strand, "Other Mathematics Topics")
        course = MATH_COURSES.get(prefix)
        return f"{course} · {topic}" if course and topic != "Other Mathematics Topics" else course or topic
    if subject == "Science":
        # Codes may be e.g. 5.PS3.1 or HS.PS3.1. Do not guess if no reviewed strand.
        for value in (strand, str(row.get("strand", "")).upper()):
            match = re.match(r"^(PS[1-4]|LS[1-4]|ESS[1-3]|ETS1)(?:\b|[.-])", value)
            if match:
                return SCIENCE[match.group(1)]
        return "Other Science Topics"
    if subject == "English Language Arts":
        return "Reading & Writing Foundations" if prefix == "SUBSKILL" else ELA.get(strand, "Other Language Arts Topics")
    if subject == "Social Studies":
        return SOCIAL_COURSES.get(prefix, {
            "GOVERNMENT_ECONOMICS": "Civics, Communities & Economics",
            "JUSTICE_CHANGEMAKING": "Justice, Citizenship & Society",
            "CREATIVE_ECONOMY": "Economics & Enterprise",
        }.get(row["track"], "History, Geography & Society"))
    if subject == "Health":
        return "Health & Wellbeing"
    return subject or "Other Topics"


def _title(description: str) -> str:
    # Keep the actual objective, not AI-generated topic wording or generic lesson hooks.
    clean = " ".join(description.split())
    clean = re.sub(r"^(?:Students will(?: be able to)?|The student will|Learners will)\s+", "", clean, flags=re.I)
    if len(clean) > 120:
        clean = clean[:117].rsplit(" ", 1)[0] + "…"
    return clean[:1].upper() + clean[1:] if clean else "Curriculum objective"


def prepare_rows(standards, concepts) -> list[dict]:
    review = reviewed_placements()
    result = []
    seen = set()
    for record in standards:
        r = dict(record)
        if r["track"] not in TRACK_NAMES or r["review_status"] not in ASSIGNABLE or not r["terminal"]:
            continue
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        r.update(kind="standard", title=_title(r["description"]), grade_min=r["grade"], grade_max=r["grade"],
                 grade_label=grade_label(r["grade"]), course=(review.get(r["id"]) or {}).get("course", ""))
        r["chapter"] = _chapter(r)
        result.append(r)
    for record in concepts:
        r = dict(record)
        if r["track"] not in TRACK_NAMES or r["id"] in seen:
            continue
        seen.add(r["id"])
        band = _band_range(r["grade_band"])
        r.update(kind="concept", subject="Dear Adeline", review_status="LOCAL_CONCEPT",
                 grade_min=band[0] if band else None, grade_max=band[1] if band else None,
                 grade_label=f"{grade_label(band[0])} – {grade_label(band[1])}" if band else "Flexible level",
                 grade=None, course="", lane="", ordinal=0, source_title="Dear Adeline curriculum",
                 source_url="", source_version="")
        r["chapter"] = _chapter(r)
        result.append(r)
    return result


async def catalog_rows(conn) -> list[dict]:
    standards = await conn.fetch(
        """SELECT code AS id, description, track, subject, grade, strand, "gradeBand" AS grade_band,
                  "progressionLane" AS lane, "progressionOrdinal" AS ordinal,
                  "progressionReviewStatus" AS review_status, "progressionIsTerminal" AS terminal,
                  "progressionSourceTitle" AS source_title, "progressionSourceUrl" AS source_url,
                  "progressionSourceVersion" AS source_version
           FROM "OASStandard" WHERE "progressionIsTerminal" AND "progressionReviewStatus"=ANY($1::text[])""",
        list(ASSIGNABLE),
    )
    concepts = await conn.fetch(
        """SELECT id,title,description,track::text,"gradeBand" AS grade_band,"standardCode" AS standard_code
           FROM "CurriculumConcept" """
    )
    return prepare_rows(standards, concepts)


def filter_catalog(rows: list[dict], grade: int | None, query: str) -> list[dict]:
    words = query.casefold().split()
    matches = []
    for row in rows:
        if grade is not None and (row["grade_min"] is None or not row["grade_min"] <= grade <= row["grade_max"]):
            continue
        haystack = " ".join(str(row.get(key) or "") for key in
                            ("title", "description", "subject", "chapter", "id", "course", "grade_label"))
        haystack = (haystack + " " + TRACK_NAMES[row["track"]]).casefold()
        if all(word in haystack for word in words):
            matches.append(row)
    return matches


def catalog_page(rows: list[dict], grade: int | None, query: str, track: str, chapter: str, page: int, page_size: int) -> dict:
    matches = filter_catalog(rows, grade, query)
    groups: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in matches:
        groups[row["track"]][row["chapter"]] += 1
    tracks = [
        {"id": key, "title": title, "count": sum(groups[key].values()),
         "chapters": [{"title": ch, "count": count} for ch, count in sorted(groups[key].items())]}
        for key, title in TRACK_NAMES.items()
    ]
    selected = [row for row in matches if (not track or row["track"] == track)
                and (not chapter or row["chapter"] == chapter)]
    selected.sort(key=lambda row: (
        list(TRACK_NAMES).index(row["track"]), row["chapter"],
        row["grade_min"] if row["grade_min"] is not None else 99,
        row.get("lane", ""), row.get("ordinal", 0), row["title"].casefold(), row["id"],
    ))
    # Opening the table of contents is not a lesson request; no giant payload.
    visible = selected[(page - 1) * page_size:page * page_size] if track or chapter or query else []
    return {"tracks": tracks, "catalog_count": len(rows), "match_count": len(selected), "page": page,
            "page_size": page_size, "items": [public_entry(row) for row in visible]}


def public_entry(row: dict) -> dict:
    keys = ("id", "title", "description", "kind", "track", "subject", "chapter", "grade",
            "grade_label", "review_status", "source_title", "source_url", "source_version")
    return {**{key: row.get(key) for key in keys}, "item_id": library_item_id(row["id"])}


async def annotate_progress(conn, student_id: str, entries: list[dict]) -> None:
    if not entries:
        return
    ids = [entry["id"] for entry in entries]
    states = await conn.fetch(
        """SELECT s."skillId",s.status FROM "StudentSkillState" s
           JOIN "EvidenceAttempt" a ON a.id=s."lastEvidenceId" AND a."studentId"=s."studentId"
           JOIN "EvidenceEvaluation" ev ON ev."attemptId"=a.id AND ev."skillId"=s."skillId" AND ev.result=s.status
           WHERE s."studentId"=$1 AND s."skillId"=ANY($2::text[])""",
        student_id, ids,
    )
    status = {r["skillId"]: r["status"] for r in states}
    saved = await conn.fetch(
        """SELECT "planItemId", "metadataJson"->'request'->'targets' AS targets,
                  "metadataJson"->>'phase' AS phase
           FROM "StudentExperience" WHERE "studentId"=$1 AND "metadataJson"->>'format_version'=$2
             AND "metadataJson"->'request'->'targets' ?| $3::text[]
             AND "metadataJson"->>'phase' IN ('planned','building','ready','failed')
           ORDER BY CASE WHEN "metadataJson"->>'phase'='ready' THEN 0 ELSE 1 END,
                    "updatedAt" DESC, id""",
        student_id, CLASSROOM_VERSION, ids,
    )
    found = {}
    for row in saved:
        key = row["planItemId"]
        if not key.startswith(CLASSROOM_VERSION + ":"):
            continue
        targets = row["targets"]
        if isinstance(targets, str):
            targets = json.loads(targets)
        if not isinstance(targets, list):
            continue
        for ident in targets:
            if isinstance(ident, str) and ident in ids:
                found.setdefault(ident, {"item_id": key[len(CLASSROOM_VERSION) + 1:], "phase": row["phase"]})
    foundations = await conn.fetch(
        """WITH edges AS (
             SELECT "toStandardId" AS target,"fromStandardId" AS foundation FROM "OASStandardRelation"
             WHERE "relationType"='PREREQUISITE_FOR' AND "reviewStatus"='VERIFIED'
             UNION SELECT "conceptId","prerequisiteId" FROM "CurriculumConceptPrerequisite"
             WHERE "reviewStatus" IN ('INTERNAL_CURATED','VERIFIED')
           )
           SELECT r.target, COUNT(*) AS missing FROM edges r
           WHERE r.target=ANY($2::text[])
             AND NOT EXISTS (SELECT 1 FROM "StudentSkillState" s
                 JOIN "EvidenceAttempt" a ON a.id=s."lastEvidenceId" AND a."studentId"=s."studentId"
                 JOIN "EvidenceEvaluation" ev ON ev."attemptId"=a.id AND ev."skillId"=s."skillId" AND ev.result=s.status
                 WHERE s."studentId"=$1 AND s."skillId"=r.foundation
                 AND s.status IN ('demonstrated','secure'))
           GROUP BY r.target""",
        student_id, ids,
    )
    missing = {r["target"]: int(r["missing"]) for r in foundations}
    for entry in entries:
        ident = entry["id"]
        entry.update(progress=status.get(ident, "not_started"), saved_lesson=found.get(ident),
                     missing_foundations=missing.get(ident, 0))


async def library_target(conn, target: str) -> dict | None:
    standards = await conn.fetch(
        """SELECT code AS id, description, track, subject, grade, strand, "gradeBand" AS grade_band,
                  "progressionLane" AS lane, "progressionOrdinal" AS ordinal,
                  "progressionReviewStatus" AS review_status, "progressionIsTerminal" AS terminal,
                  "progressionSourceTitle" AS source_title, "progressionSourceUrl" AS source_url,
                  "progressionSourceVersion" AS source_version
           FROM "OASStandard" WHERE code=$1 AND "progressionIsTerminal" AND "progressionReviewStatus"=ANY($2::text[])""",
        target, list(ASSIGNABLE),
    )
    concepts = await conn.fetch(
        'SELECT id,title,description,track::text,"gradeBand" AS grade_band,"standardCode" AS standard_code FROM "CurriculumConcept" WHERE id=$1',
        target,
    )
    rows = prepare_rows(standards, concepts)
    return public_entry(rows[0]) if rows else None
