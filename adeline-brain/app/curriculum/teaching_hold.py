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
