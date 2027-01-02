"""Immutable, compare-and-swap review authorization against the exact SQL snapshot.

This module has no generation calls, Redis access, or learner/evidence writes.
The caller must establish signed user identity. The database role is checked
again in the transaction. Attestation is not a substitute for substantive
independent instructional review.
"""
from __future__ import annotations

import json
import re
from uuid import uuid4

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.reviewed_delivery import reviewed_delivery_from_snapshot


class ReviewApproval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_note: str = Field(min_length=20, max_length=2000)
    independent_review: Literal[True]

    @field_validator("independent_review", mode="before")
    @classmethod
    def explicit_attestation(cls, value):
        if value is not True:
            raise ValueError("Independent review attestation must be explicitly true")
        return value

    @field_validator("review_note")
    @classmethod
    def meaningful_note(cls, value):
        if len(value.strip()) < 20:
            raise ValueError("Document this revision's completed independent review")
        return value.strip()


class ReviewForbidden(ValueError):
    pass


class ReviewMissing(ValueError):
    pass


class ReviewConflict(ValueError):
    pass


class ReviewIncomplete(ValueError):
    pass


# One projection used for reviewer inspection and commit-time comparison. Never
# accept a digest derived from client-supplied blocks or mutable cache metadata.
SNAPSHOT = (
    'SELECT c.id, c."pendingApproval" AS pending, c."activeReviewId" AS review_id, '
    'canonical_review_snapshot(c) AS snapshot, '
    'canonical_review_digest(canonical_review_snapshot(c)) AS digest '
    'FROM "CanonicalLesson" c WHERE c."topicSlug"=$1'
)


def snapshot_dict(value):
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict):
        raise ReviewIncomplete("No valid review snapshot")
    return value


def complete_shape(snapshot: dict) -> bool:
    """Conservative structural precheck; no provider-generated partial plan."""
    blocks = snapshot.get("blocks")
    if snapshot.get("contract_version") != 100 or not isinstance(blocks, list) or not blocks:
        return False
    first = blocks[0]
    metadata = first.get("metadata") if isinstance(first, dict) else None
    classroom = metadata.get("classroom") if isinstance(metadata, dict) else None
    if not isinstance(classroom, dict):
        return False
    blueprint = classroom.get("blueprint")
    plan = blueprint.get("scenes") if isinstance(blueprint, dict) else None
    scenes = classroom.get("scenes")
    if not isinstance(plan, list) or not plan or not isinstance(scenes, list):
        return False
    if any(not isinstance(x, dict) or not x.get("id") or not x.get("type") for x in plan + scenes):
        return False
    identities = [(x["id"], x["type"]) for x in plan]
    return identities == [(x["id"], x["type"]) for x in scenes] and len({x[0] for x in identities}) == len(identities)


def validate_completed_classroom(snapshot):
    if not complete_shape(snapshot):
        raise ReviewIncomplete("Only complete contemporary classroom revisions can be approved")
    if reviewed_delivery_from_snapshot(snapshot) is None:
        raise ReviewIncomplete("Missing or inconsistent immutable teaching/evaluation context")
    from app.curriculum.classroom import Classroom
    try:
        Classroom.model_validate(snapshot["blocks"][0]["metadata"]["classroom"])
    except (ValueError, TypeError) as exc:
        raise ReviewIncomplete("Classroom does not satisfy its persisted schema") from exc


async def check_admin(conn, reviewer_id: str) -> None:
    # SHARE rather than KEY SHARE prevents a concurrent role update during
    # the transaction. No caller-provided reviewer ID/role is trusted by API.
    role = await conn.fetchval(
        'SELECT role::text FROM "User" WHERE id=$1 FOR SHARE', reviewer_id,
    )
    if role != "ADMIN":
        raise ReviewForbidden("Only a current administrator may review a canonical")


async def review_detail(conn, slug: str, reviewer_id: str):
    async with conn.transaction():
        await check_admin(conn, reviewer_id)
        row = await conn.fetchrow(SNAPSHOT, slug)
        if not row:
            raise ReviewMissing("Canonical not found")
        snapshot = snapshot_dict(row["snapshot"])
        return {
            "snapshot": snapshot, "digest": row["digest"],
            "pending_approval": row["pending"], "active_review_id": row["review_id"],
            "reviewable": complete_shape(snapshot) and reviewed_delivery_from_snapshot(snapshot) is not None,
        }


async def approve_exact(conn, *, slug: str, reviewer_id: str, approval: ReviewApproval,
                        validate=validate_completed_classroom):
    """Atomic review event + activation; stale/missing/incomplete inputs fail."""
    # Defense in depth for callers outside FastAPI.
    approval = ReviewApproval.model_validate(approval.model_dump() if isinstance(approval, ReviewApproval) else approval)
    if not reviewer_id or not re.fullmatch(r"[0-9a-f]{64}", approval.expected_digest):
        raise ReviewForbidden("Missing authenticated reviewer or digest")
    async with conn.transaction():
        await check_admin(conn, reviewer_id)
        row = await conn.fetchrow(SNAPSHOT + " FOR UPDATE OF c", slug)
        if not row:
            raise ReviewMissing("Canonical not found")
        if row["digest"] != approval.expected_digest:
            raise ReviewConflict("Revision changed after review; inspect the current snapshot")
        if row["pending"] is not True or row["review_id"] is not None:
            raise ReviewConflict("Canonical is not awaiting approval; refresh review queue")
        snapshot = snapshot_dict(row["snapshot"])
        validate(snapshot)
        review_id = str(uuid4())
        # Copy the content from the locked database row, not from a client or
        # Python reserialization of JSON. DB-generated timestamp is after lock.
        await conn.execute(
            'INSERT INTO "CanonicalPublicationReview" '
            '(id,"canonicalId",digest,snapshot,epoch,"reviewedBy","reviewNote","independentReview","reviewedAt") '
            'SELECT $1,c.id,canonical_review_digest(canonical_review_snapshot(c)),'
            'canonical_review_snapshot(c),c."reviewEpoch",$3,$4,TRUE,clock_timestamp() '
            'FROM "CanonicalLesson" c WHERE c.id=$2',
            review_id, row["id"], reviewer_id, approval.review_note,
        )
        changed = await conn.execute(
            'UPDATE "CanonicalLesson" c SET "activeReviewId"=$1,"pendingApproval"=FALSE,'
            '"needsReviewReason"=NULL,"updatedAt"=clock_timestamp() '
            'WHERE c.id=$2 AND c."pendingApproval"=TRUE '
            'AND canonical_review_digest(canonical_review_snapshot(c))=$3',
            review_id, row["id"], approval.expected_digest,
        )
        if changed != "UPDATE 1":
            raise ReviewConflict("Canonical changed; review was not applied")
        return {"approved": True, "slug": slug, "digest": approval.expected_digest,
                "review_id": review_id, "approved_by": reviewer_id}
