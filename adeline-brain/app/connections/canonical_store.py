"""
CanonicalStore — permanent lesson storage for the curriculum corpus.

Two-layer storage:
  1. Redis (fast, in-memory) — checked first, written on DB miss
  2. PostgreSQL CanonicalLesson table — source of truth, survives Redis eviction

Lookup: validate Redis revision against Postgres metadata, then use cached content.
A revision mismatch reloads durable content; database failure withholds cached teaching.
Write:  DB first → then Redis. Pending canonicals skip Redis until approved.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
from typing import Optional

from app.connections.redis_client import redis_client
from app.curriculum.teaching_hold import teaching_held, exact_review_required

logger = logging.getLogger(__name__)
REDIS_PREFIX = "canonical:"


def content_revision_of(record: dict | None) -> str:
    """Revision stamped on a canonical, or empty when the copy predates one."""
    if not record:
        return ""
    if record.get("content_revision"):
        return str(record["content_revision"])
    blocks = record.get("blocks") or []
    if isinstance(blocks, str):
        try:
            blocks = json.loads(blocks)
        except (TypeError, ValueError):
            return ""
    if not isinstance(blocks, list) or not blocks or not isinstance(blocks[0], dict):
        return ""
    meta = blocks[0].get("metadata")
    if not isinstance(meta, dict):
        return ""
    return str(meta.get("content_revision") or "")


def repository_copy_supersedes(stored: dict | None, repository: dict | None) -> bool:
    """A hand-authored lesson replaces a cached copy when its revision has moved.

    Cached rows with no revision are older than any revisioned repository lesson.
    """
    if not stored or not repository:
        return False
    repo_rev = content_revision_of(repository)
    if not repo_rev:
        return False
    return content_revision_of(stored) != repo_rev


# Hash exact stored review content, not a caller-chosen label or short revision.
# JSONB values may arrive as strings or already-decoded objects depending on the
# connection codec. Normalize both representations for a stable review digest.
_REVIEW_JSON_FIELDS = (
    "blocksJson", "oasStandards", "stagesJson", "skillOpportunitiesJson",
    "sharedFactsJson", "sharedSourcesJson", "realWorldContractJson",
)
_REVIEW_SCALAR_FIELDS = (
    "id", "topicSlug", "topic", "track", "title", "contentRevision",
    "contractVersion", "researcherActivated", "agentName",
)
_REVIEW_FIELDS_SQL = ", ".join(f'"{key}"' for key in _REVIEW_SCALAR_FIELDS + _REVIEW_JSON_FIELDS)


def review_payload(row) -> dict:
    """Complete private canonical content presented to an authorized reviewer."""
    result = {key: row[key] for key in _REVIEW_SCALAR_FIELDS}
    for key in _REVIEW_JSON_FIELDS:
        value = row[key]
        result[key] = json.loads(value) if isinstance(value, str) else value
    return result


def review_digest(row) -> str:
    return hashlib.sha256(json.dumps(
        review_payload(row), sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")).hexdigest()


def canonical_slug(topic: str, track: str) -> str:
    """Deterministic 32-char hex key for (topic, track). Case- and whitespace-insensitive."""
    raw = f"{topic.strip().lower()}:{track}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


class CanonicalApprovalUnavailable(RuntimeError):
    """Authoritative publication status is unavailable; never treat it as a draft miss."""


class CanonicalReviewPending(CanonicalApprovalUnavailable):
    """A durable unpublished row is not a cache miss or permission to regenerate."""


class CanonicalStore:
    async def ready_slugs(self, slugs: list[str] | tuple[str, ...]) -> set[str]:
        """Return approved canonicals the planner is allowed to open.

        Only explicitly approved durable rows count as ready; missing,
        pending, null and incomplete rows do not.
        """
        if teaching_held():
            return set()
        requested = list(dict.fromkeys(slug for slug in slugs if slug))
        if not requested:
            return set()
        from app.config import get_db_conn

        ready: set[str] = set()
        try:
            conn = await get_db_conn()
            try:
                rows = await conn.fetch(
                    'SELECT "topicSlug", COALESCE("pendingApproval",TRUE) AS pending, '
                    '("blocksJson" IS NOT NULL) AS has_blocks FROM "CanonicalLesson" '
                    'WHERE "topicSlug" = ANY($1::text[])',
                    requested,
                )
                ready = {str(row["topicSlug"]) for row in rows
                         if not row["pending"] and row["has_blocks"]}
            finally:
                await conn.close()
        except Exception as exc:
            logger.warning("[CanonicalStore] Ready-slug lookup failed; withholding teaching: %s", type(exc).__name__)
            return set()

        # Pending, null-status, incomplete and missing rows are not ready.
        if exact_review_required():
            verified = set()
            for slug in ready:
                try:
                    await self.approved_payload(slug)
                except Exception:
                    continue
                verified.add(slug)
            return verified
        return ready

    async def _redis_get(self, slug: str) -> Optional[str]:
        try:
            return await redis_client.get(f"{REDIS_PREFIX}{slug}")
        except Exception as e:
            logger.warning(f"[CanonicalStore] Redis GET failed: {e}")
            return None

    async def _redis_set(self, slug: str, value: str) -> None:
        try:
            await redis_client.set(f"{REDIS_PREFIX}{slug}", value, ex=None)
        except Exception as e:
            logger.warning(f"[CanonicalStore] Redis SET failed: {e}")

    async def _db_revision(self, slug: str) -> dict | None:
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            row = await conn.fetchrow('SELECT "contentRevision",COALESCE("pendingApproval",TRUE) AS "pendingApproval" FROM "CanonicalLesson" WHERE "topicSlug"=$1',slug)
            return dict(row) if row else None
        finally:
            await conn.close()

    async def _db_get(self, slug: str) -> Optional[dict]:
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            row = await conn.fetchrow(
                'SELECT id, topic, track, title, "blocksJson", "oasStandards", '
                '"researcherActivated", "agentName", "contentRevision", "contractVersion", "stagesJson", "skillOpportunitiesJson", "sharedFactsJson", "sharedSourcesJson", "realWorldContractJson", '
                'COALESCE("pendingApproval", TRUE) AS "pendingApproval", "needsReviewReason" '
                'FROM "CanonicalLesson" '
                'WHERE "topicSlug" = $1',
                slug,
            )
            if not row:
                return None
            if row["pendingApproval"]:
                raise CanonicalReviewPending("This canonical is awaiting review.")
            return {
                "content_revision": row["contentRevision"],
                "contract_version": row["contractVersion"],
                "stages": row["stagesJson"],
                "skill_opportunities": row["skillOpportunitiesJson"],
                "shared_facts": row["sharedFactsJson"],
                "shared_sources": row["sharedSourcesJson"],
                "real_world_contract": row["realWorldContractJson"],
                "id": row["id"],
                "topic_slug": slug,
                "topic": row["topic"],
                "track": row["track"],
                "title": row["title"],
                "blocks": row["blocksJson"],
                "oas_standards": row["oasStandards"],
                "researcher_activated": row["researcherActivated"],
                "agent_name": row["agentName"],
                "pending_approval": row["pendingApproval"],
                "needs_review_reason": row["needsReviewReason"],
            }
        finally:
            await conn.close()

    async def _db_write(self, slug: str, record: dict, pending: bool = False) -> None:
        from app.config import get_db_conn
        from datetime import datetime, timezone
        conn = await get_db_conn()
        try:
            # Use naive UTC datetime (asyncpg/PostgreSQL prefers naive timestamps)
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            result = await conn.execute(
                """
                INSERT INTO "CanonicalLesson" (
                    id, "topicSlug", topic, track, title,
                    "blocksJson", "oasStandards", "researcherActivated", "agentName",
                    "pendingApproval", "needsReviewReason", "updatedAt", "contentRevision", "contractVersion",
                    "stagesJson", "skillOpportunitiesJson", "sharedFactsJson", "sharedSourcesJson", "realWorldContractJson"
                ) VALUES ($1, $2, $3, $4::"Track", $5, $6::jsonb, $7::jsonb, $8, $9, $10, $11, $12, $13, $14, $15::jsonb, $16::jsonb, $17::jsonb, $18::jsonb, $19::jsonb)
                ON CONFLICT ("topicSlug") DO UPDATE SET
                    "contentRevision" = EXCLUDED."contentRevision",
                    "contractVersion" = EXCLUDED."contractVersion",
                    "stagesJson" = EXCLUDED."stagesJson",
                    "skillOpportunitiesJson" = EXCLUDED."skillOpportunitiesJson",
                    "sharedFactsJson" = EXCLUDED."sharedFactsJson",
                    "sharedSourcesJson" = EXCLUDED."sharedSourcesJson",
                    "realWorldContractJson" = EXCLUDED."realWorldContractJson",
                    title               = EXCLUDED.title,
                    "blocksJson"        = EXCLUDED."blocksJson",
                    "oasStandards"      = EXCLUDED."oasStandards",
                    "researcherActivated" = EXCLUDED."researcherActivated",
                    "agentName"         = EXCLUDED."agentName",
                    "pendingApproval"   = EXCLUDED."pendingApproval",
                    "needsReviewReason" = EXCLUDED."needsReviewReason",
                    "lastApprovedAt"    = NULL,
                    "approvedBy"        = NULL,
                    "approvedReviewDigest" = NULL,
                    "updatedAt"         = NOW()
                WHERE EXCLUDED."pendingApproval" IS TRUE
                   OR "CanonicalLesson"."pendingApproval" IS FALSE
                """,
                record["id"], slug, record["topic"], record["track"], record["title"],
                json.dumps(record["blocks"]), json.dumps(record["oas_standards"]),
                record["researcher_activated"], record["agent_name"],
                pending, record.get("needs_review_reason"), now,
                content_revision_of(record), int(record.get("contract_version") or 1),
                json.dumps(record.get("stages") or []), json.dumps(record.get("skill_opportunities") or []),
                json.dumps(record.get("shared_facts") or []), json.dumps(record.get("shared_sources") or []),
                json.dumps(record.get("real_world_contract")),
            )
            if result == "INSERT 0 0":
                raise CanonicalReviewPending("Cannot replace a canonical awaiting review with a self-published draft.")
        finally:
            await conn.close()

    async def approved_payload(self, slug: str, *, conn=None) -> dict:
        """Exact reviewed database content, not a cached or prior revision.

        A supplied transaction connection retains its FOR SHARE lock during
        learner writes. Unknown, legacy and modified revisions are withheld.
        """
        from app.config import get_db_conn
        own_conn = conn is None
        try:
            if own_conn:
                conn = await get_db_conn()
            row = await conn.fetchrow(
                f'SELECT {_REVIEW_FIELDS_SQL}, "approvedReviewDigest", "approvedBy", "lastApprovedAt" '
                'FROM "CanonicalLesson" WHERE "topicSlug"=$1 '
                'AND "pendingApproval" IS FALSE FOR SHARE', slug,
            )
            if not row or not row["approvedBy"] or not row["lastApprovedAt"]:
                raise CanonicalReviewPending("This exact canonical is not approved.")
            expected = row["approvedReviewDigest"]
            if not expected or review_digest(row) != expected:
                raise CanonicalReviewPending("This exact canonical is not approved.")
            return review_payload(row)
        except CanonicalApprovalUnavailable:
            raise
        except Exception as exc:
            raise CanonicalApprovalUnavailable("Cannot verify canonical publication status.") from exc
        finally:
            if own_conn and conn is not None:
                await conn.close()

    async def get(self, slug: str) -> Optional[dict]:
        """Check Redis against the authoritative database publication state.

        A missing row does not imply an approved repository fallback.
        """
        if teaching_held():
            raise CanonicalApprovalUnavailable("Teaching is held for review.")
        if exact_review_required():
            row = await self.approved_payload(slug)
            return {
                "id": row["id"], "topic_slug": row["topicSlug"], "topic": row["topic"],
                "track": row["track"], "title": row["title"],
                "blocks": row["blocksJson"], "oas_standards": row["oasStandards"],
                "content_revision": row["contentRevision"], "contract_version": row["contractVersion"],
                "stages": row["stagesJson"], "skill_opportunities": row["skillOpportunitiesJson"],
                "shared_facts": row["sharedFactsJson"], "shared_sources": row["sharedSourcesJson"],
                "real_world_contract": row["realWorldContractJson"],
                "researcher_activated": row["researcherActivated"], "agent_name": row["agentName"],
                "pending_approval": False,
            }
        raw = await self._redis_get(slug)
        record = None
        if raw:
            try:
                record = json.loads(raw)
                logger.info(f"[CanonicalStore] Redis HIT — {slug}")
            except (TypeError, ValueError):
                record = None

        try:
            if record is not None:
                revision = await self._db_revision(slug)
                if revision is None:
                    record = None
                elif revision["pendingApproval"]:
                    raise CanonicalReviewPending("This canonical is awaiting review.")
                elif str(revision['contentRevision'] or '') != content_revision_of(record):
                    record = await self._db_get(slug)
            else:
                record = await self._db_get(slug)
        except CanonicalReviewPending:
            # Never fall through to a repository fallback or a new author call.
            raise
        except Exception as exc:
            # A DB outage is not a cache miss. A stale cache can contain a
            # retired revision; treating it as approved or missing is unsafe
            # (a caller may regenerate a missing lesson at metered cost).
            logger.warning("[CanonicalStore] Approval lookup unavailable: %s", type(exc).__name__)
            raise CanonicalApprovalUnavailable("Cannot verify canonical publication status.") from exc

        # The authoritative durable row wins. A different repository
        # revision must not supersede an approved database revision without
        # going through private review. Built-ins are disabled in this product
        # after the authorized reset; an actual absence stays an absence.
        if record:
            await self._redis_set(slug, json.dumps(record))
        return record

    async def _redis_delete(self, slug: str) -> None:
        try:
            await redis_client.delete(f"{REDIS_PREFIX}{slug}")
        except Exception as e:
            logger.warning(f"[CanonicalStore] Redis DELETE failed (non-fatal): {e}")

    async def save(self, slug: str, record: dict, pending: bool = False) -> None:
        """Write to DB first (durable), then Redis only if not pending."""
        if (teaching_held() or exact_review_required()) and not pending:
            raise CanonicalApprovalUnavailable("Teaching is held for review.")
        # Store a content-derived revision, never a reusable caller-provided
        # version label. Include every learner/teacher field persisted by
        # _db_write so a changed key or source cannot share a cache revision.
        revision_payload = {
            "slug": slug, "topic": record.get("topic"), "track": record.get("track"),
            "title": record.get("title"), "blocks": record.get("blocks"),
            "oas_standards": record.get("oas_standards"),
            "researcher_activated": record.get("researcher_activated"),
            "agent_name": record.get("agent_name"),
            "contract_version": int(record.get("contract_version") or 1),
            "stages": record.get("stages") or [],
            "skill_opportunities": record.get("skill_opportunities") or [],
            "shared_facts": record.get("shared_facts") or [],
            "shared_sources": record.get("shared_sources") or [],
            "real_world_contract": record.get("real_world_contract"),
        }
        record["content_revision"] = hashlib.sha256(json.dumps(
            revision_payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
            allow_nan=False, default=str,
        ).encode("utf-8")).hexdigest()
        await self._db_write(slug, record, pending=pending)
        if not pending:
            await self._redis_set(slug, json.dumps(record))
        else:
            await self._redis_delete(slug)
        logger.info(
            f"[CanonicalStore] Saved canonical — {slug} ({record['topic']}) pending={pending}"
        )
        if pending:
            asyncio.create_task(_notify_review_needed(record))

    async def invalidate(self, slug: str) -> None:
        """Evict canonical from Redis cache (non-fatal). Next request re-fetches from DB."""
        await self._redis_delete(slug)
        logger.info(f"[CanonicalStore] Cache invalidated — {slug}")

    async def archive(self, slug: str, reason: str = "force_regenerate") -> bool:
        """
        Soft-delete a canonical lesson: mark pendingApproval=TRUE in DB and evict Redis.

        Preserves the DB row so xAPI statements retain their foreign key references.
        The row remains available to private review, while canonical_store.get()
        refuses it. Archiving never authorizes a learner-triggered fresh generation.

        Returns True if a row was archived, False if slug was not found.
        """
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            result = await conn.execute(
                'UPDATE "CanonicalLesson" '
                'SET "pendingApproval" = TRUE, "needsReviewReason" = $2, "approvedReviewDigest"=NULL, "updatedAt" = NOW() '
                'WHERE "topicSlug" = $1',
                slug, reason,
            )
            archived = result != "UPDATE 0"
        finally:
            await conn.close()

        # Always evict Redis regardless of whether the DB row existed —
        # a stale Redis entry must be cleared even if the DB update was a no-op.
        await self._redis_delete(slug)
        if archived:
            logger.info(f"[CanonicalStore] Archived canonical — slug={slug} reason={reason}")
        else:
            logger.info(f"[CanonicalStore] Archive no-op (slug not found in DB) — slug={slug}, Redis evicted anyway")
        return archived

    async def inspect_pending(self, slug: str) -> dict | None:
        """Private content/digest. Authorization is enforced by the admin route."""
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            row = await conn.fetchrow(
                f'SELECT {_REVIEW_FIELDS_SQL} FROM "CanonicalLesson" '
                'WHERE "topicSlug"=$1 AND "pendingApproval" IS TRUE', slug,
            )
            if not row:
                return None
            return {"expected_digest": review_digest(row), "content": review_payload(row)}
        finally:
            await conn.close()

    async def approve(self, slug: str, approved_by: str, expected_digest: str) -> bool:
        """Compare-and-set the exact inspected pending bytes under a row lock.

        This protects against stale review decisions. It does not independently
        attest the instructional correctness of the reviewer decision and never
        disables the global publication hold.
        """
        if not approved_by.strip() or not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
            return False
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            async with conn.transaction():
                row = await conn.fetchrow(
                    f'SELECT {_REVIEW_FIELDS_SQL} FROM "CanonicalLesson" '
                    'WHERE "topicSlug"=$1 AND "pendingApproval" IS TRUE FOR UPDATE', slug,
                )
                if not row or review_digest(row) != expected_digest:
                    return False
                # Revision/status compare on the locked row as defense-in-depth.
                result = await conn.execute(
                    'UPDATE "CanonicalLesson" '
                    'SET "pendingApproval" = FALSE, "needsReviewReason" = NULL, '
                    '"lastApprovedAt" = NOW(), "approvedBy" = $2, "updatedAt" = NOW(), "approvedReviewDigest"=$4 '
                    'WHERE "topicSlug" = $1 AND "pendingApproval" IS TRUE AND "contentRevision"=$3',
                    slug, approved_by, row["contentRevision"], expected_digest,
                )
                if result != "UPDATE 1":
                    return False
        finally:
            await conn.close()
        # Never publish a separately looked-up row after approval (a concurrent
        # later edit may have replaced it). Redis gets revalidated on next read.
        await self._redis_delete(slug)
        logger.info("[CanonicalStore] Exact revision approved — %s", slug)
        return True

    async def _db_get_any(self, slug: str) -> Optional[dict]:
        """Fetch canonical regardless of pendingApproval status (for internal use)."""
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            row = await conn.fetchrow(
                'SELECT id, topic, track, title, "blocksJson", "oasStandards", '
                '"researcherActivated", "agentName", "contentRevision", "contractVersion", "stagesJson", "skillOpportunitiesJson", "sharedFactsJson", "sharedSourcesJson", "realWorldContractJson", '
                'COALESCE("pendingApproval", FALSE) AS "pendingApproval", "needsReviewReason" '
                'FROM "CanonicalLesson" WHERE "topicSlug" = $1',
                slug,
            )
            if not row:
                return None
            return {
                "content_revision": row["contentRevision"],
                "contract_version": row["contractVersion"],
                "stages": row["stagesJson"],
                "skill_opportunities": row["skillOpportunitiesJson"],
                "shared_facts": row["sharedFactsJson"],
                "shared_sources": row["sharedSourcesJson"],
                "real_world_contract": row["realWorldContractJson"],
                "id": row["id"],
                "topic_slug": slug,
                "topic": row["topic"],
                "track": row["track"],
                "title": row["title"],
                "blocks": row["blocksJson"],
                "oas_standards": row["oasStandards"],
                "researcher_activated": row["researcherActivated"],
                "agent_name": row["agentName"],
                "pending_approval": row["pendingApproval"],
                "needs_review_reason": row["needsReviewReason"],
            }
        finally:
            await conn.close()

    async def list_pending(self) -> list[dict]:
        """Return all canonicals awaiting admin review."""
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            rows = await conn.fetch(
                f'SELECT {_REVIEW_FIELDS_SQL}, "needsReviewReason", "updatedAt" '
                'FROM "CanonicalLesson" WHERE "pendingApproval" = TRUE '
                'ORDER BY "updatedAt" DESC',
            )
            return [
                {
                    "slug": r["topicSlug"],
                    "topic": r["topic"],
                    "track": r["track"],
                    "title": r["title"],
                    "needs_review_reason": r["needsReviewReason"],
                    "expected_digest": review_digest(r),
                    "updated_at": r["updatedAt"].isoformat() if r["updatedAt"] else None,
                }
                for r in rows
            ]
        finally:
            await conn.close()

    async def get_by_track(self, track: str, limit: int = 50) -> list[dict]:
        """
        Return all canonicals for a given track (excluding pending approval).

        Used for ZPD auto-selection when no explicit topic is provided.
        Returns list of dicts with topicSlug, topic, title.
        """
        if teaching_held() or exact_review_required():
            return []
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            rows = await conn.fetch(
                'SELECT "topicSlug", topic, title '
                'FROM "CanonicalLesson" '
                'WHERE track = $1::"Track" '
                'AND "pendingApproval" IS FALSE '
                'ORDER BY "updatedAt" DESC '
                'LIMIT $2',
                track, limit,
            )
            return [
                {
                    "topic_slug": r["topicSlug"],
                    "topic": r["topic"],
                    "title": r["title"],
                }
                for r in rows
            ]
        finally:
            await conn.close()


async def _notify_review_needed(record: dict) -> None:
    """Fire-and-forget HITL notification when a canonical needs admin review."""
    topic = record.get("topic", "unknown")
    track = record.get("track", "unknown")
    slug = record.get("topic_slug", "")
    reason = record.get("needs_review_reason", "unknown")
    msg = (
        f"[Adeline] New canonical needs review: '{topic}' ({track}) — "
        f"reason: {reason}. "
        f"Approve at POST /brain/api/admin/tasks/canonicals/{slug}/approve"
    )
    webhook_url = os.getenv("ADMIN_REVIEW_WEBHOOK_URL", "")
    if webhook_url:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(webhook_url, json={"text": msg})
            logger.info(f"[CanonicalReview] Webhook notified for slug={slug}")
        except Exception as e:
            logger.warning(f"[CanonicalReview] Webhook failed (non-fatal): {e} — {msg}")
    else:
        logger.warning(f"[CanonicalReview] {msg}")


canonical_store = CanonicalStore()
