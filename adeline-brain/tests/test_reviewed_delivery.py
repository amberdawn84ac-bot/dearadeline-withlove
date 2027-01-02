"""Isolated fail-closed tests for immutable learner-copy projection."""
import copy
import json
import unittest
from unittest.mock import AsyncMock

from fastapi import HTTPException
from app.services.reviewed_delivery import (
    freeze_delivery, require_reviewed_delivery, reviewed_delivery_from_snapshot,
)


def document():
    return {
        "canonical_slug": "approved", "phase": "ready", "format_version": "openmaic-classroom-v1",
        "blueprint": {"scenes": [{"id": "a", "type": "explain"}]},
        "scenes": [{"id": "a", "type": "explain"}],
        "request": {"topic": "Home", "track": "HOMESTEADING", "level": "4", "targets": ["target"]},
        "source_context": [{"id": "one", "url": "https://example.invalid/source"}],
        "authoring_revision": "v1", "truth_policy_revision": "t1", "rubric_contract": "r1",
        "visual_contract": "v1", "skill_binding_contract": "s1", "curriculum_targets": [],
        "responses": {}, "private_drafts": {}, "position": {"revision": 0},
    }


def snapshot(doc):
    return {"topic_slug": "approved", "topic": "Home", "track": "HOMESTEADING",
            "blocks": [{"metadata": {
                "classroom": copy.deepcopy({k: doc[k] for k in ("format_version", "blueprint", "scenes")}),
                "reviewed_delivery": copy.deepcopy(freeze_delivery(doc)),
                "source_context": copy.deepcopy(doc["source_context"]),
                "skill_binding_contract": doc["skill_binding_contract"],
            }}]}


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_context_and_changed_learner_work_allowed(self):
        doc = document()
        original = snapshot(doc)
        conn = AsyncMock(fetchval=AsyncMock(return_value=json.dumps(original)))
        doc["responses"]["a"] = {"text": "student's own work"}
        doc["private_drafts"]["a"] = "unsubmitted"
        doc["position"]["revision"] = 2
        self.assertEqual(await require_reviewed_delivery(conn, doc), freeze_delivery(doc))
        self.assertIn("canonical_review_is_active", conn.fetchval.call_args.args[0])
        self.assertIn("FOR SHARE OF c", conn.fetchval.call_args.args[0])

    async def test_changed_sources_scene_request_or_hidden_contract_denied(self):
        original = snapshot(document())
        for mutate in (
            lambda x: x["source_context"][0].update(url="https://example.invalid/different"),
            lambda x: x["scenes"][0].update(answer="changed"),
            lambda x: x["request"].update(targets=["different"]),
            lambda x: x.update(authoring_revision="downgrade"),
            lambda x: x.update(unexpected_future_field="unknown"),
        ):
            changed = document()
            mutate(changed)
            conn = AsyncMock(fetchval=AsyncMock(return_value=original))
            with self.assertRaises(HTTPException) as raised:
                await require_reviewed_delivery(conn, changed)
            self.assertEqual(raised.exception.status_code, 423)

    async def test_missing_publication_fails_and_outage_fails_distinctly(self):
        for value, status in ((None, 423), (RuntimeError("database outage"), 503)):
            conn = AsyncMock(fetchval=AsyncMock(side_effect=value if isinstance(value, Exception) else None,
                                                return_value=None))
            with self.assertRaises(HTTPException) as raised:
                await require_reviewed_delivery(conn, document())
            self.assertEqual(raised.exception.status_code, status)

    async def test_private_state_cannot_enter_shared_review_package(self):
        original = snapshot(document())
        original["blocks"][0]["metadata"]["reviewed_delivery"]["private_drafts"] = {"a": "private"}
        self.assertIsNone(reviewed_delivery_from_snapshot(original))

    async def test_legacy_snapshot_without_exact_context_denied(self):
        original = snapshot(document())
        del original["blocks"][0]["metadata"]["reviewed_delivery"]
        self.assertIsNone(reviewed_delivery_from_snapshot(original))


if __name__ == "__main__":
    unittest.main()
