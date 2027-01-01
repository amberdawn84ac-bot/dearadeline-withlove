"""Subscription writes require a service secret and reads are account-owned."""
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import subscriptions

SECRET = "disposable-billing-test-secret-" * 2
PAYLOAD = {
    "user_id": "other", "stripe_customer_id": "cus_test",
    "stripe_subscription_id": "sub_test", "stripe_price_id": "price_test",
    "tier": "FAMILY", "status": "TRIALING",
    "current_period_end": "2099-01-06T00:00:00Z",
    "stripe_generation": 100, "event_created": 120,
    "observed_at_ms": 120001, "event_id": "evt_fixture",
}


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(subscriptions.router)
    app.dependency_overrides[subscriptions.get_current_user_id] = lambda: "learner"
    monkeypatch.setenv("STRIPE_BRAIN_SYNC_SECRET", SECRET)
    return TestClient(app)


def test_ordinary_user_cannot_read_or_mutate_another_subscription(client, monkeypatch):
    conn = AsyncMock(side_effect=AssertionError("Unauthorized requests must never open a database"))
    monkeypatch.setattr(subscriptions, "_get_conn", conn)
    assert client.get("/subscriptions/other").status_code == 403
    assert client.post("/subscriptions/upsert", json=PAYLOAD).status_code == 403
    assert client.post("/subscriptions/cancel", json={"stripe_subscription_id": "sub_test"}).status_code == 403
    assert client.post("/subscriptions/upsert", json=PAYLOAD,
                       headers={"X-Adeline-Billing-Sync": "wrong"}).status_code == 403
    conn.assert_not_awaited()


def test_missing_service_config_fails_closed(client, monkeypatch):
    monkeypatch.delenv("STRIPE_BRAIN_SYNC_SECRET")
    assert client.post("/subscriptions/upsert", json=PAYLOAD).status_code == 503


def test_signed_relay_can_update_existing_account_and_cancel_is_idempotent(client, monkeypatch):
    conn = AsyncMock()
    @asynccontextmanager
    async def transaction():
        yield
    conn.transaction = MagicMock(side_effect=transaction)
    conn.fetchval.side_effect = ["other", False]
    row = {"userId": "other", "stripeCustomerId": "cus_test",
           "stripeSubscriptionId": "sub_test", "tier": "FAMILY",
           "status": "TRIALING", "currentPeriodEnd": None,
           "cancelAtPeriodEnd": False}
    conn.fetchrow.side_effect = [None, None, row]
    conn.fetch.return_value = []
    conn.execute.return_value = "UPDATE 0"
    monkeypatch.setattr(subscriptions, "_get_conn", AsyncMock(return_value=conn))
    headers = {"X-Adeline-Billing-Sync": SECRET}
    assert client.post("/subscriptions/upsert", json=PAYLOAD, headers=headers).json()["status"] == "TRIALING"
    assert client.post("/subscriptions/cancel", json={"stripe_subscription_id": "sub_test"},
                       headers=headers).json() == {"ok": True, "matched": False}
    conn.fetchval.side_effect = [None]
    conn.execute.reset_mock()
    assert client.post("/subscriptions/upsert", json=PAYLOAD, headers=headers).status_code == 404
    # Transaction lock is permitted; no table INSERT/UPDATE may follow.
    assert conn.execute.await_count == 1
    assert "pg_advisory_xact_lock" in conn.execute.call_args.args[0]

