"""Reversible curriculum-maintenance quarantine, not a publication approval.

An explicit hold keeps previously saved learning and route data intact while
preventing active instruction from unreviewed classrooms and family packs.
Never disable it until an exact-revision publication boundary is in place.
"""
import os

from fastapi import HTTPException


def teaching_held() -> bool:
    """Unset/explicit false preserves existing operation; invalid input holds."""
    return os.getenv("CURRICULUM_TEACHING_HOLD", "").strip().lower() not in {
        "", "false", "0", "no", "off"
    }


def require_teaching_open() -> None:
    if teaching_held():
        raise HTTPException(
            status_code=423,
            detail="Lessons are being rebuilt and reviewed. Your saved work and progress are safe.",
            headers={"Cache-Control": "private, no-store"},
        )


def exact_review_required() -> bool:
    """Only explicit compatibility tests may bypass exact-review verification."""
    return not (
        os.getenv("ADELINE_ENV", "").strip().lower() == "test"
        and os.getenv("CURRICULUM_EXACT_REVIEW_REQUIRED", "").strip().lower() == "false"
    )


def unreviewed_teaching_held() -> bool:
    return teaching_held() or exact_review_required()


def require_unreviewed_teaching_open() -> None:
    require_teaching_open()
    if exact_review_required():
        raise HTTPException(
            status_code=423,
            detail="This teaching path does not yet support reviewed lesson revisions.",
            headers={"Cache-Control": "private, no-store"},
        )
