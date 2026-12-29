"""Verify the ten-track authoring recipes name only real supported delivery."""
import pytest

from app.curriculum.classroom import Blueprint
from app.curriculum.classroom_quality import validate_teaching_plan
from app.curriculum.runtime_capabilities import REPRESENTATION_RECIPES, authoring_capabilities
from app.schemas.api_models import Track
from tests.test_classroom_authoring_contract import valid_plan


@pytest.mark.parametrize("track", list(Track))
def test_each_track_has_a_valid_visual_reasoning_path(track):
    caps = authoring_capabilities()
    recipes = caps["representation_selection"]["track_recipes"]
    assert set(recipes) == {t.value for t in Track}
    recipe = recipes[track.value]
    kinds = set(caps["delivery"]["representations"]) | {"native_activity", "worked_example"}
    assert set(recipe["representations"]) <= kinds
    assert len(recipe["reasoning"]) > 40 and len(recipe["task"]) > 40 and len(recipe["avoid"]) > 30
    assert len(set(r["reasoning"] for r in REPRESENTATION_RECIPES.values())) == 10

    plan = valid_plan()
    plan["integrated_tracks"] = [track.value]
    explanation = next(brief for brief in plan["scenes"] if brief["purpose"] == "explain")
    kind = next(k for k in recipe["representations"] if k not in {"native_activity", "worked_example"})
    explanation.update(visual_kind=kind, visual_reason=recipe["reasoning"], mechanism=None, type="slide")
    validate_teaching_plan(Blueprint.model_validate(plan), caps, require_visual_plan=True, track=track.value)
    explanation["visual_reason"] = ""
    with pytest.raises(ValueError, match="representation"):
        validate_teaching_plan(Blueprint.model_validate(plan), caps, require_visual_plan=True, track=track.value)
