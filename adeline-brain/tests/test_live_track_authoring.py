"""Opt-in paid provider smoke corpus, no database writes or real student data.

Run one test first, inspect outputs with a knowledgeable teacher, then expand
to all ten. A structural pass does not establish correctness or learning gains.
"""
import json
import os

import pytest

from app.api import classrooms as api
from app.curriculum.classroom import (
    Blueprint, Scene, CLASSROOM_AUTHORING_REVISION, RUBRIC_CONTRACT_REVISION,
    TARGET_BINDING_REVISION, VISUAL_CONTRACT_REVISION, PLAN_POLICY, SCENE_POLICY,
)
from app.curriculum.learner_context import from_legacy_level
from app.curriculum.runtime_capabilities import authoring_capabilities
from app.services.instructional_readiness import unmapped_context
from app.schemas.api_models import Track

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_TRACK_AUTHORING") != "1",
    reason="Explicit paid-provider smoke run only",
)

CASES = [
    ("CREATION_SCIENCE", "Energy transfer on a ramp", "Explain where released potential energy goes in the idealized ramp model.", "6"),
    ("HEALTH_NATUROPATHY", "Comparing health claims", "Distinguish an observation from proof of a causal claim using a fictional example.", "11"),
    ("HOMESTEADING", "A vegetable garden plan", "Compare two bed layouts using available space and crop spacing.", "6"),
    ("GOVERNMENT_ECONOMICS", "Opportunity cost", "Compare choices under a fictional fixed budget and explain what is forgone.", "11"),
    ("JUSTICE_CHANGEMAKING", "Fair access in a shared garden", "Compare affected perspectives and evidence in a clearly fictional dispute.", "6"),
    ("DISCIPLESHIP", "Care for a neighbor", "Distinguish what a supplied scenario says from an interpretation and apply the ethical principle to a new case.", "1"),
    ("TRUTH_HISTORY", "How historians compare records", "Distinguish agreement, disagreement, and missing evidence using explicitly fictional practice records.", "11"),
    ("ENGLISH_LITERATURE", "A story's beginning and ending", "Explain how the character's choice changes the outcome using an original brief example.", "1"),
    ("APPLIED_MATHEMATICS", "Equivalent fractions", "Explain equivalent fractions with equal-sized wholes and solve a fresh comparison.", "6"),
    ("CREATIVE_ECONOMY", "Design a useful product", "Compare two original prototypes under a real constraint and justify a revision.", "11"),
]


@pytest.mark.parametrize(("track", "topic", "objective", "grade"), CASES, ids=[c[0] for c in CASES])
@pytest.mark.asyncio
async def test_live_track_plans_and_teaches(track, topic, objective, grade):
    # Synthetic objective scoped to the provider-only test. It never becomes
    # a catalog identifier, stored learner finding, or transcript credit.
    request = api.ClassroomRequest(topic=topic, track=Track(track), level=grade,
                                   targets=["synthetic-smoke-target"],
                                   learning_need=objective + " Use original or explicitly fictional examples.")
    targets = [{"id":"synthetic-smoke-target", "title":topic, "description":objective}]
    context = {
        **request.model_dump(mode="json"),
        "learner_context": from_legacy_level(grade).authoring_context(),
        "supplied_resources": [],
        "curriculum_targets": targets,
        "instructional_context": unmapped_context(track),
        "skill_binding_contract": TARGET_BINDING_REVISION,
        "runtime_capabilities": authoring_capabilities(),
        "authoring_revision": CLASSROOM_AUTHORING_REVISION,
        "rubric_contract": RUBRIC_CONTRACT_REVISION,
        "visual_contract": VISUAL_CONTRACT_REVISION,
    }
    bp = await api.generate_json(PLAN_POLICY, Blueprint, context)
    # Run only the first explanation and the explicitly bound independent check.
    # The full sequence, paid fallback behavior and learning outcomes require
    # separate acceptance; avoid bulk generation merely to claim a pass.
    explanation = next(b for b in bp.scenes if b.purpose == "explain")
    check = next(b for b in bp.scenes if b.purpose in {"independent_check","apply"} and b.review_targets)
    previous = []
    for brief in (explanation, check):
        scene_context = {**context, "blueprint": bp.model_dump(), "requested_scene": brief.model_dump(),
                         "request": request.model_dump(mode="json"), "previous_scenes": previous}
        rendered = await api.generate_json(SCENE_POLICY, Scene, scene_context)
        assert rendered.id == brief.id and rendered.type == brief.type
        previous.append(rendered.model_dump())
    print("LIVE_TRACK_AUTHORING", track, json.dumps({
        "plan": bp.model_dump(), "sample_scenes": previous,
    }, ensure_ascii=False), flush=True)
