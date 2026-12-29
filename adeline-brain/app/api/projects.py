"""
Projects API — /projects/*

Art/DIY + Farm project catalog for CREATIVE_ECONOMY and HOMESTEADING tracks.
Projects are curated — they do NOT go through lesson generation or the Witness Protocol.
They are step-by-step real-world doing, not reading.

GET  /projects                  — List all projects (filter by track, category, difficulty)
GET  /projects/{project_id}     — Single project with full step guide
POST /projects/{project_id}/seal — Student preserves project evidence in the portfolio

Portfolio philosophy: a completed project is an accomplishment, not an assignment.
Completion preserves evidence. It never awards mastery or credit without a
reviewable demonstration of the relevant concepts.
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.schemas.api_models import (
    ProjectCategory, ProjectSealRequest, ProjectSealResponse,
    ProjectStartRequest, ProjectStartResponse,
    Track, UserRole,
)
from app.api.middleware import require_role, get_current_user_id
from app.connections.journal_store import journal_store
from app.curriculum.project_catalog import PROJECTS

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
async def list_projects(
    track: Optional[str] = Query(None, description="Filter by track (CREATIVE_ECONOMY or HOMESTEADING)"),
    category: Optional[ProjectCategory] = Query(None, description="Filter by category"),
    difficulty: Optional[int] = Query(None, description="Filter by difficulty: 1=SEEDLING, 2=GROWER, 3=BUILDER"),
    grade_band: Optional[str] = Query(None, description="Filter by grade band prefix, e.g. '6' matches '6-12'"),
    _role: str = Depends(require_role(UserRole.STUDENT, UserRole.ADMIN)),
):
    """List all projects with optional filters."""
    results = list(PROJECTS.values())

    if track:
        results = [p for p in results if p.track.value == track.upper()]
    if category:
        results = [p for p in results if p.category == category]
    if difficulty:
        results = [p for p in results if p.difficulty.value == difficulty]
    if grade_band:
        results = [p for p in results if grade_band in p.grade_band]

    # Return lightweight list — no steps
    return {
        "total": len(results),
        "projects": [
            {
                "id":             p.id,
                "title":          p.title,
                "track":          p.track.value,
                "category":       p.category.value,
                "difficulty":     p.difficulty.value,
                "tagline":        p.tagline,
                "estimated_hours": p.estimated_hours,
                "grade_band":     p.grade_band,
                "price_range":    p.price_range.model_dump() if p.price_range else None,
                "skills":         p.skills[:3],
            }
            for p in results
        ],
    }


@router.get("/{project_id}")
async def get_project(
    project_id: str,
    _role: str = Depends(require_role(UserRole.STUDENT, UserRole.ADMIN)),
):
    """Return a single project with full step guide."""
    project = PROJECTS.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    return project.model_dump()


@router.post("/{project_id}/start", dependencies=[Depends(require_role(UserRole.STUDENT))])
async def start_project(
    project_id: str,
    body: ProjectStartRequest,
    student_id: str = Depends(get_current_user_id),
):
    """
    Student starts a project.
    Authorizes entry and returns a ProjectStartResponse. Starting is not a journal record.
    """
    if body.student_id != student_id:
        raise HTTPException(status_code=403, detail="Only the learner may submit their own project.")
    if body.project_id != project_id:
        raise HTTPException(status_code=422, detail="Project ID does not match the route.")
    project = PROJECTS.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")

    logger.info(
        f"[/projects/start] student={student_id} project={project_id} "
        f"title={project.title}"
    )

    return ProjectStartResponse(
        project_id=project_id,
        message=f"Starting '{project.title}'. Follow the steps below to complete the project.",
    )


@router.post("/{project_id}/seal", dependencies=[Depends(require_role(UserRole.STUDENT))])
async def seal_project(
    project_id: str,
    body: ProjectSealRequest,
    student_id: str = Depends(get_current_user_id),
):
    """
    Preserve a learner's project reflection as durable portfolio evidence.

    Curated instructions are not a separate credit system: finishing the steps
    does not prove concept mastery, and estimated time is descriptive only.
    A later reviewed demonstration may map this artifact into the same standards
    mastery architecture used by canonical experiences.
    """
    if body.student_id != student_id:
        raise HTTPException(status_code=403, detail="Only the learner may submit their own project.")
    if body.project_id != project_id:
        raise HTTPException(status_code=422, detail="Project ID does not match the route.")
    project = PROJECTS.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")

    if len(body.reflection.strip()) < 20:
        raise HTTPException(status_code=422, detail="Describe what you made or learned in at least 20 characters.")

    credit_type  = "CREATIVE" if project.track == Track.CREATIVE_ECONOMY else "HOMESTEAD"
    lesson_id    = f"project-{project_id}"

    try:
        await journal_store.seal(
            student_id=student_id,
            lesson_id=lesson_id,
            track=project.track.value,
            completed_blocks=0,
            sources=[
                {"type": "learner_reflection", "content": body.reflection.strip()},
                {
                    "type": "artifact",
                    "url": f"portfolio://project/{project_id}",
                    "title": project.title,
                    "description": f"Curated project evidence: {project.tagline}",
                },
            ],
        )
        logger.info(
            f"[/projects/seal] student={student_id} project={project_id} "
            "portfolio evidence recorded; no automatic mastery or credit"
        )
    except Exception as e:
        logger.exception("[/projects/seal] Portfolio persistence failed")
        raise HTTPException(status_code=500, detail="Project evidence could not be saved; retrying is safe.") from e

    return ProjectSealResponse(
        project_id=project_id,
        credit_type=credit_type,
        credit_hours=0.0,
        learning_status="EVIDENCE_RECORDED",
        message=(
            f"'{project.title}' was added to the portfolio. Completion did not automatically "
            "award mastery or academic credit."
        ),
    )
