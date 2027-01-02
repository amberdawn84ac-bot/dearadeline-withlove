"""Offline exact-revision, projection and legacy-outage regressions.

Synthetic payloads only; no real student, keys, provider, DB or network.
"""
import ast
import asyncio
import importlib.util
import json
import os
import sys
import types
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from app.curriculum.classroom import Blueprint, Classroom, Scene, public_blueprint, public_classroom
from app.curriculum.adeline_teaching_standard import TEACHING_STANDARD_REVISION, required_criteria, review_rubric
from app.curriculum.fraction_classroom import fraction_classroom
from app.curriculum.exact_classroom_review import matches_reviewed_classroom, require_reviewed_classroom
from app.curriculum.teaching_hold import exact_review_required, require_unreviewed_teaching_open, require_teaching_open

ROOT = Path(__file__).resolve().parents[1]


def row():
    return {
        "id": "synthetic", "topicSlug": "synthetic-slug", "topic": "ratios",
        "track": "APPLIED_MATHEMATICS", "title": "Synthetic ratios",
        "contentRevision": "synthetic-revision", "contractVersion": 100,
        "researcherActivated": False, "agentName": "synthetic",
        "blocksJson": [{"metadata": {"classroom": {"answer": "synthetic-hidden"}}}],
        "oasStandards": [], "stagesJson": [], "skillOpportunitiesJson": [],
        "sharedFactsJson": [], "sharedSourcesJson": [], "realWorldContractJson": None,
    }


def load_store():
    spec = importlib.util.spec_from_file_location("_isolated_exact_store", ROOT / "app/connections/canonical_store.py")
    mod = importlib.util.module_from_spec(spec)
    redis = types.ModuleType("app.connections.redis_client")
    redis.redis_client = AsyncMock()
    with patch.dict(sys.modules, {redis.__name__: redis}):
        spec.loader.exec_module(mod)
    return mod


def config_for(conn):
    mod = types.ModuleType("app.config")
    mod.get_db_conn = AsyncMock(return_value=conn)
    return patch.dict(sys.modules, {mod.__name__: mod})


def transactional_connection():
    conn = AsyncMock()
    conn.transaction = MagicMock(return_value=AsyncMock())
    return conn


class ModeTests(unittest.TestCase):
    def test_default_on_and_production_cannot_opt_out(self):
        for env in ("production", "development", ""):
            with patch.dict(os.environ, {"ADELINE_ENV": env, "CURRICULUM_EXACT_REVIEW_REQUIRED": "false", "CURRICULUM_TEACHING_HOLD": "false"}):
                self.assertTrue(exact_review_required())
                with self.assertRaises(HTTPException) as error:
                    require_unreviewed_teaching_open()
                self.assertEqual(error.exception.status_code, 423)
        with patch.dict(os.environ, {"ADELINE_ENV": "test", "CURRICULUM_EXACT_REVIEW_REQUIRED": "false"}):
            self.assertFalse(exact_review_required())


class CanonicalReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mod = load_store()
        self.store = self.mod.CanonicalStore()

    def test_digest_exact_content_and_codec_normalization(self):
        original = row()
        digest = self.mod.review_digest(original)
        text_fields = deepcopy(original)
        for k in self.mod._REVIEW_JSON_FIELDS:
            text_fields[k] = json.dumps(original[k])
        self.assertEqual(self.mod.review_digest(text_fields), digest)
        for key, value in (
            ("title", "New title"), ("contentRevision", "another revision"),
            ("sharedSourcesJson", [{"different": True}]),
            ("blocksJson", [{"metadata": {"classroom": {"answer": "changed answer"}}}]),
        ):
            self.assertNotEqual(self.mod.review_digest({**original, key: value}), digest)

    async def test_stale_digest_never_approves_or_publishes(self):
        conn = transactional_connection()
        conn.fetchrow.return_value = row()
        with config_for(conn), patch.object(self.store, "_redis_delete", AsyncMock()) as evict:
            self.assertFalse(await self.store.approve("synthetic-slug", "admin", "0" * 64))
            conn.execute.assert_not_awaited()
            evict.assert_not_awaited()
            self.assertIn("FOR UPDATE", conn.fetchrow.await_args.args[0])
            conn.close.assert_awaited_once()

    async def test_exact_digest_cas_under_lock_and_cache_eviction(self):
        conn = transactional_connection()
        pending = row()
        conn.fetchrow.return_value = pending
        conn.execute.return_value = "UPDATE 1"
        digest = self.mod.review_digest(pending)
        with config_for(conn), patch.object(self.store, "_redis_delete", AsyncMock()) as evict, patch.object(self.store, "_redis_set", AsyncMock()) as publish:
            self.assertTrue(await self.store.approve("synthetic-slug", "admin", digest))
            statement, slug, admin, revision, stored_digest = conn.execute.await_args.args
            self.assertIn('"contentRevision"=$3', statement)
            self.assertEqual((slug, admin, revision, stored_digest),
                             ("synthetic-slug", "admin", "synthetic-revision", digest))
            publish.assert_not_awaited()
            evict.assert_awaited_once_with("synthetic-slug")
            conn.transaction.assert_called_once()

    async def test_historical_or_modified_approval_never_served(self):
        conn = transactional_connection()
        pending = row()
        approved = {**pending, "approvedReviewDigest": self.mod.review_digest(pending),
                    "approvedBy": "admin", "lastApprovedAt": 1}
        with config_for(conn):
            for record in (None, {**approved, "approvedReviewDigest": None},
                           {**approved, "title": "unreviewed title"}):
                conn.fetchrow.return_value = record
                with self.assertRaises(self.mod.CanonicalReviewPending):
                    await self.store.approved_payload("synthetic-slug")
            conn.fetchrow.return_value = approved
            got = await self.store.approved_payload("synthetic-slug")
            self.assertEqual(got["blocksJson"], pending["blocksJson"])

    async def test_strict_database_outage_is_not_cache_miss(self):
        conn = transactional_connection()
        conn.fetchrow.side_effect = ConnectionError("synthetic outage")
        with config_for(conn), patch.dict(os.environ, {"ADELINE_ENV": "test", "CURRICULUM_EXACT_REVIEW_REQUIRED": "true", "CURRICULUM_TEACHING_HOLD": "false"}), patch.object(self.store, "_redis_get", AsyncMock()) as cache:
            with self.assertRaises(self.mod.CanonicalApprovalUnavailable):
                await self.store.get("synthetic-slug")
            cache.assert_not_awaited()

    async def test_pending_cache_never_falls_back(self):
        with patch.dict(os.environ, {"ADELINE_ENV": "test", "CURRICULUM_EXACT_REVIEW_REQUIRED": "false", "CURRICULUM_TEACHING_HOLD": "false"}), \
             patch.object(self.store, "_redis_get", AsyncMock(return_value=json.dumps({"content_revision": "old"}))), \
             patch.object(self.store, "_db_revision", AsyncMock(return_value={"contentRevision": "new", "pendingApproval": True})), \
             patch.object(self.store, "_redis_set", AsyncMock()) as publish:
            with self.assertRaises(self.mod.CanonicalReviewPending):
                await self.store.get("synthetic-slug")
            publish.assert_not_awaited()

    async def test_exact_saved_doc_blocks_changed_assessment_key(self):
        base = {
            "format_version": "openmaic-classroom-v1", "blueprint": {"id": "plan"}, "scenes": [{"question": {"answer": "private"}}]
        }
        doc = {**deepcopy(base), "phase": "ready", "canonical_slug": "synthetic-slug",
               "source_context": [{"id": "source"}], "responses": {"student": "recorded work"},
               "teaching_standard_revision": TEACHING_STANDARD_REVISION, "quality_review": {"verdict": "synthetic pass"}, "curriculum_targets": []}
        payload = {"topicSlug": "synthetic-slug", "blocksJson": [{"metadata": {"classroom": deepcopy(base), "source_context": [{"id": "source"}],
                  "teaching_standard_revision": TEACHING_STANDARD_REVISION, "quality_review": {"verdict": "synthetic pass"}, "curriculum_targets": []}}]}
        self.assertTrue(matches_reviewed_classroom(doc, payload))
        for field in ("teaching_standard_revision", "quality_review", "curriculum_targets"):
            missing = deepcopy(payload)
            del missing["blocksJson"][0]["metadata"][field]
            self.assertFalse(matches_reviewed_classroom(doc, missing))
            tampered = deepcopy(doc)
            tampered[field] = "changed"
            self.assertFalse(matches_reviewed_classroom(tampered, payload))
        changed = deepcopy(doc)
        changed["scenes"][0]["question"]["answer"] = "different"
        self.assertFalse(matches_reviewed_classroom(changed, payload))
        with patch.dict(os.environ, {"ADELINE_ENV": "test", "CURRICULUM_EXACT_REVIEW_REQUIRED": "true", "CURRICULUM_TEACHING_HOLD": "false"}), patch.dict(sys.modules, {"app.connections.canonical_store": self.mod}), patch.object(self.mod.canonical_store, "approved_payload", AsyncMock(return_value=payload)):
            # Matching raw content is insufficient: a valid current teaching review is also required.
            with self.assertRaises(HTTPException):
                await require_reviewed_classroom(doc)
            with self.assertRaises(HTTPException) as error:
                await require_reviewed_classroom(changed)
            self.assertEqual(error.exception.status_code, 423)

    async def test_current_complete_classroom_requires_current_valid_review(self):
        built = fraction_classroom()
        bp = built.blueprint.model_dump()
        rubric = {"purpose": "Synthetic reviewer checks teaching and evidence", "criteria": [
            {**c, "id": f"topic-{i}"} for i, c in enumerate(required_criteria()[:2])
        ]}
        bp["class_quality_rubric"] = rubric
        bp["mastery_rubric"] = deepcopy(rubric)
        # These fixtures isolate approval; no learner records or award targets.
        for brief in bp["scenes"]:
            brief["review_targets"] = []
        scenes = [s.model_dump() for s in built.scenes]
        scenes[1]["actions"] = [{"role_id": "adeline", "text": "Inspect the parts.",
            "kind": "focus", "target_id": scenes[1]["visual"]["elements"][0]["id"]}]
        classroom = Classroom(blueprint=Blueprint.model_validate(bp), scenes=scenes)
        base = classroom.model_dump()
        reviewed = review_rubric(classroom.blueprint, enforce=True)
        quality = {"findings": [
            {"criterion_id": c["id"], "scene_id": classroom.scenes[1].id,
             "verdict": "pass", "observation": "The synthetic explanation supports the criterion.",
             "scene_quote": classroom.scenes[1].content[:30]}
            for c in reviewed["criteria"]]}
        meta = {"classroom": base, "source_context": [], "curriculum_targets": [],
            "teaching_standard_revision": TEACHING_STANDARD_REVISION, "quality_review": quality}
        doc = {**deepcopy(base), "phase": "ready", "canonical_slug": "synthetic-slug",
            **{k: deepcopy(v) for k,v in meta.items() if k != "classroom"}}
        payload = {"topicSlug": "synthetic-slug", "blocksJson": [{"metadata": meta}]}
        with patch.dict(os.environ, {"ADELINE_ENV": "test", "CURRICULUM_EXACT_REVIEW_REQUIRED": "true", "CURRICULUM_TEACHING_HOLD": "false"}), patch.dict(sys.modules, {"app.connections.canonical_store": self.mod}), patch.object(self.mod.canonical_store, "approved_payload", AsyncMock(return_value=payload)):
            await require_reviewed_classroom(doc)
            # Matching but stale/incomplete review still cannot teach.
            for changed in ({"teaching_standard_revision": "old-revision"},
                            {"quality_review": {"findings": quality["findings"][:-1]}}):
                meta.update(deepcopy(changed))
                doc.update(deepcopy(changed))
                with self.assertRaises(HTTPException):
                    await require_reviewed_classroom(doc)
                meta.update(teaching_standard_revision=TEACHING_STANDARD_REVISION, quality_review=quality)
                doc.update(teaching_standard_revision=TEACHING_STANDARD_REVISION, quality_review=quality)


class ProjectionTests(unittest.TestCase):
    def test_private_blueprints_and_answer_keys_are_not_projected(self):
        criterion = {
            "focus": "A synthetic ratio reasoning focus", "evidence": "private-evidence synthetic example",
            "emerging": "private emerging answer narrative", "developing": "private developing answer narrative",
            "proficient": "private proficient answer narrative", "advanced": "private advanced answer narrative",
        }
        rubric = {"purpose": "Private synthetic scoring guidance",
                  "criteria": [{"id": "one", **criterion}, {"id": "two", **criterion, "focus": "A second private reasoning focus"}]}
        blueprint = Blueprint.model_validate({
            "title": "Ratios", "understanding": "Ratios compare amounts multiplicatively.",
            "essential_question": "How can we compare mixtures?", "demonstration": "Compare mixtures independently.",
            "integrated_tracks": ["APPLIED_MATHEMATICS"],
            "roster": [{"id":"adeline","name":"Adeline","role":"teacher","persona":"A welcoming mentor."},
                       {"id":"peer","name":"Peer","role":"assistant","persona":"A helpful colleague."}],
            "scenes": [{"id": f"s{i}", "title": "Compare", "type": "quiz" if i == 3 else "slide",
                        "objective": "Explain the comparison.", "brief": "PRIVATE_TEACHER_BRIEF", "evidence": "PRIVATE_PLAN_EVIDENCE"} for i in range(4)],
            "next_revisit": "Return to a new mixture.", "mastery_rubric": rubric, "class_quality_rubric": rubric,
        })
        outline = public_blueprint(blueprint, include_scene_outline=True)
        text = json.dumps(outline)
        self.assertNotIn("PRIVATE_TEACHER_BRIEF", text)
        self.assertNotIn("PRIVATE_PLAN_EVIDENCE", text)
        self.assertNotIn("private-evidence", text)
        self.assertNotIn("mastery_rubric", text)
        self.assertEqual(len(outline["scenes"]), 4)
        scenes = [Scene.model_validate({
            "id": f"s{i}", "title": "Compare", "type": "quiz" if i == 3 else "slide",
            "content": "The amounts can be grouped.", "learner_task": "Explain the comparison.",
            "actions": [{"role_id":"adeline","text":"What do you notice?"}],
            "success_criteria": ["Use the comparison."], "family_roles": {"elementary":"Draw.","middle":"Compare.","high_school":"Explain."},
            **({"question": {"prompt":"What matches?", "choices":[{"id":"a","label":"Two"},{"id":"b","label":"Three"}],
                             "answer":"a","explanation":"PRIVATE_ANSWER_EXPLANATION"}} if i == 3 else {}),
        }) for i in range(4)]
        original = Classroom(blueprint=blueprint, scenes=scenes)
        projected = public_classroom(original)
        self.assertNotIn("PRIVATE_ANSWER_EXPLANATION", json.dumps(projected))
        self.assertNotIn("mastery_rubric", projected["blueprint"])
        self.assertNotIn("answer", projected["scenes"][3]["question"])
        self.assertEqual(original.scenes[3].question.answer, "a")


class LegacyOutageTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_stream_body_never_invalidates_prior_to_authoritative_lookup(self):
        tree = ast.parse((ROOT/"app/api/experience_builder.py").read_text())
        func = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "_stream")
        request = types.SimpleNamespace(student_id="synthetic", plan_item_id="synthetic-item")
        mod = load_store()
        claim = types.SimpleNamespace(state="ready",record={"metadata": {}, "blocks": ["hidden"]})
        store = types.SimpleNamespace(claim=AsyncMock(return_value=claim), invalidate_ready=AsyncMock())
        env = {
            "time": __import__("time"), "LessonRequest": object, "require_teaching_open": lambda: None,
            "_request_for_catalog_seed": lambda r:r, "shared_family_canonical_slug": lambda r:"slug",
            "_sse": lambda x: json.dumps(x), "student_experience_store":store,
            "EXPERIENCE_FAILURE_ESCALATION_THRESHOLD":3,
            "canonical_store":types.SimpleNamespace(get=AsyncMock(side_effect=mod.CanonicalApprovalUnavailable())),
            "_ready_draft_should_rebuild":lambda *a:True,
        }
        exec(compile(ast.Module(body=[func],type_ignores=[]),"<stream-under-test>","exec"),env)
        frames=[]
        with self.assertRaises(mod.CanonicalApprovalUnavailable):
            async for frame in env["_stream"](request):
                frames.append(frame)
        store.invalidate_ready.assert_not_awaited()
        self.assertNotIn("hidden", "".join(frames))


if __name__ == "__main__":
    unittest.main()
