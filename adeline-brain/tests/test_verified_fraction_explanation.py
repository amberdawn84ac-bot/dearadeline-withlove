"""Regression of the real synthetic v7 artifact that failed teacher review."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.api import classrooms as api
from app.curriculum.classroom import Blueprint, Scene, VISUAL_CONTRACT_REVISION
from app.curriculum.fraction_evidence import fraction_reservations
from app.curriculum.fraction_explanation import verified_fraction_explanation
from tests.test_fraction_evidence_allocation import _case, _scene_context


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
async def test_live_failure_replaced_by_verified_visual_and_no_provider(native):
    context, _ = _case()
    artifact = json.loads((Path(__file__).parent / "fixtures" / "equivalent_fraction_v7_smoke.json").read_text())
    assert "divide that half into two equal parts, you have four equal pieces" in artifact["sample_scenes"][0]["actions"][1]["text"]
    context["blueprint"] = Blueprint.model_validate(artifact["plan"]).model_dump()
    stage = _scene_context(context, "explain")
    if native:
        stage["requested_scene"].update(type="interactive", mechanism="fraction_compare", visual_kind="native_activity")
    original_reservations = fraction_reservations(stage)
    with patch("openai.AsyncOpenAI", side_effect=AssertionError("verified explanation must not reach provider")) as provider:
        actual = await api.generate_json("Author the requested scene.", Scene, stage, single_attempt=True)
        provider.assert_not_called()
    elements = {el.id: el for el in actual.visual.elements}
    assert elements["equal-half"].values == [1, 2]
    assert elements["equal-fourths"].values == [2, 4]
    assert elements["equivalent-point"].values == [0, .5, 1]
    assert elements["equivalent-point"].labels[1] == "1/2 = 2/4"
    assert [(a.kind, a.target_id) for a in actual.actions[:3]] == [
        ("focus", "equal-half"), ("reveal", "equal-fourths"), ("reveal", "equivalent-point")
    ]
    assert "BOTH halves" in actual.actions[1].text
    assert "each of its three parts" in actual.worked_example
    assert "three fourths and six eighths" in actual.learner_task
    assert "same positive" in actual.key_points[-1]
    assert "prove" in actual.family_roles["high_school"]
    assert (actual.interaction.kind if actual.interaction else None) == ("fraction_compare" if native else None)
    assert fraction_reservations(stage) == original_reservations
    check = _scene_context({**context, "previous_scenes": [actual.model_dump()]}, "independent_check")
    with patch("openai.AsyncOpenAI", side_effect=AssertionError("independent task must not reach provider")):
        independent = await api.generate_json("Author the requested scene.", Scene, check, single_attempt=True)
    assert independent.visual is None and independent.worked_example is None
    assert "without help" in independent.learner_task


def test_keeps_previous_contract_and_unrelated_curriculum():
    context, _ = _case()
    stage = _scene_context(context, "explain")
    assert verified_fraction_explanation(stage)
    assert verified_fraction_explanation({**stage, "visual_contract": "visual-first-v6"}) is None
    other = {**stage["request"], "track": "APPLIED_MATHEMATICS", "topic": "Decimal place value"}
    assert verified_fraction_explanation({**stage, "request": other, "curriculum_targets": []}) is None
    assert verified_fraction_explanation({**stage, "visual_contract": VISUAL_CONTRACT_REVISION,
                                          "requested_scene": _scene_context(context, "practice")["requested_scene"]}) is None


@pytest.mark.asyncio
async def test_reviewer_cannot_force_unverified_prose_or_fake_a_repair():
    from fastapi import HTTPException
    context, _ = _case()
    stage = _scene_context(context, "explain")
    scene = Scene.model_validate(verified_fraction_explanation(stage))
    stage.update(scene_being_revised=scene.model_dump(), quality_repair_fields=["content"])
    with patch("openai.AsyncOpenAI", side_effect=AssertionError("must not reach provider")) as provider:
        with pytest.raises(HTTPException) as error:
            await api.generate_json("Repair the scene.", Scene, stage, single_attempt=True)
        assert error.value.status_code == 502
        provider.assert_not_called()
