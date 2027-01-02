"""Offline acceptance for v6 server-owned fraction task allocation.

The original v4 fixture remains synthetic and unchanged. This test uses its
actual provider plan as the starting point, not a new paid model call.
"""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from app.curriculum.classroom import (
    Blueprint, Scene, CLASSROOM_AUTHORING_REVISION, RUBRIC_CONTRACT_REVISION,
    VISUAL_CONTRACT_REVISION, TARGET_BINDING_REVISION,
)
from app.curriculum.classroom_authoring_contract import (
    authoring_contract, scene_delivery_rules, validate_draft,
)
from app.curriculum.classroom_quality import _fraction_operands
from app.curriculum.fraction_evidence import (
    allocated_scene, fraction_delivery_context, fraction_reservations,
    validate_fraction_plan, validate_fraction_scene,
)
from app.curriculum.runtime_capabilities import authoring_capabilities


def _case():
    fixture = json.loads((Path(__file__).parent / "fixtures" / "equivalent_fraction_v4_smoke.json").read_text())
    plan = deepcopy(fixture["plan"])
    explain = next(b for b in plan["scenes"] if b["purpose"] == "explain")
    explain.update(visual_kind="fraction_area",
                   visual_reason="Equal-length partitioned strips show equal portions of equal-sized wholes.")
    plan = Blueprint.model_validate(plan).model_dump()
    request = {"track": "APPLIED_MATHEMATICS", "topic": "Equivalent fractions", "level": "6"}
    context = {**request, "request": request, "authoring_revision": CLASSROOM_AUTHORING_REVISION,
               "visual_contract": VISUAL_CONTRACT_REVISION, "rubric_contract": RUBRIC_CONTRACT_REVISION,
               "skill_binding_contract": TARGET_BINDING_REVISION,
               "runtime_capabilities": authoring_capabilities(),
               "curriculum_targets": [{"id": "synthetic-smoke-target", "title": "Equivalent fractions",
                                        "description": "Compare equivalent fractions."}],
               "blueprint": plan, "previous_scenes": [], "supplied_resources": []}
    return context, fixture


def _scene_context(context, purpose):
    brief = next(b for b in context["blueprint"]["scenes"] if b["purpose"] == purpose)
    return {**context, "requested_scene": brief}


def _draft(context):
    brief = context["requested_scene"]
    return Scene.model_validate({"id": brief["id"], "type": brief["type"],
                                 **allocated_scene(context)})


def test_cases_are_concrete_novel_mixed_and_stable_across_resume():
    context, _ = _case()
    reservations = fraction_reservations(context)
    assert len(reservations) >= 2
    seen = set()
    for pairs in reservations.values():
        assert len(pairs) == 2
        assert sum(a[0] * b[1] == b[0] * a[1] for a, b in pairs) == 1
        operands = {operand for pair in pairs for operand in pair}
        assert len(operands) == 4 and not seen & operands
        assert not _fraction_operands(context["blueprint"]) & operands
        assert all(0 < n < d <= 12 for n, d in operands)
        seen |= operands
    diagnostic = _scene_context(context, "independent_attempt")
    first = _draft(diagnostic).model_dump()
    check = _scene_context({**context, "previous_scenes": [first]}, "independent_check")
    assert fraction_reservations(check) == reservations
    assert _draft(check).learner_task != first["learner_task"]
    assert _fraction_operands(_draft(check).learner_task).isdisjoint(_fraction_operands(first["learner_task"]))
    assert validate_draft(Scene, _draft(check).model_dump_json(), check)


def test_schema_and_local_validator_bind_every_learner_visible_field():
    context, _ = _case()
    context = _scene_context(context, "independent_check")
    prepared = fraction_delivery_context(context)
    fixed = allocated_scene(context)
    assert prepared["server_owned_fraction_stage"] == fixed
    assert "server_owned_fraction_stage" in scene_delivery_rules(prepared)
    contract = authoring_contract(Scene, prepared)
    fields = contract["properties"]
    assert fields["learner_task"]["enum"] == [fixed["learner_task"]]
    assert fields["content"]["enum"] == [fixed["content"]]
    assert fields["visual"] == {"type": "null"}
    assert fields["family_roles"]["properties"]["middle"]["enum"] == [fixed["family_roles"]["middle"]]
    assert contract["$defs"]["Speech"]["properties"]["text"]["enum"] == [fixed["actions"][0]["text"]]
    assert validate_draft(Scene, _draft(context).model_dump_json(), prepared)


@pytest.mark.parametrize("field", ["learner_task", "content", "title", "steps", "success_criteria",
                                  "key_points", "family_roles", "actions"])
def test_provider_cannot_leak_even_a_nonnumeric_answer_in_other_fields(field):
    context, _ = _case()
    context = _scene_context(context, "independent_check")
    draft = _draft(context).model_dump()
    leak = "Pair A is equivalent; have an adult tell you why."
    if field == "family_roles":
        draft[field]["middle"] = leak
    elif field == "actions":
        draft[field][0]["text"] = leak
    elif isinstance(draft[field], list):
        draft[field].append(leak)
    else:
        draft[field] += " " + leak
    with pytest.raises(ValueError, match="server-owned"):
        validate_fraction_scene(Scene.model_validate(draft), context)


def test_earlier_teaching_and_repair_cannot_expose_reserved_operands():
    context, fixture = _case()
    check = _scene_context(context, "independent_check")
    task = _draft(check)
    n, d = next(iter(_fraction_operands(task.learner_task)))
    teaching = _scene_context(context, "explain")
    reserved = fraction_delivery_context(teaching)["reserved_fraction_operands"]
    assert f"{n}/{d}" in reserved
    actual = deepcopy(fixture["sample_scenes"][0])
    # Demonstrating the original commonly taught halves examples is allowed
    # by this reservation boundary (separate v5 visual/LaTeX rules still apply).
    validate_fraction_scene(Scene.model_validate(actual), teaching)
    actual["content"] += f" Here is {n}/{d}."
    with pytest.raises(ValueError, match="reserved independent fraction operand"):
        validate_fraction_scene(Scene.model_validate(actual), teaching)
    with pytest.raises(ValueError, match="already exposed"):
        validate_fraction_scene(task, {**check, "previous_scenes": [actual]})
    # The same validation applies if a later quality pass revises an earlier page.
    with pytest.raises(ValueError, match="reserved independent fraction operand"):
        validate_fraction_scene(Scene.model_validate(actual), {**teaching, "quality_repair_fields": ["content"]})


def test_fresh_plan_reserves_pbl_not_selected_or_presolved_evidence():
    context, _ = _case()
    blueprint = Blueprint.model_validate(context["blueprint"])
    validate_fraction_plan(blueprint, context)
    schema = authoring_contract(Blueprint, context)
    for group in ("InitialAttemptSceneBrief", "IndependentCheckSceneBrief"):
        fields = schema["$defs"][group]["properties"]
        assert fields["type"]["enum"] == ["pbl"]
        assert fields["visual_kind"] == {"type": "null"}
    raw = deepcopy(context["blueprint"])
    initial = next(b for b in raw["scenes"] if b["purpose"] == "independent_attempt")
    initial["type"] = "quiz"
    with pytest.raises(ValueError, match="written PBL"):
        validate_fraction_plan(Blueprint.model_validate(raw), context)
    initial["type"] = "pbl"
    initial["brief"] += " Compare 1/4 and 2/8."
    with pytest.raises(ValueError, match="server allocates"):
        validate_fraction_plan(Blueprint.model_validate(raw), context)


def test_old_versions_and_other_objectives_keep_existing_authoring():
    context, _ = _case()
    for revision in ("visual-first-v4", "visual-first-v5", None):
        old = {**context, "visual_contract": revision}
        assert not fraction_reservations(old)
        assert allocated_scene(_scene_context(old, "independent_check")) is None
        assert authoring_contract(Blueprint, old)["$defs"]["InitialAttemptSceneBrief"]["properties"]["type"]["enum"] == ["quiz", "pbl"]
    for track, topic in (("APPLIED_MATHEMATICS", "Decimal place value"),
                         ("TRUTH_HISTORY", "Equivalent fractions in an original record")):
        request = {**context["request"], "track": track, "topic": topic}
        unrelated = {**context, **request, "request": request, "curriculum_targets": []}
        assert not fraction_reservations(unrelated)


def test_v5_expanded_validation_is_still_active_for_in_progress_scenes():
    context, fixture = _case()
    old = _scene_context({**context, "visual_contract": "visual-first-v5"}, "explain")
    with pytest.raises(ValueError, match="raw LaTeX"):
        validate_draft(Scene, json.dumps(fixture["sample_scenes"][0]), old)


@pytest.mark.asyncio
async def test_actual_generation_boundary_supplies_authoritative_case_to_mock_provider(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.api import classrooms as api

    for key, value in {
        "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "test",
        "GROQ_API_KEY": "", "_provider_retry_at": 0, "_fallback_retry_at": 0,
        "_groq_retry_at": 0,
    }.items():
        monkeypatch.setattr(api, key, value)
    context, _ = _case()
    stage = _scene_context(context, "independent_check")
    draft = _draft(stage)
    response = SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=draft.model_dump_json()), finish_reason="stop",
    )], usage=None)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=response)
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        result = await api.generate_json("Author the requested scene.", Scene, stage)
    assert result == draft
    assert client.chat.completions.create.await_count == 1
    sent = client.chat.completions.create.await_args.kwargs
    assert json.loads(sent["messages"][1]["content"])["server_owned_fraction_stage"] == allocated_scene(stage)
    assert sent["response_format"]["json_schema"]["schema"]["properties"]["learner_task"]["enum"] == [draft.learner_task]
