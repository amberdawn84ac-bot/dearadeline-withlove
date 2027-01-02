"""Curriculum records: explicit progression, append-only evidence and character."""

import json
import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.api.middleware import get_current_user_id, verify_household_access, verify_student_access
from app.config import get_db_conn
from app.connections.family_unit_store import family_unit_store
from app.schemas.api_models import Track
from app.services.investigation_sequence import SequenceRequest, plan_investigation

router = APIRouter(prefix="/curriculum", tags=["curriculum"])


def _record(row) -> dict:
    result = dict(row)
    for key in (
        "content",
        "rolePreferences",
        "persistentTraits",
        "visualData",
        "sources",
        "perspectives",
        "omittedPerspectives",
        "conflictingEvidence",
    ):
        if isinstance(result.get(key), str):
            result[key] = json.loads(result[key])
    return result


class UnitExperience(BaseModel):
    canonical_topic: str = Field(min_length=1, max_length=1000)
    track: Track


class UnitRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    experiences: list[UnitExperience] = Field(min_length=1, max_length=50)




@router.post("/households/{household_id}/units/plan")
async def plan_family_unit(household_id: str, body: SequenceRequest, _: str = Depends(verify_household_access)):
    """Preview an ordered outline; queueing it uses the ordinary unit endpoint."""
    from app.curriculum.teaching_hold import require_unreviewed_teaching_open as require_teaching_open

    require_teaching_open()
    from app.api.spaces import _parse_json_response, _space_turn_llm
    conn = await get_db_conn()
    try:
        learners = await conn.fetch('SELECT "gradeLevel" FROM "User" WHERE "parentId"=$1 AND role=\'STUDENT\'', household_id)
    finally:
        await conn.close()
    try:
        return await plan_investigation(body, [dict(r) for r in learners], _space_turn_llm, _parse_json_response)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The sequence could not be prepared. Your current unit is unchanged; try again.") from exc


@router.get("/households/{household_id}/unit")
async def current_unit(household_id: str, _: str = Depends(verify_household_access)):
    return {
        "current": await family_unit_store.current(household_id),
        "upcoming": await family_unit_store.upcoming(household_id),
    }


@router.post("/households/{household_id}/units")
async def enqueue_unit(
    household_id: str, body: UnitRequest, _: str = Depends(verify_household_access)
):
    return await family_unit_store.enqueue(
        household_id,
        body.title,
        [
            {"canonical_topic": e.canonical_topic.strip(), "track": e.track.value}
            for e in body.experiences
        ],
    )


@router.post(
    "/households/{household_id}/units/{queue_id}/experiences/{experience_id}/complete"
)
async def complete_experience(
    household_id: str,
    queue_id: str,
    experience_id: str,
    _: str = Depends(verify_household_access),
):
    try:
        await family_unit_store.complete_experience(
            household_id, queue_id, experience_id
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"completed": True, "mastery_awarded": False}


@router.post("/households/{household_id}/units/{queue_id}/advance")
async def advance_unit(
    household_id: str, queue_id: str, _: str = Depends(verify_household_access)
):
    try:
        await family_unit_store.advance(household_id, queue_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"advanced": True}


class CharacterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    identity: str = Field(default="", max_length=2000)
    role_preferences: list[str] = Field(default_factory=list, max_length=20)
    persistent_traits: list[str] = Field(default_factory=list, max_length=20)
    visual_data: dict = Field(default_factory=dict)


@router.get("/students/{student_id}/character")
async def get_character(student_id: str, _: str = Depends(verify_student_access)):
    conn = await get_db_conn()
    try:
        row = await conn.fetchrow(
            'SELECT * FROM "StudentCharacter" WHERE "studentId"=$1', student_id
        )
        return _record(row) if row else None
    finally:
        await conn.close()


@router.put("/students/{student_id}/character")
async def save_character(
    student_id: str, body: CharacterRequest, _: str = Depends(verify_student_access)
):
    conn = await get_db_conn()
    try:
        await conn.execute(
            """INSERT INTO "StudentCharacter"("studentId",name,identity,"rolePreferences","persistentTraits","visualData")
            VALUES ($1,$2,$3,$4::jsonb,$5::jsonb,$6::jsonb) ON CONFLICT ("studentId") DO UPDATE SET
            name=EXCLUDED.name,identity=EXCLUDED.identity,"rolePreferences"=EXCLUDED."rolePreferences",
            "persistentTraits"=EXCLUDED."persistentTraits","visualData"=EXCLUDED."visualData","updatedAt"=NOW()""",
            student_id,
            body.name,
            body.identity,
            json.dumps(body.role_preferences),
            json.dumps(body.persistent_traits),
            json.dumps(body.visual_data),
        )
        return body.model_dump()
    finally:
        await conn.close()


class AttemptRequest(BaseModel):
    canonical_slug: str = Field(min_length=1, max_length=200)
    canonical_revision: str = Field(default="", max_length=200)
    lesson_id: str = Field(min_length=1, max_length=200)
    skill_id: str | None = None
    parent_attempt_id: str | None = None
    kind: Literal[
        "note",
        "artifact",
        "measurement",
        "source",
        "timeline",
        "real_world_action",
        "observation",
        "photo",
        "written_claim",
        "calculation",
        "failed_attempt",
        "revision",
    ]
    content: dict
    submission_key: str = Field(min_length=1, max_length=200)


@router.post("/students/{student_id}/evidence")
async def submit_evidence(
    student_id: str, body: AttemptRequest, _: str = Depends(verify_student_access)
):
    # Activity reports use a reserved namespace so the generic evidence
    # endpoint cannot forge the server-owned receipt or attachment target.
    if (body.canonical_slug == "everyday-learning"
            or body.submission_key.startswith("activity-report:")
            or body.lesson_id.startswith("activity-")):
        raise HTTPException(422, "Use the activity report endpoint for everyday learning.")
    conn = await get_db_conn()
    try:
        async with conn.transaction():
            if body.parent_attempt_id:
                parent = await conn.fetchrow(
                    'SELECT "studentId","canonicalSlug","lessonId" FROM "EvidenceAttempt" WHERE id=$1',
                    body.parent_attempt_id,
                )
                if (
                    not parent
                    or parent["studentId"] != student_id
                    or parent["canonicalSlug"] != body.canonical_slug
                    or parent["lessonId"] != body.lesson_id
                ):
                    raise HTTPException(
                        400,
                        "A revision must reference this learner and this experience.",
                    )
            row = await conn.fetchrow(
                """INSERT INTO "EvidenceAttempt"("studentId","canonicalSlug","canonicalRevision","lessonId","skillId","parentAttemptId",kind,content,"submissionKey")
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9) ON CONFLICT ("studentId","submissionKey") DO NOTHING RETURNING *""",
                student_id,
                body.canonical_slug,
                body.canonical_revision,
                body.lesson_id,
                body.skill_id,
                body.parent_attempt_id,
                body.kind,
                json.dumps(body.content),
                body.submission_key,
            )
            if not row:
                row = await conn.fetchrow(
                    'SELECT * FROM "EvidenceAttempt" WHERE "studentId"=$1 AND "submissionKey"=$2',
                    student_id,
                    body.submission_key,
                )
                # Same key with new content is not a new attempt and must not silently lose work.
                stored = row["content"]
                if isinstance(stored, str):
                    stored = json.loads(stored)
                if (
                    stored != body.content
                    or row["lessonId"] != body.lesson_id
                    or row["canonicalSlug"] != body.canonical_slug
                    or row["canonicalRevision"] != body.canonical_revision
                    or row["kind"] != body.kind
                    or row["skillId"] != body.skill_id
                    or row["parentAttemptId"] != body.parent_attempt_id
                ):
                    raise HTTPException(
                        409, "Submission key already belongs to different evidence."
                    )
            if body.kind == "timeline":
                card = body.content
                if (
                    not card.get("date_start")
                    or not card.get("claim")
                    or not card.get("sources")
                ):
                    raise HTTPException(
                        422, "Timeline evidence requires a date, claim and sources."
                    )
                await conn.execute(
                    """INSERT INTO "TimelineCard"("attemptId","studentId","dateStart","dateEnd",claim,sources,perspectives,"omittedPerspectives","conflictingEvidence",uncertainty)
                  VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7::jsonb,$8::jsonb,$9::jsonb,$10) ON CONFLICT ("attemptId") DO NOTHING""",
                    row["id"],
                    student_id,
                    card["date_start"],
                    card.get("date_end"),
                    card["claim"],
                    json.dumps(card["sources"]),
                    json.dumps(card.get("perspectives", [])),
                    json.dumps(card.get("omitted_perspectives", [])),
                    json.dumps(card.get("conflicting_evidence", [])),
                    card.get("uncertainty", ""),
                )
            return _record(row)
    finally:
        await conn.close()


@router.get("/students/{student_id}/portfolio")
async def portfolio(student_id: str, _: str = Depends(verify_student_access)):
    conn = await get_db_conn()
    try:
        attempts = await conn.fetch(
            'SELECT * FROM "EvidenceAttempt" WHERE "studentId"=$1 ORDER BY "createdAt",id',
            student_id,
        )
        evaluations = await conn.fetch(
            '''SELECT e.* FROM "EvidenceEvaluation" e JOIN "EvidenceAttempt" a ON a.id=e."attemptId" WHERE a."studentId"=$1 ORDER BY e."createdAt"''',
            student_id,
        )
        records = [_record(r) for r in attempts]
        attachments = await conn.fetch(
            'SELECT "activityId","fileUrl" FROM "ActivityEvidence" WHERE "studentId"=$1 ORDER BY "createdAt"',
            student_id,
        )
        if attachments:
            from app.services.storage import get_evidence_url
            links = await asyncio.gather(*(get_evidence_url(r["fileUrl"]) for r in attachments), return_exceptions=True)
            urls = {}
            for row, url in zip(attachments, links):
                if isinstance(url, str) and url:
                    urls.setdefault(row["activityId"], []).append(url)
            for record in records:
                if record["canonicalSlug"] == "everyday-learning":
                    record["activity_evidence_urls"] = urls.get(record["lessonId"], [])
        return {
            "attempts": records,
            "evaluations": [_record(r) for r in evaluations],
            "assessments": [dict(r) | {'review': json.loads(r['review']) if isinstance(r['review'], str) else r['review']} for r in await conn.fetch(
                'SELECT * FROM "ClassroomAssessment" WHERE "studentId"=$1 ORDER BY "createdAt"', student_id)],
        }
    finally:
        await conn.close()


@router.get("/students/{student_id}/timeline")
async def timeline(student_id: str, _: str = Depends(verify_student_access)):
    conn = await get_db_conn()
    try:
        return [
            _record(r)
            for r in await conn.fetch(
                'SELECT * FROM "TimelineCard" WHERE "studentId"=$1 ORDER BY "createdAt",id',
                student_id,
            )
        ]
    finally:
        await conn.close()


@router.get("/students/{student_id}/skill-state")
async def skill_state(student_id: str, _: str = Depends(verify_student_access)):
    from app.services.curriculum_state import get_curriculum_state

    return await get_curriculum_state(student_id)


class EvaluationRequest(BaseModel):
    skill_id: str = Field(min_length=1)
    result: Literal["developing", "demonstrated", "secure"]
    reasoning: str = Field(min_length=1, max_length=10000)


@router.post("/students/{student_id}/evidence/{attempt_id}/evaluate")
async def review_evidence(
    student_id: str,
    attempt_id: str,
    body: EvaluationRequest,
    evaluator: str = Depends(verify_student_access),
):
    # Access to one's own work is not authority to self-award mastery.
    conn = await get_db_conn()
    try:
        role = str(
            await conn.fetchval('SELECT role FROM "User" WHERE id=$1', evaluator) or ""
        ).upper()
    finally:
        await conn.close()
    if role not in ("PARENT", "ADMIN"):
        raise HTTPException(
            403, "A parent or authorized reviewer must evaluate evidence."
        )
    from app.services.learning_loop import known_skills
    conn = await get_db_conn()
    try:
        if not await known_skills(conn, [body.skill_id]):
            raise HTTPException(422, 'Choose an existing curriculum concept ID or standard code.')
        # A human finding supersedes an automated finding through a preserved revision,
        # never by rewriting the earlier attempt or evaluation.
        automatic = await conn.fetchrow('''SELECT e.id FROM "EvidenceEvaluation" e
            WHERE e."attemptId"=$1 AND e."skillId"=$2 AND e."evaluatorId"='adeline-classroom-review-v1' ''', attempt_id, body.skill_id)
        if automatic:
            revised = await conn.fetchval('''INSERT INTO "EvidenceAttempt"("studentId","canonicalSlug","canonicalRevision","lessonId","skillId","parentAttemptId",kind,content,"submissionKey")
                SELECT "studentId","canonicalSlug","canonicalRevision","lessonId",$3,id,'revision',content,$4
                FROM "EvidenceAttempt" WHERE id=$1 AND "studentId"=$2
                ON CONFLICT ("studentId","submissionKey") DO NOTHING RETURNING id''', attempt_id, student_id, body.skill_id, 'review:'+attempt_id+':'+body.skill_id)
            if not revised:
                revised = await conn.fetchval('SELECT id FROM "EvidenceAttempt" WHERE "studentId"=$1 AND "submissionKey"=$2', student_id, 'review:'+attempt_id+':'+body.skill_id)
            attempt_id = revised
    finally:
        await conn.close()
    from app.services.curriculum_state import evaluate_evidence

    try:
        return await evaluate_evidence(
            attempt_id=attempt_id,
            student_id=student_id,
            skill_id=body.skill_id,
            evaluator_id=evaluator,
            result=body.result,
            reasoning=body.reasoning,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/households/{household_id}/timeline")
async def family_timeline(household_id: str, _: str = Depends(verify_household_access)):
    conn = await get_db_conn()
    try:
        rows = await conn.fetch(
            '''SELECT t.*,u.name AS "studentName" FROM "TimelineCard" t
          JOIN "User" u ON u.id=t."studentId" WHERE u."parentId"=$1
          ORDER BY CASE WHEN t."dateStart" ~ '^-?[0-9]+' THEN substring(t."dateStart" FROM '^-?[0-9]+')::numeric END NULLS LAST,t."createdAt"''',
            household_id,
        )
        return [_record(row) for row in rows]
    finally:
        await conn.close()



async def _library_page(grade, q, track, chapter, page, student_id=None):
    from app.services.curriculum_library import TRACK_NAMES, annotate_progress, catalog_page, catalog_rows

    if track and track not in TRACK_NAMES:
        raise HTTPException(422, "Choose an existing curriculum track.")
    conn = await get_db_conn()
    try:
        result = catalog_page(await catalog_rows(conn), grade, q, track, chapter, page, 24)
        if student_id is not None:
            await annotate_progress(conn, student_id, result["items"])
        return result
    finally:
        await conn.close()


@router.get("/library")
async def browse_library(
    response: Response, grade: int | None = Query(None, ge=-1, le=12),
    q: str = Query("", max_length=120), track: str = Query("", max_length=80),
    chapter: str = Query("", max_length=200), page: int = Query(1, ge=1, le=10000),
    _: str = Depends(get_current_user_id),
):
    """Authenticated general catalog: never includes learner work or progress."""
    response.headers["Cache-Control"] = "private, no-store"
    return await _library_page(grade, q, track, chapter, page)


@router.get("/students/{student_id}/library")
async def browse_learner_library(
    student_id: str, response: Response, grade: int | None = Query(None, ge=-1, le=12),
    q: str = Query("", max_length=120), track: str = Query("", max_length=80),
    chapter: str = Query("", max_length=200), page: int = Query(1, ge=1, le=10000),
    _: str = Depends(verify_student_access),
):
    """Same shared catalog plus authorized learner-specific progress."""
    response.headers["Cache-Control"] = "private, no-store"
    return await _library_page(grade, q, track, chapter, page, student_id)


@router.get("/students/{student_id}/library/target")
async def open_library_target(
    student_id: str, response: Response, target: str = Query(min_length=1, max_length=200),
    _: str = Depends(verify_student_access),
):
    """Resolve an actual catalog identity without invoking an authoring provider."""
    from app.services.curriculum_library import library_target

    response.headers["Cache-Control"] = "private, no-store"
    conn = await get_db_conn()
    try:
        entry = await library_target(conn, target)
        if entry is None:
            raise HTTPException(404, "This curriculum objective is not available in the library.")
        grade = entry["grade"]
        if grade is None:
            level = str(await conn.fetchval('SELECT "gradeLevel" FROM "User" WHERE id=$1', student_id) or "")
        else:
            level = "Pre-K" if grade == -1 else "K" if grade == 0 else str(grade)
        return {"item_id": entry["item_id"], "request": {"topic": entry["title"], "track": entry["track"],
                "level": level, "targets": [entry["id"]], "materials": "", "action": "plan"}}
    finally:
        await conn.close()


@router.get("/library/coverage")
async def library_coverage(response: Response, _: str = Depends(get_current_user_id)):
    """Current catalog integrity only; contains no learner or family records."""
    from app.services.catalog_coverage import audit_catalog

    response.headers["Cache-Control"] = "private, no-store"
    conn = await get_db_conn()
    try:
        return await audit_catalog(conn)
    finally:
        await conn.close()
