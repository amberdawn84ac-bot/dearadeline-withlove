"""
Subscriptions API — /subscriptions/*

Stores Stripe subscription state so the webhook handler (in adeline-ui)
can record what tier a user is on without needing a separate DB connection
in Next.js.

Routes:
  POST /subscriptions/upsert   — create or update subscription record
  GET  /subscriptions/{user_id} — fetch subscription for a user
  POST /subscriptions/cancel   — mark subscription canceled

Persistence: asyncpg → Supabase "Subscription" table (see migration
  prisma/migrations/20260521_add_subscription/migration.sql).
"""
import hmac
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.api.middleware import get_current_user_id

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


class SubscriptionUpsert(BaseModel):
    user_id:               str
    stripe_customer_id:    str
    stripe_subscription_id: str
    stripe_price_id:       str
    tier:                  Literal["FREE", "STUDENT", "FAMILY", "COOP"]
    status:                Literal["ACTIVE", "TRIALING", "PAST_DUE", "CANCELED", "INACTIVE"]
    current_period_end:    str   # ISO datetime string
    cancel_at_period_end:  bool = False
    # Generation identifies replacement subscriptions; event time and retrieval
    # start fence late provider snapshots for a single subscription.
    stripe_generation:     int = Field(gt=0)
    event_created:         int = Field(gt=0)
    observed_at_ms:        int = Field(gt=0)
    event_id:              str = Field(min_length=1, max_length=255)


class SubscriptionCancel(BaseModel):
    stripe_subscription_id: str = Field(min_length=1, max_length=255)


class SubscriptionRecord(BaseModel):
    user_id:               str
    stripe_customer_id:    Optional[str] = None
    stripe_subscription_id: Optional[str] = None
    tier:                  str = "FREE"
    status:                str = "ACTIVE"
    current_period_end:    Optional[str] = None
    cancel_at_period_end:  bool = False
    legacy_grant_tier:     Optional[str] = None
    new_learner_capacity:  int = 1


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _get_conn():
    from app.config import get_db_conn
    return await get_db_conn()


def _row_to_record(row) -> SubscriptionRecord:
    """Convert an asyncpg Record to a SubscriptionRecord."""
    period_end = row["currentPeriodEnd"]
    return SubscriptionRecord(
        user_id=row["userId"],
        stripe_customer_id=row["stripeCustomerId"],
        stripe_subscription_id=row["stripeSubscriptionId"],
        tier=row["tier"],
        status=row["status"],
        current_period_end=period_end.isoformat() if period_end else None,
        cancel_at_period_end=row["cancelAtPeriodEnd"],
        legacy_grant_tier=_legacy_tier(row),
        new_learner_capacity=CAPACITY[effective_tier(row)],
    )


CAPACITY = {"FREE": 1, "STUDENT": 1, "FAMILY": 5, "COOP": 40}
# Serialize low-volume verified billing writes. Combined with the parent row
# lock shared by capacity creation, this fences concurrent cancellation and
# subscription replacement without holding a DB lock during provider I/O.
BILLING_WRITE_LOCK = 487901724


def _legacy_tier(row) -> Optional[str]:
    if not row:
        return None
    saved = row.get("legacyTier")
    if saved in CAPACITY and saved != "FREE":
        return saved
    # Historical backfill and invite onboarding wrote ACTIVE STUDENT grants
    # with no Stripe identity. Preserve them even through future paid changes.
    if not row.get("stripeSubscriptionId") and row.get("status") == "ACTIVE":
        tier = row.get("tier")
        if tier in CAPACITY and tier != "FREE":
            return tier
    return None


def effective_tier(row, now: Optional[datetime] = None) -> str:
    """New-seat tier only; never deny existing learner access or read records."""
    now = now or datetime.now(timezone.utc)
    legacy = _legacy_tier(row) or "FREE"
    paid = "FREE"
    if row and row.get("stripeSubscriptionId") and row.get("status") in {"ACTIVE", "TRIALING"}:
        period = row.get("currentPeriodEnd")
        if period is not None:
            if period.tzinfo is None:
                period = period.replace(tzinfo=timezone.utc)
            if period > now and row.get("tier") in CAPACITY:
                paid = row["tier"]
    return max((legacy, paid), key=lambda tier: (CAPACITY[tier], tier != "FREE"))


async def get_user_tier(user_id: str) -> str:
    """Report effective direct tier. This does not gate existing lessons."""
    try:
        conn = await _get_conn()
        try:
            row = await conn.fetchrow(
                'SELECT * FROM "Subscription" WHERE "userId" = $1', user_id,
            )
        finally:
            await conn.close()
        return effective_tier(row)
    except Exception:
        logger.warning("[Subscription] tier lookup failed")
        return "FREE"


async def assert_parent_creation_capacity(conn, parent_id: str) -> None:
    """Run inside the same transaction as a NEW parent-created learner.

    The owner must separately enable commercial seat enforcement. Claims and
    re-consent of existing learners deliberately never invoke this helper.
    Billing changes never alter existing student links or learning records.
    """
    if os.getenv("BILLING_CAPACITY_ENFORCED") != "true":
        return
    if not await conn.fetchval(
        """SELECT id FROM "User" WHERE id=$1 AND role='PARENT' FOR UPDATE""", parent_id,
    ):
        raise HTTPException(403, "Parent role required")
    row = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', parent_id)
    count = await conn.fetchval(
        """SELECT count(*) FROM "User" WHERE "parentId"=$1 AND role='STUDENT'""", parent_id,
    )
    limit = CAPACITY[effective_tier(row)]
    if count >= limit:
        raise HTTPException(
            409,
            f"Your plan supports {limit} learner account(s). Existing learners and records stay available; "
            "new learner creation requires available capacity.",
        )


def _snapshot_action(current, state, body: SubscriptionUpsert) -> str:
    """Pure decision; callers lock billing and account rows before reading."""
    if state:
        if state.get("userId") not in {None, body.user_id}:
            return "conflict"
        if state.get("canceled"):
            return "ignore"
        if state.get("generation") not in {None, body.stripe_generation}:
            return "conflict"
    if not current or not current.get("stripeSubscriptionId"):
        return "apply"
    existing_id = current["stripeSubscriptionId"]
    generation = current.get("stripeGeneration")
    if existing_id != body.stripe_subscription_id:
        if generation is None:
            # No trusted historical generation. Never overwrite an older row
            # without reconciliation unless we know that row was canceled.
            return "apply" if current.get("status") == "CANCELED" else "conflict"
        if body.stripe_generation < generation:
            return "ignore"
        if body.stripe_generation == generation:
            return "conflict"  # Same-second replacement cannot be safely ordered.
        return "apply"
    if current.get("status") == "CANCELED":
        return "ignore"  # Legacy cancellation before the tombstone migration.
    if generation is not None and generation != body.stripe_generation:
        return "conflict"
    old_order = (current.get("stripeEventCreated") or 0, current.get("stripeObservationMs") or 0)
    new_order = (body.event_created, body.observed_at_ms)
    if current.get("stripeEventId") == body.event_id:
        return "ignore"
    if new_order < old_order:
        return "ignore"
    if new_order == old_order:
        return "conflict"
    return "apply"


# ── Routes ────────────────────────────────────────────────────────────────────

def verify_billing_sync(secret: Optional[str] = Header(default=None, alias="X-Adeline-Billing-Sync")):
    """Only the verified Stripe relay may mutate payment state."""
    configured = os.getenv("STRIPE_BRAIN_SYNC_SECRET", "")
    if len(configured) < 32:
        raise HTTPException(503, "Billing synchronization is not configured.")
    if not secret or not hmac.compare_digest(secret.encode(), configured.encode()):
        raise HTTPException(403, "Billing service authorization required.")


@router.post("/upsert", response_model=SubscriptionRecord)
async def upsert_subscription(body: SubscriptionUpsert, _auth=Depends(verify_billing_sync)):
    """Create or update a subscription record (called by Stripe webhook handler)."""
    period_end: Optional[datetime] = None
    try:
        period_end = datetime.fromisoformat(body.current_period_end.replace("Z", "+00:00"))
        if period_end.tzinfo is None:
            raise ValueError("Timezone required")
    except (ValueError, AttributeError):
        raise HTTPException(422, "Invalid subscription period.")

    if body.status == "CANCELED":
        raise HTTPException(422, "Use the terminal cancellation relay.")
    try:
        conn = await _get_conn()
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1::bigint)", BILLING_WRITE_LOCK)
                if not await conn.fetchval("""SELECT id FROM "User" WHERE id=$1 AND role='PARENT' FOR UPDATE""", body.user_id):
                    raise HTTPException(404, "Billing parent account not found.")
                # Existing Stripe identities cannot be reassigned across parents.
                if await conn.fetchval(
                    'SELECT EXISTS(SELECT 1 FROM "Subscription" WHERE "stripeSubscriptionId"=$1 AND "userId"<>$2)',
                    body.stripe_subscription_id, body.user_id,
                ):
                    raise HTTPException(409, "Billing subscription ownership conflict.")
                row = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', body.user_id)
                state = await conn.fetchrow(
                    'SELECT * FROM "StripeSubscriptionState" WHERE "stripeSubscriptionId"=$1', body.stripe_subscription_id,
                )
                action = _snapshot_action(row, state, body)
                if action == "conflict":
                    raise HTTPException(409, "Billing state ordering or ownership requires reconciliation.")
                if action == "ignore":
                    # Deletion-before-create can leave no Subscription row.
                    return _row_to_record(row) if row else SubscriptionRecord(user_id=body.user_id)
                await conn.execute(
                    """INSERT INTO "StripeSubscriptionState" ("stripeSubscriptionId","userId","generation")
                       VALUES ($1,$2,$3) ON CONFLICT ("stripeSubscriptionId") DO UPDATE
                       SET "userId"=EXCLUDED."userId","generation"=EXCLUDED."generation" """,
                    body.stripe_subscription_id, body.user_id, body.stripe_generation,
                )
                await conn.execute(
                    """
                    INSERT INTO "Subscription"
                      ("id","userId","stripeCustomerId","stripeSubscriptionId",
                       "stripePriceId","tier","status","currentPeriodEnd",
                       "cancelAtPeriodEnd","legacyTier","stripeGeneration","stripeEventCreated",
                       "stripeObservationMs","stripeEventId","createdAt","updatedAt")
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,now(),now())
                    ON CONFLICT ("userId") DO UPDATE SET
                      "stripeCustomerId"=EXCLUDED."stripeCustomerId",
                      "stripeSubscriptionId"=EXCLUDED."stripeSubscriptionId",
                      "stripePriceId"=EXCLUDED."stripePriceId",
                      "tier"=EXCLUDED."tier",
                      "status"=EXCLUDED."status",
                      "currentPeriodEnd"=EXCLUDED."currentPeriodEnd",
                      "cancelAtPeriodEnd"=EXCLUDED."cancelAtPeriodEnd",
                      "legacyTier"=COALESCE("Subscription"."legacyTier", EXCLUDED."legacyTier"),
                      "stripeGeneration"=EXCLUDED."stripeGeneration",
                      "stripeEventCreated"=EXCLUDED."stripeEventCreated",
                      "stripeObservationMs"=EXCLUDED."stripeObservationMs",
                      "stripeEventId"=EXCLUDED."stripeEventId",
                      "updatedAt"=now()
                    """,
                    str(uuid.uuid4()),body.user_id,body.stripe_customer_id,body.stripe_subscription_id,
                    body.stripe_price_id,body.tier,body.status,period_end,body.cancel_at_period_end,
                    _legacy_tier(row),body.stripe_generation,body.event_created,body.observed_at_ms,body.event_id,
                )
                row = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', body.user_id)
                return _row_to_record(row)
        finally:
            await conn.close()
    except HTTPException:
        raise
    except Exception:
        logger.exception("[Subscription] Upsert failed")
        raise HTTPException(status_code=500, detail="Failed to persist subscription")


@router.get("/{user_id}", response_model=SubscriptionRecord)
async def get_subscription(user_id: str, _auth: str = Depends(get_current_user_id)):
    """Fetch only the signed-in account subscription."""
    if user_id != _auth:
        raise HTTPException(403, "Subscription belongs to another account.")
    try:
        conn = await _get_conn()
        try:
            row = await conn.fetchrow(
                'SELECT * FROM "Subscription" WHERE "userId" = $1', user_id
            )
        finally:
            await conn.close()
        if row:
            return _row_to_record(row)
    except Exception as e:
        logger.warning(f"[Subscription] Fetch failed: {e}")
        raise HTTPException(503, "Subscription lookup temporarily unavailable.")
    return SubscriptionRecord(user_id=user_id)


@router.post("/cancel")
async def cancel_subscription(body: SubscriptionCancel, _auth=Depends(verify_billing_sync)):
    """Cancel only the named Stripe ID; terminal tombstones fence late writes."""
    sub_id = body.stripe_subscription_id
    try:
        conn = await _get_conn()
        try:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock($1::bigint)", BILLING_WRITE_LOCK)
                # Serialize with creation of capacity on the currently affected household.
                owners = await conn.fetch(
                    'SELECT "userId" FROM "Subscription" WHERE "stripeSubscriptionId"=$1 ORDER BY "userId"', sub_id,
                )
                for owner in owners:
                    await conn.fetchval('SELECT id FROM "User" WHERE id=$1 FOR UPDATE', owner["userId"])
                await conn.execute(
                    """INSERT INTO "StripeSubscriptionState" ("stripeSubscriptionId","canceled")
                       VALUES ($1,TRUE) ON CONFLICT ("stripeSubscriptionId") DO UPDATE SET "canceled"=TRUE""", sub_id,
                )
                result = await conn.execute(
                    """
                    UPDATE "Subscription"
                    SET "status"='CANCELED',"tier"='FREE',"updatedAt"=now()
                    WHERE "stripeSubscriptionId"=$1 AND "status"<>'CANCELED'
                    """, sub_id,
                )
        finally:
            await conn.close()
        return {"ok": True, "matched": False} if result == "UPDATE 0" else {"ok": True}
    except HTTPException:
        raise
    except Exception:
        logger.exception("[Subscription] Cancel failed")
        raise HTTPException(status_code=500, detail="Failed to cancel subscription")
