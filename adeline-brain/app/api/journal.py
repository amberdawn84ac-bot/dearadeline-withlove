"""
Journal API — /journal/*

POST /journal/seal      — Seal a completed lesson into the student's journal
GET  /journal/progress/{student_id} — Fetch track progress counts
"""
import json
import logging
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Any

from app.schemas.api_models import Track
from app.api.middleware import get_current_user_id, verify_student_access
from app.connections.journal_store import journal_store
from app.services.mastery_credit import ConceptCredit, record_mastery_credit
from app.services.storage import get_evidence_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/journal", tags=["journal"])


# ── Request / Response models ─────────────────────────────────────────────

class SealRequest(BaseModel):
    lesson_id:        str
    plan_item_id:     str | None = None
    track:            Track
    completed_blocks: int = Field(default=0, ge=0)
    oas_standards:    list[dict[str, Any]] = Field(default_factory=list)
    evidence_sources: list[dict[str, Any]] = Field(default_factory=list)
    # Optional adaptive learning signals — sent by UI after lesson/quiz completion
    concept_id:   str | None = None   # ZPD concept_id if known
    concept_name: str | None = None   # Human-readable concept title
    quiz_results: list[dict[str, Any]] = Field(default_factory=list)  # [{correct: bool}, ...]
    learner_reflection: str | None = Field(default=None, max_length=4000)
    artifact_refs: list[str] = Field(default_factory=list, max_length=20)
    parent_attested: bool = False


class SealResponse(BaseModel):
    sealed:         bool
    lesson_id:      str
    track:          Track
    track_progress: dict[str, int]
    learning_status: str
    credit_sealed: bool = False


class ProgressResponse(BaseModel):
    student_id:     str
    track_progress: dict[str, int]

class RecentEntry(BaseModel):
    lesson_id:        str
    track:            str
    completed_blocks: int
    sealed_at:        str | None

class RecentResponse(BaseModel):
    student_id: str
    entries:    list[RecentEntry]

class PortfolioItem(BaseModel):
    lesson_id: str
    title: str
    track: str
    sealed_at: str | None
    reflection: str | None = None
    artifact_description: str | None = None
    artifact_refs: list[str] = Field(default_factory=list)
    # Links back to the Space this evidence came from, if any (null for
    # evidence sealed outside a Space, e.g. the manual FamilyCanonicalLesson flow).
    plan_item_id: str | None = None
    evidence_only: bool = False
    recorded_at: str | None = None

class PortfolioResponse(BaseModel):
    student_id: str
    items: list[PortfolioItem]


# ── Routes ───────────────────────────────────────────────

@router.post("/seal", response_model=SealResponse)
async def seal_journal(
    body: SealRequest,
    student_id: str = Depends(get_current_user_id),
):
    """
    Seal a lesson into the student's journal.

    - Upserts (student_id, lesson_id) into student_journal
    - Returns updated track_progress so the UI can refresh the dashboard
    """
    logger.info(
        f"[/journal/seal] student={student_id} "
        f"lesson={body.lesson_id} track={body.track.value} "
        f"blocks={body.completed_blocks}"
    )
    reflection = (body.learner_reflection or "").strip()
    if not reflection and not body.quiz_results and not body.artifact_refs and not body.parent_attested:
        raise HTTPException(
            status_code=422,
            detail="Save a reflection, scored demonstration, artifact, or parent observation before recording this experience.",
        )

    proficiency = _evidence_proficiency(body)
    concept_credits = _concept_credits_from_seal(body)

    try:
        # Awaited (not fire-and-forget) so the parent Learning Map is correct
        # immediately after the learner saves the experience.
        track_progress = await record_mastery_credit(
            student_id=student_id,
            track=body.track.value,
            lesson_id=body.lesson_id,
            completed_blocks=body.completed_blocks,
            proficiency=proficiency,
            evidence_sources=body.evidence_sources + [
                {"type": "learner_reflection", "content": reflection},
                *({"type": "artifact", "url": ref} for ref in body.artifact_refs),
            ],
            plan_item_id=body.plan_item_id,
            oas_standards=body.oas_standards,
            concept_credits=concept_credits,
        )
    except Exception as e:
        logger.exception("[/journal/seal] mastery credit failed")
        raise HTTPException(
            status_code=500,
            detail=f"Could not finish saving this experience; retrying is safe: {e}",
        ) from e

    # Learner-controlled payloads never set a transcript amount. Conventional
    # course equivalency is derived from reviewed standards/mastery reports.
    credit_sealed = False

    return SealResponse(
        sealed=True,
        lesson_id=body.lesson_id,
        track=body.track,
        track_progress=track_progress,
        learning_status=proficiency,
        credit_sealed=credit_sealed,
    )


def _quiz_quality(quiz_results: list[dict]) -> int:
    """Map an actual scored demonstration to SM-2 quality (0–5)."""
    if not quiz_results:
        return 0
    correct = sum(1 for q in quiz_results if q.get("correct"))
    ratio = correct / len(quiz_results)
    if ratio >= 0.9:
        return 5
    if ratio >= 0.75:
        return 4
    if ratio >= 0.5:
        return 2
    if ratio >= 0.25:
        return 2
    return 1


def _concept_credits_from_seal(body: SealRequest) -> list[ConceptCredit]:
    """Only a scored demonstration with an exact concept_id is real BKT evidence —
    never guess a mastery target from a reflection/artifact alone."""
    if not body.quiz_results:
        return []
    if not body.concept_id:
        logger.info("[Journal] Skipping concept mastery update: no exact concept_id")
        return []
    return [ConceptCredit(
        concept_id=body.concept_id,
        concept_name=body.concept_name or "",
        quality=_quiz_quality(body.quiz_results),
    )]


def _evidence_proficiency(body: SealRequest) -> str:
    """Translate reviewable evidence into a conservative learning status."""
    if body.quiz_results:
        correct = sum(1 for result in body.quiz_results if result.get("correct"))
        ratio = correct / len(body.quiz_results)
        if ratio >= 0.9 and (body.artifact_refs or body.parent_attested):
            return "EXTENDING"
        if ratio >= 0.75:
            return "UNDERSTANDING"
        if ratio >= 0.5:
            return "APPROACHING"
        return "DEVELOPING"
    if body.parent_attested and body.artifact_refs:
        return "UNDERSTANDING"
    if body.artifact_refs:
        return "APPROACHING"
    return "DEVELOPING"


@router.get("/progress/{student_id}", response_model=ProgressResponse)
async def get_progress(
    student_id: str,
    _user_id: str = Depends(verify_student_access),
):
    """Return all track progress counts for a student."""
    try:
        track_progress = await journal_store.get_track_progress(student_id)
    except Exception as e:
        logger.exception("[/journal/progress] DB error")
        raise HTTPException(status_code=500, detail=str(e))

    return ProgressResponse(student_id=student_id, track_progress=track_progress)


@router.get("/recent/{student_id}", response_model=RecentResponse)
async def get_recent(
    student_id: str,
    limit: int = 10,
    _user_id: str = Depends(verify_student_access),
):
    """Return the most recently sealed lessons for a student."""
    try:
        entries = await journal_store.get_recent(student_id, limit=min(limit, 50))
    except Exception as e:
        logger.exception("[/journal/recent] DB error")
        raise HTTPException(status_code=500, detail=str(e))

    return RecentResponse(
        student_id=student_id,
        entries=[RecentEntry(**e) for e in entries],
    )


@router.get("/portfolio/{student_id}", response_model=PortfolioResponse)
async def get_portfolio_items(
    student_id: str,
    limit: int = 100,
    _user_id: str = Depends(verify_student_access),
):
    """Return durable investigation evidence for the learner portfolio."""
    from app.config import get_db_conn
    conn = await get_db_conn()
    try:
        rows = await read_portfolio_rows(conn, student_id, min(max(limit, 1), 200))
    finally:
        await conn.close()
    return PortfolioResponse(student_id=student_id, items=await project_portfolio_rows(rows))


async def read_portfolio_rows(conn, student_id: str, limit: int | None = None):
    """Shared owner-scoped read; PDF exports use no UI pagination limit."""
    return await conn.fetch(
        '''SELECT * FROM (
           SELECT j.lesson_id, j.track, j.sources_json::text, j.sealed_at, j.plan_item_id,
                  -- Space-sourced entries: lesson_id is the in-unit lesson id, not
                  -- StudentExperience.id, so the real Space's title is only found
                  -- by joining on plan_item_id. e1 covers older non-Space entries
                  -- where lesson_id *was* the StudentExperience id.
                  COALESCE(e2.title, e1.title, j.lesson_id) AS title,
                  j.sealed_at AS sort_at, FALSE AS evidence_only
           FROM student_journal j
           LEFT JOIN "StudentExperience" e1
             ON e1.id = j.lesson_id AND e1."studentId" = j.student_id
           LEFT JOIN "StudentExperience" e2
             ON e2."planItemId" = j.plan_item_id AND e2."studentId" = j.student_id
           WHERE j.student_id = $1
           UNION ALL
           SELECT a.id, e.track, jsonb_build_array(
                      jsonb_build_object('type', 'learner_reflection', 'content', a.content->>'text'),
                      jsonb_build_object('type', 'artifact', 'title', a.content->>'portfolio_title',
                                         'description', 'Saved for review')
                  )::text, NULL, NULL, e.title, a."createdAt", TRUE
           FROM "EvidenceAttempt" a
           JOIN "StudentExperience" e ON e.id=a."lessonId" AND e."studentId"=a."studentId"
           WHERE a."studentId"=$1 AND a.kind='note' AND a.content ? 'portfolio_title'
             AND e."metadataJson"->'responses'->(a.content->>'scene_id')->'feedback'->>'submission_key'
                 = a."submissionKey"
           ) work ORDER BY sort_at DESC, lesson_id LIMIT $2''',
        student_id, limit,
    )


async def project_portfolio_rows(rows, *, resolve_private_refs: bool = True) -> list[PortfolioItem]:
    """Normalize the same records for the app and private PDF export."""
    items: list[PortfolioItem] = []
    for row in rows:
        try:
            sources = json.loads(row["sources_json"] or "[]")
        except (TypeError, json.JSONDecodeError):
            sources = []
        sources = [item for item in sources if isinstance(item, dict)] if isinstance(sources, list) else []
        reflection = next((str(item.get("content")) for item in sources if item.get("type") == "learner_reflection" and item.get("content")), None)
        artifact = next((item for item in sources if item.get("type") == "artifact" or str(item.get("url") or "").startswith("portfolio://")), None)
        title = str((artifact or {}).get("title") or row["title"])
        artifact_description = str(artifact.get("author") or artifact.get("description") or artifact.get("title") or "Portfolio artifact") if artifact else None
        raw_urls = list(dict.fromkeys(
            str(item.get("url")) for item in sources if item.get("url")
        ))
        # A finished-project photo is stored as a private "evidence-key://" storage
        # key (see spaces.py's photo upload), not a directly usable URL like the
        # plain http(s)/portfolio:// links other sources already write here —
        # resolve only those into a freshly signed, short-lived Supabase URL.
        refs: list[str] = []
        for url in raw_urls:
            if resolve_private_refs and url.startswith("evidence-key://"):
                refs.append(await get_evidence_url(url.removeprefix("evidence-key://")) or url)
            else:
                refs.append(url)
        items.append(PortfolioItem(
            lesson_id=str(row["lesson_id"]), title=title, track=str(row["track"]),
            sealed_at=row["sealed_at"].isoformat() if row["sealed_at"] else None,
            reflection=reflection, artifact_description=artifact_description, artifact_refs=refs,
            plan_item_id=row["plan_item_id"], evidence_only=row.get("evidence_only", False),
            recorded_at=row["sort_at"].isoformat() if row.get("sort_at") else None,
        ))
    return items

