"""Run isolated store methods without external dependencies."""
import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]


class CanonicalPublicationStoreTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "_isolated_reviewed_canonical_store", ROOT / "app/connections/canonical_store.py")
        self.module = importlib.util.module_from_spec(spec)
        redis = types.ModuleType("app.connections.redis_client")
        redis.redis_client = AsyncMock()
        hold = types.ModuleType("app.curriculum.teaching_hold")
        hold.teaching_held = lambda: os.getenv("CURRICULUM_TEACHING_HOLD") == "true"
        with patch.dict(sys.modules, {redis.__name__: redis, hold.__name__: hold}):
            spec.loader.exec_module(self.module)
        self.store = self.module.CanonicalStore()

    async def test_read_does_not_trust_redis_or_fallback(self):
        approved = {"content_revision": "reviewed"}
        with (patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "false"}),
              patch.object(self.store, "_db_get", AsyncMock(return_value=approved)) as db,
              patch.object(self.store, "_redis_get", AsyncMock(return_value='{"bad":true}')) as cache):
            self.assertEqual(await self.store.get("slug"), approved)
            db.assert_awaited_once_with("slug")
            cache.assert_not_awaited()
            db.return_value = None
            self.assertIsNone(await self.store.get("slug"))
            cache.assert_not_awaited()

    async def test_outage_not_miss(self):
        with (patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "false"}),
              patch.object(self.store, "_db_get", AsyncMock(side_effect=ConnectionError)),
              patch.object(self.store, "_redis_get", AsyncMock()) as cache):
            with self.assertRaises(self.module.CanonicalApprovalUnavailable):
                await self.store.get("slug")
            cache.assert_not_awaited()

    async def test_legacy_false_save_cannot_publish(self):
        record = {"id": "slug", "topic": "draft", "blocks": []}
        with (patch.object(self.store, "_db_write", AsyncMock()) as write,
              patch.object(self.store, "_redis_delete", AsyncMock()) as delete,
              patch.object(self.store, "_redis_set", AsyncMock()) as publish):
            await self.store.save("slug", record, pending=False)
            write.assert_awaited_once_with("slug", record, pending=True)
            delete.assert_awaited_once_with("slug")
            publish.assert_not_awaited()

    async def test_slug_only_approval_refused(self):
        with self.assertRaises(self.module.CanonicalApprovalUnavailable):
            await self.store.approve("slug", approved_by="admin")


if __name__ == "__main__":
    unittest.main()
