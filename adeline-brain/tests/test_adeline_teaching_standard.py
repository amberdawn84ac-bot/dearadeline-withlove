"""Offline regressions: no provider, database, student data or publication."""
import unittest
from copy import deepcopy

from app.curriculum.adeline_teaching_standard import (
    TEACHING_STANDARD_REVISION, MENTOR_VISUAL_POLICY, required_criteria,
    review_rubric, uses_teaching_standard, validate_standard_plan, validate_standard_scene,
)
from app.curriculum.classroom import Blueprint, Scene
from app.curriculum.classroom_quality import VISUAL_KINDS, VISUAL_MODELS
from app.curriculum.classroom_review import (
    QualityReview, checked_review, require_final_standard_review, review_and_repair, ClassroomQualityPending,
)
from app.curriculum.fraction_classroom import fraction_classroom
from app.curriculum.teaching_policy import TEACHING_POLICY
from app.schemas.api_models import Track


def plan_and_scene():
    class_ = fraction_classroom()
    draft = class_.blueprint.model_dump()
    rubric = {"purpose": "Evidence of clear concept teaching", "criteria": [
        {**c, "id": f"topic-{i}"} for i,c in enumerate(required_criteria()[:2])
    ]}
    draft["class_quality_rubric"] = rubric
    draft["mastery_rubric"] = deepcopy(rubric)
    scene = class_.scenes[1].model_dump()
    visual_id = scene["visual"]["elements"][0]["id"]
    scene["actions"] = [{"role_id": "adeline", "text": "Compare the parts in this visual.",
                         "kind": "focus", "target_id": visual_id}]
    return draft, scene


def plan_gate(bp):
    validate_standard_plan(bp, visual_kinds=VISUAL_KINDS, visual_models=VISUAL_MODELS)


class PermanentTeachingStandardTests(unittest.TestCase):
    def test_all_ten_tracks_require_actual_visual_plan(self):
        for track in Track:
            with self.subTest(track=track):
                draft, _ = plan_and_scene()
                draft["integrated_tracks"] = [track.value]
                plan_gate(Blueprint.model_validate(draft))
                draft["scenes"][1].update(visual_kind="worked_example", visual_reason="A worked example only.")
                with self.assertRaisesRegex(ValueError, "Every track"):
                    plan_gate(Blueprint.model_validate(draft))

    def test_visual_requires_actual_target_and_alternative(self):
        draft, scene = plan_and_scene()
        brief = draft["scenes"][1]
        validate_standard_scene(Scene.model_validate(scene), brief, visual_kinds=VISUAL_KINDS)
        scene["actions"] = [{"role_id": "adeline", "text": "Read about the topic."}]
        with self.assertRaisesRegex(ValueError, "actual element ID"):
            validate_standard_scene(Scene.model_validate(scene), brief, visual_kinds=VISUAL_KINDS)
        scene["visual"] = None
        with self.assertRaisesRegex(ValueError, "planned visual"):
            validate_standard_scene(Scene.model_validate(scene), brief, visual_kinds=VISUAL_KINDS)

    def test_fixed_review_is_additional_and_cannot_be_omitted(self):
        draft, _ = plan_and_scene()
        bp = Blueprint.model_validate(draft)
        old = review_rubric(bp, enforce=False)
        new = review_rubric(bp, enforce=True)
        self.assertEqual(len(old["criteria"]), 2)
        self.assertEqual(len(new["criteria"]), 8)
        self.assertEqual(len(bp.class_quality_rubric.criteria), 2)
        def report(criteria):
            return QualityReview.model_validate({"findings": [
                {"criterion_id": c["id"], "scene_id": bp.scenes[1].id,
                 "verdict": "pass", "observation": "The current explanation supports this."}
                for c in criteria]})
        self.assertEqual(checked_review(report(old["criteria"]), bp), {})
        with self.assertRaisesRegex(ValueError, "every class-quality criterion"):
            checked_review(report(old["criteria"]), bp, enforce_standard=True)
        self.assertEqual(checked_review(report(new["criteria"]), bp, enforce_standard=True), {})
        draft["class_quality_rubric"]["criteria"][0]["id"] = required_criteria()[0]["id"]
        with self.assertRaisesRegex(ValueError, "reserved"):
            plan_gate(Blueprint.model_validate(draft))

    def test_exact_review_must_reference_current_visible_evidence(self):
        draft, _ = plan_and_scene()
        bp = Blueprint.model_validate(draft)
        scenes = fraction_classroom().scenes
        criteria = review_rubric(bp, enforce=True)["criteria"]
        report = {"findings": [{"criterion_id": c["id"], "scene_id": scenes[1].id,
                  "verdict": "pass", "observation": "The current explanation supports this.",
                  "scene_quote": scenes[1].content[:30]} for c in criteria]}
        require_final_standard_review(bp, scenes, report)
        report["findings"][0]["scene_quote"] = "Imaginary quote not in the material."
        with self.assertRaisesRegex(ValueError, "verbatim"):
            require_final_standard_review(bp, scenes, report)

    def test_missing_or_revise_final_verdict_holds(self):
        draft, _ = plan_and_scene()
        bp = Blueprint.model_validate(draft)
        scenes = fraction_classroom().scenes
        with self.assertRaises(ClassroomQualityPending):
            require_final_standard_review(bp, scenes, None)
        criteria = review_rubric(bp, enforce=True)["criteria"]
        report = {"findings": [{"criterion_id": c["id"], "scene_id": scenes[1].id,
                  "verdict": "pass", "observation": "The current explanation supports this.",
                  "scene_quote": scenes[1].content[:30]} for c in criteria]}
        report["findings"][-1].update(verdict="revise", revision="Replace the solved assessment prompt.",
            gap_type="task_clarity", required_gap="The prompt must elicit the student's reasoning.",
            repair_fields=["learner_task"])
        with self.assertRaises(ClassroomQualityPending):
            require_final_standard_review(bp, scenes, report)

    def test_shared_prompt_and_version_opt_in(self):
        self.assertIn(MENTOR_VISUAL_POLICY, TEACHING_POLICY)
        self.assertFalse(uses_teaching_standard({}))
        self.assertTrue(uses_teaching_standard({"teaching_standard_revision": TEACHING_STANDARD_REVISION}))
        self.assertEqual(len(required_criteria()), 6)


class PermanentReviewIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_gets_fixed_criteria_not_author_selected_subset(self):
        draft, _ = plan_and_scene()
        bp = Blueprint.model_validate(draft)
        scenes = fraction_classroom().scenes
        calls = []
        async def generate(policy, schema, context):
            calls.append(context)
            self.assertIn(MENTOR_VISUAL_POLICY, policy)
            self.assertEqual(len(context["class_quality_rubric"]["criteria"]), 8)
            return schema.model_validate({"findings": [
                {"criterion_id": c["id"], "scene_id": scenes[1].id,
                 "verdict": "pass", "observation": "The current explanation supports this.",
                 "scene_quote": scenes[1].content[:30]}
                for c in context["class_quality_rubric"]["criteria"]]})
        async def no_repair(*_):
            self.fail("A passing isolated fixture must not request repair.")
        _, report = await review_and_repair(
            bp, scenes, generate=generate, make_scene_context=no_repair,
            on_repair=no_repair,
            review_context={"teaching_standard_revision": TEACHING_STANDARD_REVISION})
        self.assertEqual(len(calls), 1)
        require_final_standard_review(bp, scenes, report)


if __name__ == "__main__":
    unittest.main()
