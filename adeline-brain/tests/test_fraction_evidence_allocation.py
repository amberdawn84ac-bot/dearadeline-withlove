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
    FRACTION_CHECK_PORTFOLIO_TITLE, FRACTION_APPLY_PORTFOLIO_TITLE,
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



def test_generic_bound_application_gets_its_own_fresh_case():
    context, _ = _case()
    apply = next(b for b in context["blueprint"]["scenes"] if b["purpose"] == "apply")
    apply.update(title="Show your reasoning", objective="Explain the mathematical result.",
                 brief="Produce a concrete independent explanation of the comparison.",
                 evidence="A written independent explanation of the comparison.",
                 review_targets=["synthetic-smoke-target"],
                 portfolio_title=FRACTION_APPLY_PORTFOLIO_TITLE)
    plan = Blueprint.model_validate(context["blueprint"])
    validate_fraction_plan(plan, context)
    reservations = fraction_reservations(context)
    assert apply["id"] in reservations
    assert len(reservations) == 3
    stage = _scene_context(context, "apply")
    scene = _draft(stage)
    assert scene.portfolio_title == FRACTION_APPLY_PORTFOLIO_TITLE
    assert validate_draft(Scene, scene.model_dump_json(), stage)
    own = _fraction_operands(scene.learner_task)
    assert own.isdisjoint({operand for scene_id, pairs in reservations.items()
                          if scene_id != apply["id"] for pair in pairs for operand in pair})


def test_portfolio_title_must_be_neutral_and_match_plan_and_scene():
    context, _ = _case()
    stage = _scene_context(context, "independent_check")
    scene = _draft(stage)
    assert scene.portfolio_title == FRACTION_CHECK_PORTFOLIO_TITLE
    schema = authoring_contract(Blueprint, context)
    titles = schema["$defs"]["IndependentCheckSceneBrief"]["properties"]["portfolio_title"]["anyOf"]
    assert {"type": "string", "enum": [FRACTION_CHECK_PORTFOLIO_TITLE]} in titles
    # No numeric operands are present: a pure prose hint used to bypass validation.
    leak = "Pair A is equivalent and Pair B is not"
    stage["requested_scene"]["portfolio_title"] = leak
    with pytest.raises(ValueError, match="neutral portfolio title"):
        validate_fraction_plan(Blueprint.model_validate(context["blueprint"]), context)
    with pytest.raises(ValueError, match="neutral portfolio title"):
        allocated_scene(stage)
    stage["requested_scene"]["portfolio_title"] = None
    assert allocated_scene(stage)["portfolio_title"] is None


def test_rendered_source_use_metadata_cannot_expose_reserved_operand():
    context, fixture = _case()
    stage = _scene_context(context, "independent_check")
    n, d = next(iter(_fraction_operands(_draft(stage).learner_task)))
    earlier = _scene_context(context, "explain")
    raw = deepcopy(fixture["sample_scenes"][0])
    raw["source_uses"] = [{"source_id": "synthetic-source",
                           "supports": f"See the source record for the fraction {n}/{d}.",
                           "evidence_purpose": "inspect_source", "metadata_excerpt": None}]
    with pytest.raises(ValueError, match="reserved independent fraction operand"):
        validate_fraction_scene(Scene.model_validate(raw), earlier)
    with pytest.raises(ValueError, match="already exposed"):
        validate_fraction_scene(_draft(stage), {**stage, "previous_scenes": [raw]})
    # The catalog title/content is independently displayed by the player;
    # neutral supports text must not hide exposure through that source card.
    raw["source_uses"][0]["supports"] = "Inspect the supplied educational record."
    sources = [{"id": "synthetic-source", "title": f"An example of {n}/{d}",
                "content": "Illustrative metadata, not a fetched original."}]
    with pytest.raises(ValueError, match="reserved independent fraction operand"):
        validate_fraction_scene(Scene.model_validate(raw), {**earlier, "supplied_resources": sources})
    with pytest.raises(ValueError, match="already exposed"):
        validate_fraction_scene(_draft(stage), {**stage, "previous_scenes": [raw],
                                                "supplied_resources": sources})


@pytest.mark.asyncio
async def test_actual_generation_boundary_returns_server_scene_without_provider(monkeypatch):
    from unittest.mock import patch
    from app.api import classrooms as api

    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setattr(api, key, "")
    context, _ = _case()
    stage = _scene_context(context, "independent_check")
    draft = _draft(stage)
    with patch("openai.AsyncOpenAI", side_effect=AssertionError("must not reach a provider")) as provider:
        result = await api.generate_json("Author the requested scene.", Scene, stage)
    assert result == draft
    provider.assert_not_called()


@pytest.mark.asyncio
async def test_actual_generation_invalid_reserved_input_fails_closed_without_provider(monkeypatch):
    from fastapi import HTTPException
    from unittest.mock import patch
    from app.api import classrooms as api

    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setattr(api, key, "")
    context, fixture = _case()
    stage = _scene_context(context, "independent_check")
    n, d = next(iter(_fraction_operands(_draft(stage).learner_task)))
    earlier = deepcopy(fixture["sample_scenes"][0])
    earlier["content"] += f" Prior worked example: {n}/{d}."
    stage["previous_scenes"] = [earlier]
    with patch("openai.AsyncOpenAI", side_effect=AssertionError("must not reach a provider")) as provider:
        with pytest.raises(HTTPException) as error:
            await api.generate_json("Author the requested scene.", Scene, stage)
    assert error.value.status_code == 502
    assert "saved scenes are safe" in error.value.detail
    provider.assert_not_called()


@pytest.mark.asyncio
async def test_v6_ordinary_explanation_still_calls_mock_provider(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.api import classrooms as api

    for key, value in {
        "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "test",
        "GROQ_API_KEY": "", "_provider_retry_at": 0, "_fallback_retry_at": 0,
        "_groq_retry_at": 0,
    }.items():
        monkeypatch.setattr(api, key, value)
    context, fixture = _case()
    stage = _scene_context({**context, "visual_contract": "visual-first-v6"}, "explain")
    raw = deepcopy(fixture["sample_scenes"][0])
    raw.update(
        title="Compare equal-sized wholes",
        content="A fraction describes equal-sized parts of a whole. Divide each half into two equal smaller pieces; the shaded amount does not change.",
        key_points=["Use two equal-sized wholes.", "Both models shade the same part of a whole."],
        actions=[{"role_id": next(r["id"] for r in context["blueprint"]["roster"] if r["role"] == "teacher"),
                  "text": "Compare the aligned shaded amounts in the two strips."}],
        learner_task="Describe why two differently partitioned equal-sized wholes can show the same amount.",
        success_criteria=["Explain why the amount shaded is unchanged."],
        family_roles={"elementary":"Draw the two strips and point to the shaded parts.",
                      "middle":"Describe how subdividing the parts preserves the shaded area.",
                      "high_school":"Explain how multiplying numerator and denominator by the same nonzero integer preserves the quotient."},
        visual={"reading":"The equal-sized strips show the same shaded amount.",
                "elements":[{"id":"half","type":"fraction_area","text":"One half","alt":"One of two equal parts shaded.","values":[1,2]},
                            {"id":"fourths","type":"fraction_area","text":"Two fourths","alt":"Two of four equal parts shaded.","values":[2,4]}]},
        worked_example="One third equals two sixths. Split each of three equal pieces into two equal parts; the shaded area is unchanged.",
    )
    draft = Scene.model_validate(raw)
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
    sent = json.loads(client.chat.completions.create.await_args.kwargs["messages"][1]["content"])
    assert sent["reserved_fraction_operands"]
    assert "server_owned_fraction_stage" not in sent


def test_v7_primary_equivalent_fraction_explanation_cannot_plan_concept_map():
    context, _ = _case()
    plan = deepcopy(context["blueprint"])
    primary = next(b for b in plan["scenes"] if b["purpose"] == "explain")
    primary.update(visual_kind="concept_map", visual_reason="Show how numerators and denominators relate.")
    with pytest.raises(ValueError, match="first equivalent-fraction explanation"):
        validate_fraction_plan(Blueprint.model_validate(plan), context)
    # Saved v6 plans retain their existing semantics.
    validate_fraction_plan(Blueprint.model_validate(plan), {**context, "visual_contract": "visual-first-v6"})
    schema = authoring_contract(Blueprint, context)["$defs"]
    assert schema["ExplanationSceneBrief"]["properties"]["visual_kind"]["enum"] == ["fraction_area"]
    assert schema["ExplanationSceneBrief"]["properties"]["type"]["enum"] == ["slide"]
    interactive = schema["ExplanationInteractiveSceneBrief"]["properties"]
    assert interactive["visual_kind"]["enum"] == ["native_activity"]
    assert interactive["mechanism"]["enum"] == ["fraction_compare"]
    schema = authoring_contract(Scene, _scene_context(context, "explain"))["$defs"]
    assert schema["VisualElement"]["properties"]["type"]["enum"] == ["fraction_area"]
    assert schema["Visual"]["properties"]["elements"]["minItems"] == 2
