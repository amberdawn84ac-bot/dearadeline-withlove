"""Fail-closed verification of a learner's saved classroom against a reviewed row."""
from fastapi import HTTPException

from app.curriculum.teaching_hold import exact_review_required, require_teaching_open
from app.curriculum.adeline_teaching_standard import (
    TEACHING_STANDARD_REVISION, validate_standard_plan, validate_standard_scene,
)
from app.curriculum.classroom import Classroom
from app.curriculum.classroom_quality import VISUAL_KINDS, VISUAL_MODELS, validate_review_target_bindings
from app.curriculum.classroom_review import require_final_standard_review


def unavailable() -> HTTPException:
    return HTTPException(
        423, "This lesson's exact revision is awaiting review. Your saved work is safe.",
        headers={"Cache-Control": "private, no-store"},
    )


def matches_reviewed_classroom(doc, payload) -> bool:
    """Compare the full private blueprint, scenes (including keys), and sources.

    Learner attempts, position, and private draft text are not teaching content
    and remain independent of the comparison. No dynamic teaching supplements
    are accepted without becoming part of a reviewed revision.
    """
    if not isinstance(doc, dict) or doc.get("phase") != "ready":
        return False
    if not isinstance(payload, dict) or payload.get("topicSlug") != doc.get("canonical_slug"):
        return False
    blocks = payload.get("blocksJson")
    if not isinstance(blocks, list) or len(blocks) != 1 or not isinstance(blocks[0], dict):
        return False
    metadata = blocks[0].get("metadata")
    if not isinstance(metadata, dict):
        return False
    reviewed = metadata.get("classroom")
    if not isinstance(reviewed, dict):
        return False
    return (
        reviewed.get("format_version") == doc.get("format_version") == "openmaic-classroom-v1"
        and isinstance(reviewed.get("blueprint"), dict)
        and bool(reviewed.get("scenes"))
        and doc.get("blueprint") == reviewed["blueprint"]
        and doc.get("scenes") == reviewed["scenes"]
        and (doc.get("source_context") or []) == (metadata.get("source_context") or [])
        and doc.get("skill_binding_contract") == metadata.get("skill_binding_contract")
        and metadata.get("teaching_standard_revision") == TEACHING_STANDARD_REVISION
        and doc.get("teaching_standard_revision") == metadata.get("teaching_standard_revision")
        and isinstance(metadata.get("quality_review"), dict)
        and bool(metadata["quality_review"])
        and doc.get("quality_review") == metadata["quality_review"]
        and isinstance(metadata.get("curriculum_targets"), list)
        and doc.get("curriculum_targets") == metadata["curriculum_targets"]
    )


async def require_reviewed_classroom(doc, *, conn=None) -> None:
    require_teaching_open()
    if not exact_review_required():
        return
    if not isinstance(doc, dict) or not doc.get("canonical_slug") or doc.get("phase") != "ready":
        raise unavailable()
    try:
        from app.connections.canonical_store import canonical_store
        payload = await canonical_store.approved_payload(doc["canonical_slug"], conn=conn)
        if not matches_reviewed_classroom(doc, payload):
            raise unavailable()
        classroom = Classroom(blueprint=doc["blueprint"], scenes=doc["scenes"])
        validate_standard_plan(classroom.blueprint, visual_kinds=VISUAL_KINDS, visual_models=VISUAL_MODELS)
        validate_review_target_bindings(classroom.blueprint, doc["curriculum_targets"])
        for brief, scene in zip(classroom.blueprint.scenes, classroom.scenes, strict=True):
            validate_standard_scene(scene, brief.model_dump(), visual_kinds=VISUAL_KINDS)
        require_final_standard_review(classroom.blueprint, classroom.scenes, doc["quality_review"])
    except Exception as exc:
        # Missing row, unavailable database, malformed content and mismatches
        # all fail closed; do not return internal identifiers or key material.
        raise unavailable() from exc
