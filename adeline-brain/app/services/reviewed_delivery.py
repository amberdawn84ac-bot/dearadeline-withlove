"""Candidate learner delivery boundary; callers must integrate before cutover.

The author packages the entire immutable teaching/evaluation context into
metadata.reviewed_delivery before human review. Learner mutable work is never
part of that package. Unknown fields are included (fail closed on drift).
"""
from __future__ import annotations

import json

from fastapi import HTTPException

# Only mutable per-learner state excluded. New mutable fields need an explicit
# security review; an unknown field remains in the compared teaching payload.
MUTABLE = frozenset({
    "phase", "error", "retry_at", "heartbeat", "responses", "dialogue",
    "position", "private_drafts",
})


def freeze_delivery(document: dict) -> dict:
    if not isinstance(document, dict):
        raise ValueError("Invalid saved classroom")
    return {key: value for key, value in document.items() if key not in MUTABLE}


def equivalent_json(a, b) -> bool:
    # bool != numeric one; arrays remain ordered; dictionary key order alone
    # is not material. No nonfinite numbers in approved JSON.
    try:
        return json.dumps(a, sort_keys=True, separators=(",", ":"), allow_nan=False) == json.dumps(
            b, sort_keys=True, separators=(",", ":"), allow_nan=False,
        )
    except (ValueError, TypeError):
        return False


def reviewed_delivery_from_snapshot(snapshot: dict) -> dict | None:
    if not isinstance(snapshot, dict):
        return None
    blocks = snapshot.get("blocks")
    if not isinstance(blocks, list) or not blocks or not isinstance(blocks[0], dict):
        return None
    meta = blocks[0].get("metadata")
    if not isinstance(meta, dict):
        return None
    package = meta.get("reviewed_delivery")
    classroom = meta.get("classroom")
    if not isinstance(package, dict) or not isinstance(classroom, dict):
        return None
    if MUTABLE.intersection(package) or package.get("canonical_slug") != snapshot.get("topic_slug"):
        return None
    if not isinstance(package.get("request"), dict):
        return None
    if package["request"].get("topic") != snapshot.get("topic") or package["request"].get("track") != snapshot.get("track"):
        return None
    if not all(key in package for key in (
        "format_version", "blueprint", "scenes", "source_context",
        "authoring_revision", "truth_policy_revision", "rubric_contract",
        "visual_contract", "skill_binding_contract", "curriculum_targets",
    )):
        return None
    if not equivalent_json(classroom, {k: package[k] for k in ("format_version", "blueprint", "scenes")}):
        return None
    if not equivalent_json(meta.get("source_context", []), package["source_context"]):
        return None
    if meta.get("skill_binding_contract") != package["skill_binding_contract"]:
        return None
    return package


async def require_reviewed_delivery(conn, document: dict):
    """Validate saved copy against live approved publication before any active
    teaching/assessment/write; never interpret fail/absence as generation.
    Use in a transaction on active writes. Do not gate read-only prior work.
    """
    if not isinstance(document, dict) or not document.get("canonical_slug"):
        raise HTTPException(423, "This lesson is not independently reviewed; prior work is safe.")
    try:
        row = await conn.fetchval(
            'SELECT canonical_review_snapshot(c) FROM "CanonicalLesson" c '
            'WHERE c."topicSlug"=$1 AND canonical_review_is_active(c) FOR SHARE OF c',
            document["canonical_slug"],
        )
        snapshot = json.loads(row) if isinstance(row, str) else row
    except Exception as exc:
        raise HTTPException(503, "Cannot verify lesson publication; prior work is safe.",
                            headers={"Cache-Control": "private, no-store"}) from exc
    package = reviewed_delivery_from_snapshot(snapshot)
    if package is None or not equivalent_json(package, freeze_delivery(document)):
        raise HTTPException(423, "This lesson revision is not independently reviewed; prior work is safe.",
                            headers={"Cache-Control": "private, no-store"})
    return package
