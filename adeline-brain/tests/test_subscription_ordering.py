"""Billing policy checks, including disposable PostgreSQL transactional acceptance."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import subscriptions as billing
from tests.fixtures_quality_accounts import quality_accounts as _quality_accounts  # noqa: F401
from tests.fixtures_quality_accounts import requires_db, headers_for


NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)


def payload(**changes):
    values = {
        "user_id": "synthetic-parent", "stripe_customer_id": "cus_local",
        "stripe_subscription_id": "sub_local", "stripe_price_id": "price_local",
        "tier": "FAMILY", "status": "ACTIVE", "current_period_end": "2099-01-01T00:00:00Z",
        "stripe_generation": 100, "event_created": 120,
        "observed_at_ms": 120001, "event_id": "evt_local",
    }
    return billing.SubscriptionUpsert(**{**values, **changes})


@pytest.mark.parametrize("status", ["PAST_DUE", "INACTIVE", "CANCELED"])
def test_paid_status_never_revokes_historical_grants(status):
    row = {"stripeSubscriptionId": "sub_local", "tier": "COOP",
           "status": status, "currentPeriodEnd": NOW + timedelta(days=1),
           "legacyTier": "STUDENT"}
    assert billing.effective_tier(row, NOW) == "STUDENT"
    assert billing.CAPACITY[billing.effective_tier(row, NOW)] == 1
    row.pop("legacyTier")
    assert billing.effective_tier(row, NOW) == "FREE"


def test_capacity_and_expiry():
    assert billing.effective_tier(None, NOW) == "FREE"
    assert billing.effective_tier({"tier": "STUDENT", "status": "ACTIVE"}, NOW) == "STUDENT"
    for tier, limit in [("STUDENT", 1), ("FAMILY", 5), ("COOP", 40)]:
        row = {"stripeSubscriptionId": "sub_local", "tier": tier, "status": "TRIALING",
               "currentPeriodEnd": NOW + timedelta(days=1)}
        assert billing.CAPACITY[billing.effective_tier(row, NOW)] == limit
        row["currentPeriodEnd"] = NOW - timedelta(seconds=1)
        assert billing.effective_tier(row, NOW) == "FREE"


def test_generation_and_observation_fences():
    current = {"stripeSubscriptionId": "sub_local", "stripeGeneration": 100,
               "stripeEventCreated": 120, "stripeObservationMs": 120002,
               "stripeEventId": "evt_new", "status": "ACTIVE"}
    assert billing._snapshot_action(current, None, payload()) == "ignore"
    assert billing._snapshot_action(current, None, payload(event_created=119, observed_at_ms=130000)) == "ignore"
    assert billing._snapshot_action(current, None, payload(observed_at_ms=120003, event_id="evt_new")) == "ignore"
    assert billing._snapshot_action(current, None, payload(observed_at_ms=120002)) == "conflict"
    assert billing._snapshot_action(current, None, payload(observed_at_ms=120003)) == "apply"
    assert billing._snapshot_action(current, None, payload(stripe_subscription_id="sub_older", stripe_generation=99)) == "ignore"
    assert billing._snapshot_action(current, None, payload(stripe_subscription_id="sub_same_second")) == "conflict"
    assert billing._snapshot_action(current, None, payload(stripe_subscription_id="sub_newer", stripe_generation=101)) == "apply"
    assert billing._snapshot_action(current, {"canceled": True}, payload()) == "ignore"
    assert billing._snapshot_action(current, {"userId": "other"}, payload()) == "conflict"
    assert billing._snapshot_action({**current, "stripeGeneration": None}, None, payload(stripe_subscription_id="sub_newer")) == "conflict"


@requires_db
@pytest.mark.asyncio
async def test_transactional_ordering_and_new_capacity_preserve_existing_records(quality_accounts, monkeypatch):
    a = quality_accounts
    suffix = uuid4().hex
    old, new, never_created = (f"sub-{x}-{suffix}" for x in ("old", "new", "deleted"))
    ids = [old, new, never_created]
    marker = f"prior-work-{suffix}"
    secret = "synthetic-local-relay-secret-not-production"
    monkeypatch.setenv("STRIPE_BRAIN_SYNC_SECRET", secret)
    monkeypatch.setenv("BILLING_CAPACITY_ENFORCED", "true")
    relay = {"X-Adeline-Billing-Sync": secret}
    conn = a.conn

    async def upsert(**changes):
        body = payload(user_id=a.parent, stripe_subscription_id=old, **changes)
        return await a.client.post("/subscriptions/upsert", headers=relay, json=body.model_dump())

    async def event(sub_id=old, **changes):
        defaults = {"user_id": a.parent, "stripe_subscription_id": sub_id, **changes}
        return await a.client.post("/subscriptions/upsert", headers=relay, json=payload(**defaults).model_dump())

    async def cancel(sub_id):
        return await a.client.post("/subscriptions/cancel", headers=relay, json={"stripe_subscription_id": sub_id})

    async def check_capacity(allowed):
        async with conn.transaction():
            if allowed:
                await billing.assert_parent_creation_capacity(conn, a.parent)
            else:
                with pytest.raises(HTTPException) as exc:
                    await billing.assert_parent_creation_capacity(conn, a.parent)
                assert exc.value.status_code == 409

    async def assert_history():
        assert await conn.fetchval('SELECT count(*) FROM "User" WHERE "parentId"=$1', a.parent) == 2
        assert await conn.fetchval(
            'SELECT count(*) FROM student_journal WHERE student_id=$1 AND lesson_id=$2',
            a.learner, marker,
        ) == 1
        row = await a.client.get(f"/subscriptions/{a.learner}", headers=headers_for(a.learner))
        assert row.status_code == 200
        assert row.json()["tier"] == "STUDENT"  # Independent historical child grant.

    try:
        # Simulate historic migration grants for parent and child, no Stripe identity.
        for uid in [a.parent, a.learner]:
            await conn.execute(
                """INSERT INTO "Subscription" ("id","userId","tier","status")
                   VALUES ($1,$2,'STUDENT','ACTIVE')""", f"grant-{uid}", uid,
            )
        await conn.execute(
            """INSERT INTO student_journal (student_id,lesson_id,track,completed_blocks,sources_json,sealed_at)
               VALUES ($1,$2,'CREATION_SCIENCE',1,'[]',now())""", a.learner, marker,
        )
        await check_capacity(False)
        first = await upsert()
        assert first.status_code == 200, first.text
        assert first.json()["legacy_grant_tier"] == "STUDENT"
        assert first.json()["new_learner_capacity"] == 5
        await check_capacity(True)

        # Reverse-order simultaneous writes: either arrival order must retain
        # the later state (same signed second, later retrieval start).
        earlier = upsert(event_id="evt_earlier", event_created=121, observed_at_ms=121001, tier="COOP")
        later = upsert(event_id="evt_later", event_created=121, observed_at_ms=121002, status="PAST_DUE")
        responses = await asyncio.gather(earlier, later)
        assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
        current = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', a.parent)
        assert current["status"] == "PAST_DUE"
        assert current["stripeEventId"] == "evt_later"
        await check_capacity(False)

        # A later active recovery restores future capacity; old events do not.
        resumed = await upsert(event_id="evt_recovered", event_created=122, observed_at_ms=122001, tier="COOP")
        assert resumed.status_code == 200
        assert resumed.json()["new_learner_capacity"] == 40
        assert (await upsert(event_id="evt_earlier", event_created=121, observed_at_ms=130000)).status_code == 200
        await check_capacity(True)

        # Replacement wins regardless of a late old retrieval or old cancel.
        replacement = await event(new, stripe_generation=200, event_created=220, observed_at_ms=220001)
        assert replacement.status_code == 200
        assert (await upsert(event_id="evt_old_late", event_created=230, observed_at_ms=230001)).status_code == 200
        assert (await cancel(old)).status_code == 200
        row = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', a.parent)
        assert row["stripeSubscriptionId"] == new and row["status"] == "ACTIVE"
        assert (await cancel(new)).status_code == 200
        assert (await event(new, stripe_generation=200, event_created=240, observed_at_ms=240001)).status_code == 200
        assert (await cancel(new)).status_code == 200
        row = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', a.parent)
        assert row["status"] == "CANCELED" and row["legacyTier"] == "STUDENT"
        await check_capacity(False)

        # A delete received before any upsert still prevents resurrection.
        assert (await cancel(never_created)).status_code == 200
        assert (await event(never_created, stripe_generation=300, event_created=320, observed_at_ms=320001)).status_code == 200
        row = await conn.fetchrow('SELECT * FROM "Subscription" WHERE "userId"=$1', a.parent)
        assert row["stripeSubscriptionId"] == new and row["status"] == "CANCELED"

        # Billing relay can only write a parent account; sibling/child data stays untouched.
        denied = await event("sub-denied", user_id=a.sibling)
        assert denied.status_code == 404
        assert (await a.client.get(f"/subscriptions/{a.parent}", headers=headers_for(a.sibling))).status_code == 403
        await assert_history()
        # Disabled launch gate leaves alpha provisioning unaffected.
        monkeypatch.delenv("BILLING_CAPACITY_ENFORCED")
        await check_capacity(True)
    finally:
        await conn.execute('DELETE FROM "StripeSubscriptionState" WHERE "stripeSubscriptionId"=ANY($1::text[])', ids)
        await conn.execute('DELETE FROM "Subscription" WHERE "userId"=ANY($1::text[])', [a.parent, a.learner, a.sibling])


@requires_db
@pytest.mark.asyncio
async def test_concurrent_parent_creation_cannot_oversell_family_or_coop(quality_accounts, monkeypatch):
    a = quality_accounts
    conn = a.conn
    suffix = uuid4().hex[:12]
    monkeypatch.setenv("BILLING_CAPACITY_ENFORCED", "true")
    auth = headers_for(a.parent)
    added = []

    async def fill(count):
        for i in range(count):
            uid = f"billing-capacity-{suffix}-{len(added)}"
            await conn.execute(
                """INSERT INTO "User" (id,name,email,role,"parentId","coppaVerified")
                   VALUES ($1,$1,$2,'STUDENT',$3,TRUE)""", uid, f"{uid}@example.test", a.parent,
            )
            added.append(uid)

    async def create(name):
        return await a.client.post("/api/parent/students", headers=auth, json={
            "name": "Synthetic capacity check", "username": f"{name}_{suffix}",
            "pin": "1234", "grade_level": "8", "privacy_consent": True,
            "privacy_notice_version": "2026-08-23",
        })

    try:
        await conn.execute(
            """INSERT INTO "Subscription" ("id","userId","stripeSubscriptionId","tier","status","currentPeriodEnd")
               VALUES ($1,$2,$3,'FAMILY','ACTIVE','2099-01-01T00:00:00Z')""",
            f"capacity-{suffix}", a.parent, f"sub-capacity-{suffix}",
        )
        # Two existing children + two synthetic ones = four of five seats.
        await fill(2)
        r1, r2 = await asyncio.gather(create("one"), create("two"))
        for r in [r1, r2]:
            if r.status_code == 200:
                added.append(r.json()["id"])
        assert sorted([r1.status_code, r2.status_code]) == [200, 409], [r1.text, r2.text]
        assert await conn.fetchval('SELECT count(*) FROM "User" WHERE "parentId"=$1', a.parent) == 5
        # A downgrading household keeps all five identities but cannot create.
        await conn.execute(
            """UPDATE "Subscription" SET "tier"='STUDENT' WHERE "userId"=$1""", a.parent,
        )
        assert (await create("denied")).status_code == 409
        listing = await a.client.get("/api/parent/students", headers=auth)
        assert listing.status_code == 200 and len(listing.json()) == 5

        # Co-op count guards the actual 40th slot, not only configuration data.
        await conn.execute(
            """UPDATE "Subscription" SET "tier"='COOP' WHERE "userId"=$1""", a.parent,
        )
        await fill(34)
        r1, r2 = await asyncio.gather(create("three"), create("four"))
        for r in [r1, r2]:
            if r.status_code == 200:
                added.append(r.json()["id"])
        assert sorted([r1.status_code, r2.status_code]) == [200, 409], [r1.text, r2.text]
        assert await conn.fetchval('SELECT count(*) FROM "User" WHERE "parentId"=$1', a.parent) == 40
    finally:
        # Derive fixture-only IDs under the known synthetic parent so cleanup
        # also covers an unexpected extra successful request.
        records = await conn.fetch(
            'SELECT id FROM "User" WHERE "parentId"=$1 AND id<>ALL($2::text[])',
            a.parent, [a.learner, a.sibling],
        )
        ids = [record["id"] for record in records]
        await conn.execute('DELETE FROM "ChildPrivacyConsent" WHERE "studentId"=ANY($1::text[])', ids)
        await conn.execute('DELETE FROM student_profiles WHERE id=ANY($1::text[])', ids)
        await conn.execute('DELETE FROM "Subscription" WHERE "userId"=$1', a.parent)
        await conn.execute('DELETE FROM "User" WHERE id=ANY($1::text[])', ids)
