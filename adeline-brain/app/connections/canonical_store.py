"""
CanonicalStore — permanent lesson storage for the curriculum corpus.

Two-layer storage:
  1. Redis (fast, in-memory) — checked first, written on DB miss
  2. PostgreSQL CanonicalLesson table — source of truth, survives Redis eviction

Reviewed teaching reads from PostgreSQL's exact active review predicate.
Redis remains a cache only; never use it to establish authorization or replace
verified payload bytes. Writes always persist pending, even for callers using
the former pending=False signature.
"""
import hashlib
import json
import logging
import os
from typing import Optional

from app.connections.redis_client import redis_client
from app.curriculum.teaching_hold import teaching_held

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


def canonical_slug(topic: str, track: str) -> str:
    """Deterministic 32-char hex key for (topic, track). Case- and whitespace-insensitive."""
    raw = f"{topic.strip().lower()}:{track}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


class CanonicalApprovalUnavailable(RuntimeError):
    """Authoritative publication status is unavailable; never treat it as a draft miss."""


class CanonicalStore:
    async def ready_slugs(self, slugs: list[str] | tuple[str, ...]) -> set[str]:
        """Only exact, currently reviewed revisions are eligible for planning."""
        if teaching_held():
            return set()
        requested = list(dict.fromkeys(slug for slug in slugs if slug))
        if not requested:
            return set()
        from app.config import get_db_conn

        try:
            conn = await get_db_conn()
            try:
                rows = await conn.fetch(
                    'SELECT c."topicSlug" FROM "CanonicalLesson" c '
                    'WHERE c."topicSlug" = ANY($1::text[]) '
                    'AND canonical_review_is_active(c)',
                    requested,
                )
                return {str(row["topicSlug"]) for row in rows}
            finally:
                await conn.close()
        except Exception as exc:
            logger.warning("Canonical publication lookup unavailable: %s", type(exc).__name__)
            return set()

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
            row = await conn.fetchrow('SELECT "contentRevision",COALESCE("pendingApproval",FALSE) AS "pendingApproval" FROM "CanonicalLesson" WHERE "topicSlug"=$1',slug)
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
                'COALESCE("pendingApproval", FALSE) AS "pendingApproval", "needsReviewReason" '
                'FROM "CanonicalLesson" c '
                'WHERE c."topicSlug" = $1 AND canonical_review_is_active(c)',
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

    async def _db_write(self, slug: str, record: dict, pending: bool = False) -> None:
        from app.config import get_db_conn
        from datetime import datetime, timezone
        conn = await get_db_conn()
        try:
            # Use naive UTC datetime (asyncpg/PostgreSQL prefers naive timestamps)
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            await conn.execute(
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
                    "updatedAt"         = NOW()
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
        finally:
            await conn.close()

    async def get(self, slug: str) -> Optional[dict]:
        """Authoritative exact-review read. Never serve a cache/builtin fallback.

        A database error is not a cache miss and must not trigger generation.
        Learner-facing callers must also treat a true miss as pending review,
        not as permission to generate a live lesson.
        """
        if teaching_held():
            raise CanonicalApprovalUnavailable("Teaching is held for review.")
        try:
            return await self._db_get(slug)
        except Exception as exc:
            logger.warning("Approval lookup unavailable: %s", type(exc).__name__)
            raise CanonicalApprovalUnavailable("Cannot verify canonical publication status.") from exc

    async def _redis_delete(self, slug: str) -> None:
        try:
            await redis_client.delete(f"{REDIS_PREFIX}{slug}")
        except Exception as e:
            logger.warning(f"[CanonicalStore] Redis DELETE failed (non-fatal): {e}")

    async def save(self, slug: str, record: dict, pending: bool = True) -> None:
        """Authoring may write drafts only; approval has its own review transaction.

        Keep the pending argument for compatibility, but never honor False.
        The database fence independently enforces pending status.
        """
        if not content_revision_of(record):
            revision_payload = {k:record.get(k) for k in ('blocks','stages','skill_opportunities','shared_facts','shared_sources','real_world_contract')}
            record['content_revision'] = hashlib.sha256(json.dumps(revision_payload,sort_keys=True,default=str).encode()).hexdigest()[:24]
        else:
            record['content_revision'] = content_revision_of(record)
        await self._db_write(slug, record, pending=True)
        await self._redis_delete(slug)
        logger.info("Canonical draft stored — %s", slug)
        # Webhook review notification may expose generated personalized content
        # and cause duplicate alerts. Admin queue is authoritative; do not send it.

    async def invalidate(self, slug: str) -> None:
        """Evict canonical from Redis cache (non-fatal). Next request re-fetches from DB."""
        await self._redis_delete(slug)
        logger.info(f"[CanonicalStore] Cache invalidated — {slug}")

    async def archive(self, slug: str, reason: str = "force_regenerate") -> bool:
        """
        Soft-delete a canonical lesson: mark pendingApproval=TRUE in DB and evict Redis.

        Preserves the DB row so xAPI statements retain their foreign key references.
        The record is invisible to exact-review reads until a new review authorizes it.
        Learner requests must not trigger fresh teaching or automatic publication.

        Returns True if a row was archived, False if slug was not found.
        """
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            result = await conn.execute(
                'UPDATE "CanonicalLesson" '
                'SET "pendingApproval" = TRUE, "needsReviewReason" = $2, "updatedAt" = NOW() '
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

    async def approve(self, slug: str, approved_by: str = "") -> bool:
        """Reject the former mutable-slug approval contract."""
        raise CanonicalApprovalUnavailable("Exact independently reviewed snapshot approval is required.")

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
                'SELECT "topicSlug", topic, track, title, "needsReviewReason", "updatedAt", '
                'canonical_review_digest(canonical_review_snapshot(c)) AS digest '
                'FROM "CanonicalLesson" c WHERE "pendingApproval" = TRUE '
                'ORDER BY "updatedAt" DESC',
            )
            return [
                {
                    "slug": r["topicSlug"],
                    "digest": r["digest"],
                    "topic": r["topic"],
                    "track": r["track"],
                    "title": r["title"],
                    "needs_review_reason": r["needsReviewReason"],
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
        if teaching_held():
            return []
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            rows = await conn.fetch(
                'SELECT "topicSlug", topic, title '
                'FROM "CanonicalLesson" c '
                'WHERE c.track = $1::"Track" AND canonical_review_is_active(c) '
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
