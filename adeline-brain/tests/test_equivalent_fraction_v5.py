"""Native representations and independent evidence using saved synthetic v4 smoke output."""
import json
import re
from copy import deepcopy
from pathlib import Path

import pytest

from app.curriculum.classroom import Blueprint, Scene
from app.curriculum.classroom_quality import (
    _fraction_operands, reject_reused_fraction_comparison,
    validate_teaching_plan, validate_teaching_scene,
)


def _artifact():
    # Exact synthetic acceptance output; no learner data, source IDs or provider credentials.
    return json.loads((Path(__file__).parent / "fixtures" / "equivalent_fraction_v4_smoke.json").read_text())


def _case():
    artifact = _artifact()
    plan = Blueprint.model_validate(artifact["plan"])
    explanation, check = artifact["sample_scenes"]
    briefs = {brief.id: brief.model_dump() for brief in plan.scenes}
    return plan, explanation, check, briefs


def _plain(value):
    if isinstance(value, str):
        return re.sub(r"\\(?:dfrac|tfrac|frac)\{(\d+)\}\{(\d+)\}", r"\1/\2", value).replace(
            r"\[", "").replace(r"\]", "").replace(r"\%", "%")
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return value


def _strip(index, numerator, denominator, title=None):
    return {"id": f"strip_{index}", "type": "fraction_area",
            "text": title or f"{numerator}/{denominator} of one whole",
            "alt": f"Equal-length rectangle in {denominator} parts, {numerator} shaded",
            "values": [numerator, denominator]}


def test_actual_v4_payload_still_parses_but_new_plan_rejects_chart():
    plan, explanation, check, briefs = _case()
    # Same wire schema. Previously authored draft can still satisfy v4 teaching gate.
    assert Scene.model_validate(check)
    scene = Scene.model_validate(explanation)
    validate_teaching_scene(scene, briefs[scene.id], [], [], strict_fraction_contract=False)
    capabilities = {"mechanisms": [{"id": brief.mechanism} for brief in plan.scenes if brief.mechanism]}
    validate_teaching_plan(plan, capabilities, require_visual_plan=True, track="APPLIED_MATHEMATICS",
                           strict_fraction_contract=False)
    # v4 keeps the original visual-plan gate; only new chart checks are disabled.
    old = plan.model_dump()
    old["scenes"][2].update(visual_kind=None, visual_reason=None)
    with pytest.raises(ValueError, match="teaching representation"):
        validate_teaching_plan(Blueprint.model_validate(old), capabilities, require_visual_plan=True,
                               track="APPLIED_MATHEMATICS", strict_fraction_contract=False)
    with pytest.raises(ValueError, match="auto-scaled chart"):
        validate_teaching_plan(plan, capabilities, require_visual_plan=True, track="APPLIED_MATHEMATICS")


def test_actual_v4_raw_latex_hidden_chart_fields_and_chart_model_are_rejected():
    _, explanation, _, briefs = _case()
    with pytest.raises(ValueError, match="raw LaTeX"):
        validate_teaching_scene(Scene.model_validate(explanation), briefs[explanation["id"]], [], [])
    plain = _plain(explanation)
    with pytest.raises(ValueError, match="not headers or rows"):
        validate_teaching_scene(Scene.model_validate(plain), briefs[plain["id"]], [], [])
    plain["visual"]["elements"][0].update(headers=[], rows=[])
    with pytest.raises(ValueError, match="auto-scaled chart"):
        validate_teaching_scene(Scene.model_validate(plain), briefs[plain["id"]], [], [])


def test_actual_v4_independent_stage_reuses_pair_even_without_worked_example():
    _, explanation, check, briefs = _case()
    assert check["worked_example"] is None
    with pytest.raises(ValueError, match="repeats an already solved pair"):
        validate_teaching_scene(Scene.model_validate(check), briefs[check["id"]], [explanation], [])
    # This pair is taught in explanation prose, not the worked_example.
    assert (4, 8) not in _fraction_operands(explanation["worked_example"])
    with pytest.raises(ValueError, match="repeats an already solved pair"):
        reject_reused_fraction_comparison({"content": "Draw 2/4 and 4/8."}, briefs[check["id"]], [explanation])
    # Explicitly demonstrate v4's narrower worked-example and slash behavior.
    reject_reused_fraction_comparison(check, briefs[check["id"]], [explanation], extended=False)


@pytest.mark.parametrize("notation", [
    r"\frac{2}{4} and \frac{4}{8}", r"\dfrac{2}{4} and \tfrac{4}{8}",
    "2 / 4 and 4⁄8", "2∕4 and 4/8",
])
def test_written_operands_are_not_reduced_and_work_across_notations(notation):
    _, explanation, check, briefs = _case()
    assert _fraction_operands(notation) == {(2, 4), (4, 8)}
    with pytest.raises(ValueError, match="repeats an already solved pair"):
        reject_reused_fraction_comparison({"steps": [notation]}, briefs[check["id"]], [explanation])
    # Fresh comparison can use one familiar operand, or two genuinely new operands.
    reject_reused_fraction_comparison({"steps": ["Draw 2/4 and 5/10."]}, briefs[check["id"]], [explanation])
    reject_reused_fraction_comparison({"steps": ["Draw 1/3 and 2/6."]}, briefs[check["id"]], [explanation])
    reject_reused_fraction_comparison({"steps": ["Draw 2/4 and 4/8."]},
                                      {"purpose": "independent_check", "objective": "Compare dates."}, [explanation])


@pytest.mark.parametrize("operands", [
    [(1, 2)], [(1, 2), (1, 2)], [(1, 2), (3, 4)],
])
def test_fraction_area_explanation_requires_distinct_equivalent_strips(operands):
    _, explanation, _, briefs = _case()
    plain = _plain(explanation)
    plain["visual"]["elements"] = [_strip(i, n, d) for i, (n, d) in enumerate(operands)]
    brief = {**briefs[plain["id"]], "visual_kind": "fraction_area"}
    with pytest.raises(ValueError, match="two distinct equal-whole"):
        validate_teaching_scene(Scene.model_validate(plain), brief, [], [])


def test_actual_lesson_can_pass_with_paired_equal_whole_native_strips():
    _, explanation, _, briefs = _case()
    plain = _plain(explanation)
    plain["visual"] = {"reading": "Compare the equal-sized whole rectangles and their equal shaded areas.",
                       "elements": [_strip(1, 1, 2), _strip(2, 2, 4)]}
    plain["actions"][1]["text"] = "Compare the two equal-length shaded fraction strips."
    brief = {**briefs[plain["id"]], "visual_kind": "fraction_area"}
    validate_teaching_scene(Scene.model_validate(plain), brief, [], [])
    mismatch = deepcopy(plain)
    mismatch["visual"]["elements"][1]["text"] = "3/4 of one whole"
    with pytest.raises(ValueError, match="title must match"):
        validate_teaching_scene(Scene.model_validate(mismatch), brief, [], [])
