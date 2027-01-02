"""Offline hold boundaries; runtime integration is separately exercised in CI."""

import ast
import importlib.util
import json
import os
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from fastapi import FastAPI, Depends

from app.curriculum.teaching_hold import require_teaching_open, teaching_held

ROOT = Path(__file__).resolve().parents[1]


class HoldFlagTests(unittest.TestCase):
    def test_unset_and_explicit_false_preserve_existing_operation(self):
        for value in ("", "0", "OFF", "False", "no"):
            with self.subTest(value=value), patch.dict(
                os.environ, {"CURRICULUM_TEACHING_HOLD": value}
            ):
                self.assertFalse(teaching_held())
                require_teaching_open()

    def test_explicit_and_mistyped_values_hold_fail_closed(self):
        for value in ("1", "TRUE", "on", "yes", "truue"):
            with self.subTest(value=value), patch.dict(
                os.environ, {"CURRICULUM_TEACHING_HOLD": value}
            ):
                with self.assertRaises(HTTPException) as raised:
                    require_teaching_open()
                self.assertEqual(raised.exception.status_code, 423)
                self.assertEqual(raised.exception.headers["Cache-Control"], "private, no-store")

    def test_http_refusal_contains_no_teaching_payload(self):
        app = FastAPI()

        @app.get("/teaching", dependencies=[Depends(require_teaching_open)])
        def teaching():
            raise AssertionError("held teaching path executed")

        with patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "true"}):
            result = TestClient(app).get("/teaching")
        self.assertEqual(result.status_code, 423)
        self.assertEqual(result.headers["Cache-Control"], "private, no-store")
        self.assertIn("saved work", result.json()["detail"])


class CanonicalStoreHoldTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Isolate the external Redis service dependency; exercise the real
        # store method with mocked authoritative reads/writes, never a live DB.
        spec = importlib.util.spec_from_file_location(
            "_isolated_canonical_store", ROOT / "app/connections/canonical_store.py"
        )
        self.mod = importlib.util.module_from_spec(spec)
        redis = types.ModuleType("app.connections.redis_client")
        redis.redis_client = AsyncMock()
        with patch.dict(sys.modules, {redis.__name__: redis}):
            spec.loader.exec_module(self.mod)
        self.store = self.mod.CanonicalStore()

    async def test_database_outage_never_serves_or_recaches_cached_teaching(self):
        stale = {"title": "not approved", "content_revision": "old"}
        with (
            patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "false"}),
            patch.object(self.store, "_redis_get", AsyncMock(return_value=json.dumps(stale))) as cache_read,
            patch.object(self.store, "_db_get", AsyncMock(side_effect=ConnectionError())),
            patch.object(self.store, "_redis_set", AsyncMock()) as cache_write,
        ):
            with self.assertRaises(self.mod.CanonicalApprovalUnavailable):
                await self.store.get("slug")
            cache_read.assert_not_awaited()
            cache_write.assert_not_awaited()

    async def test_database_outage_not_a_cache_miss_to_regenerate(self):
        with (
            patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "false"}),
            patch.object(self.store, "_redis_get", AsyncMock(return_value=None)),
            patch.object(self.store, "_db_get", AsyncMock(side_effect=ConnectionError())),
        ):
            with self.assertRaises(self.mod.CanonicalApprovalUnavailable):
                await self.store.get("slug")

    async def test_hold_short_circuits_cached_teaching_and_ready_listing(self):
        with (
            patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "true"}),
            patch.object(self.store, "_redis_get", AsyncMock()) as read_cache,
            patch.object(self.store, "_db_get", AsyncMock()) as read_db,
        ):
            self.assertEqual(await self.store.ready_slugs(["slug"]), set())
            self.assertEqual(await self.store.get_by_track("CREATION_SCIENCE"), [])
            with self.assertRaises(self.mod.CanonicalApprovalUnavailable):
                await self.store.get("slug")
            read_cache.assert_not_awaited()
            read_db.assert_not_awaited()

    async def test_pending_save_evicts_existing_cache_without_publication(self):
        record = {"id": "slug", "topic": "draft", "blocks": []}
        with (
            patch.object(self.store, "_db_write", AsyncMock()) as write,
            patch.object(self.store, "_redis_delete", AsyncMock()) as evict,
            patch.object(self.store, "_redis_set", AsyncMock()) as publish,
            patch.object(self.mod, "_notify_review_needed", AsyncMock()),
        ):
            await self.store.save("slug", record, pending=True)
            write.assert_awaited_once_with("slug", record, pending=True)
            evict.assert_awaited_once_with("slug")
            publish.assert_not_awaited()


def functions(path):
    return {
        n.name: n
        for n in ast.parse((ROOT / path).read_text()).body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def first_action(n):
    first = n.body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        first = n.body[1]
    return ast.unparse(first)


class HoldCoverageTests(unittest.TestCase):
    def test_every_classroom_route_is_deliberately_classified(self):
        tree = functions("app/api/classrooms.py")
        endpoints = {
            name for name, node in tree.items()
            if any(ast.unparse(d).startswith("router.") for d in node.decorator_list)
        }
        history = {"get_classroom_drafts", "list_saved_classroom_work"}
        hidden = {"list_classrooms"}
        locked = {
            "get_classroom", "prepare_classroom", "save_classroom_draft",
            "save_classroom_position", "save_response", "converse",
            "scene_materials", "assess_response",
        }
        self.assertEqual(endpoints, history | hidden | locked)
        for name in locked | {"generate_json", "public_state"}:
            self.assertEqual(first_action(tree[name]), "require_teaching_open()", name)
        for name in hidden | {"build_document"}:
            self.assertTrue(first_action(tree[name]).startswith("if teaching_held():"), name)
        for name in history:
            code = ast.unparse(tree[name])
            self.assertNotIn("require_teaching_open()", code)
            self.assertNotIn("teaching_held()", code)
            self.assertNotIn("conn.execute(", code)
            self.assertIn("verify_learner_author" if name.endswith("drafts") else "verify_student_access", code)

    def test_family_guides_and_scheduler_cannot_reteach_during_hold(self):
        tree = functions("app/api/unit_maps.py")
        for name in ("outline", "guide", "read", "save", "assign", "assign_journey", "adapt", "next_lesson", "weekly_prepare"):
            self.assertEqual(first_action(tree[name]), "require_teaching_open()", name)
        planned = ast.unparse(functions("app/api/curriculum.py")["plan_family_unit"])
        self.assertLess(planned.index("require_teaching_open()"), planned.index("conn = await get_db_conn()"))
        for path, names in {
            "scaffold": ("scaffold_response", "ask_context"),
            "genui": ("genui_callback", "genui_telemetry", "genui_remediate"),
            "conversation": ("conversation_stream",),
        }.items():
            routes = functions(f"app/api/{path}.py")
            for name in names:
                body = routes[name].body
                self.assertEqual(ast.unparse(body[2]), "require_teaching_open()", name)
        tree = functions("app/services/weekly_planning.py")
        self.assertEqual(first_action(tree["prepare"]), "require_teaching_open()")
        self.assertTrue(first_action(tree["scheduled_weekly_packs"]).startswith("if teaching_held():"))
        tree = functions("app/api/learning_plan.py")
        action = first_action(tree["_attach_individual_lessons"])
        self.assertTrue(action.startswith("if teaching_held():"))
        self.assertIn("'individual_lessons': []", action)
        self.assertIn("'canonical_ready': False", action)


class IsolatedReadOnlyHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_attempt_and_draft_remain_readable_with_hold_no_writes(self):
        # Compile the exact two route bodies without loading unrelated provider
        # and DB packages. Real router authentication/integration is tested
        # separately in test_curriculum_teaching_hold_integration.py.
        tree = functions("app/api/classrooms.py")
        compiled = []
        for name in ("get_classroom_drafts", "list_saved_classroom_work"):
            node = tree[name]
            node.decorator_list = []
            compiled.append(node)
        module = ast.Module(body=compiled, type_ignores=[])
        draft = {"scene": {"practice": {"text": "synthetic draft"}}}
        version = "openmaic-classroom-v1"
        history_row = {
            "id": "synthetic-attempt",
            "content": {"scene_id": "scene", "text": "synthetic prior work"},
            "createdAt": datetime(2026, 12, 1, tzinfo=timezone.utc),
            "planItemId": version + ":old-item",
            "title": "Old lesson title",
            "status": "saved",
            "review": {},
        }
        conn = AsyncMock()
        conn.fetch.return_value = [history_row]
        store = AsyncMock()
        store.get.return_value = {"metadata": {"phase": "ready", "private_drafts": draft}}
        env = {
            "Response": Response,
            "HTTPException": HTTPException,
            "Depends": Depends,
            "verify_student_access": lambda: None,
            "verify_learner_author": lambda: None,
            "student_experience_store": store,
            "document_from": lambda record: record.get("metadata"),
            "plan_key": lambda item: version + ":" + item,
            "get_db_conn": AsyncMock(return_value=conn),
            "CLASSROOM_VERSION": version,
            "json": json,
        }
        exec(compile(module, "<isolated classroom history>", "exec"), env)
        with patch.dict(os.environ, {"CURRICULUM_TEACHING_HOLD": "true"}):
            response = Response()
            self.assertEqual(await env["get_classroom_drafts"]("synthetic-student", "old-item", response), draft)
            self.assertEqual(response.headers["cache-control"], "private, no-store")
            saved = await env["list_saved_classroom_work"]("synthetic-student")
            self.assertEqual(saved[0]["text"], "synthetic prior work")
            self.assertEqual(saved[0]["item_id"], "old-item")
            self.assertEqual(saved[0]["id"], "synthetic-attempt")
        conn.execute.assert_not_awaited()
        conn.close.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
