"""Production failure regressions, with no paid provider calls."""

import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import openai
import pytest

from app.api import classrooms as api
from app.curriculum.classroom import (
    Blueprint, CLASSROOM_AUTHORING_REVISION, RUBRIC_CONTRACT_REVISION, VISUAL_CONTRACT_REVISION,
)
from app.curriculum.estuary_classroom import estuary_classroom
from app.curriculum.runtime_capabilities import authoring_capabilities
from tests.test_autonomous_rubrics import rubric


def context():
    return {
        "track": "CREATION_SCIENCE",
        "authoring_revision": CLASSROOM_AUTHORING_REVISION,
        "rubric_contract": RUBRIC_CONTRACT_REVISION,
        "visual_contract": VISUAL_CONTRACT_REVISION,
        "runtime_capabilities": authoring_capabilities(),
    }


def valid_plan():
    plan = estuary_classroom().blueprint.model_dump(mode="json")
    plan["class_quality_rubric"] = rubric()
    plan["mastery_rubric"] = rubric()
    explanation = next(brief for brief in plan["scenes"] if brief["purpose"] == "explain")
    explanation.update(visual_kind="layer_stack", visual_reason="The cross-section shows why fresher water and denser salty water can occupy different depths.")
    return plan


def response(plan):
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=json.dumps(plan)), finish_reason="stop",
    )])


def test_new_authoring_requires_evidence_and_rubrics_without_breaking_saved_reading():
    contract = api.authoring_contract(Blueprint, context())
    evidence = contract["$defs"]["SceneBrief"]["properties"]["evidence"]
    assert evidence["type"] == "string" and evidence["minLength"] == 1
    assert "evidence" in contract["$defs"]["SceneBrief"]["required"]
    for name in ("teaching_design", "mastery_rubric", "class_quality_rubric"):
        assert "$ref" in contract["properties"][name]
        assert name in contract["required"]
    old = valid_plan()
    old["scenes"][0]["evidence"] = None
    old["mastery_rubric"] = old["class_quality_rubric"] = None
    assert Blueprint.model_validate(old).scenes[0].evidence is None
    # JSON-only fallback providers receive the same contract in the prompt.
    assert api.authoring_response_format("groq", Blueprint, context()) == {"type": "json_object"}


def test_blueprint_schema_encodes_scene_type_purpose_and_mechanism_compatibility():
    contract = api.authoring_contract(Blueprint, context())
    groups = contract["properties"]["scenes"]
    assert groups["type"] == "object"
    assert set(groups["required"]) == set(groups["properties"]) == {
        "opening", "initial_attempt", "explanation", "practice",
        "additional_instruction", "independent_check", "follow_up",
    }
    definitions = contract["$defs"]
    for name, purpose in [
        ("initial_attempt", "independent_attempt"), ("independent_check", "independent_check"),
    ]:
        ref = groups["properties"][name]["$ref"].split("/")[-1]
        independent = definitions[ref]["properties"]
        assert set(independent["type"]["enum"]) == {"quiz", "pbl"}
        assert independent["purpose"]["enum"] == [purpose]
        assert independent["mechanism"] == {"type": "null"}
    for name, purpose in [("explanation", "explain"), ("practice", "practice")]:
        variants = [definitions[option["$ref"].split("/")[-1]]["properties"]
                    for option in groups["properties"][name]["anyOf"]]
        regular, interactive = variants
        assert regular["mechanism"] == {"type": "null"} and "interactive" not in regular["type"]["enum"]
        assert interactive["type"]["enum"] == ["interactive"]
        assert interactive["purpose"]["enum"] == regular["purpose"]["enum"] == [purpose]
        assert set(interactive["mechanism"]["enum"]) == {
            item["id"] for item in authoring_capabilities()["mechanisms"]
        }
    assert "never slide" in groups["description"]


def test_grouped_blueprint_authoring_preserves_existing_saved_format_and_order():
    flat = valid_plan()
    first, explain, practice, check, follow = flat["scenes"]
    grouped = {**flat, "scenes": {
        "opening": [], "initial_attempt": first, "explanation": explain, "practice": practice,
        "additional_instruction": [], "independent_check": check, "follow_up": [follow],
    }}
    saved = api.validate_draft(Blueprint, json.dumps(grouped), context())
    assert [s.id for s in saved.scenes] == [s["id"] for s in flat["scenes"]]
    assert saved.model_dump() == api.validate_draft(Blueprint, json.dumps(flat), context()).model_dump()
    wrong = deepcopy(grouped)
    wrong["scenes"]["independent_check"]["purpose"] = "apply"
    with pytest.raises(ValueError, match="independent_check needs purpose"):
        api.validate_draft(Blueprint, json.dumps(wrong), context())
    missing = deepcopy(grouped)
    del missing["scenes"]["explanation"]
    with pytest.raises(ValueError, match="all seven named scene groups"):
        api.validate_draft(Blueprint, json.dumps(missing), context())
    misplaced = deepcopy(grouped)
    misplaced["scenes"]["opening"] = [practice]
    with pytest.raises(ValueError, match="opening needs purpose"):
        api.validate_draft(Blueprint, json.dumps(misplaced), context())


def test_all_missing_scene_evidence_is_reported_in_one_repair():
    plan = valid_plan()
    for scene in plan["scenes"]:
        scene["evidence"] = None
    with pytest.raises(ValueError) as exc:
        api.validate_draft(Blueprint, json.dumps(plan), context())
    assert all(f"{scene['id']}.evidence" in str(exc.value) for scene in plan["scenes"])


@pytest.mark.asyncio
async def test_schema_negotiation_keeps_request_cap_and_json_mode_uses_full_contract(monkeypatch):
    for key, value in {
        "GEMINI_API_KEY": "test", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "",
        "GROQ_API_KEY": "", "_provider_retry_at": 0, "_fallback_retry_at": 0,
        "_groq_retry_at": 0,
    }.items():
        monkeypatch.setattr(api, key, value)
    plan = valid_plan()
    missing = deepcopy(plan)
    missing["scenes"][0]["evidence"] = None
    missing["scenes"][1]["evidence"] = None
    choices = [
        openai.BadRequestError(
            "response_format schema unsupported",
            response=httpx.Response(400, request=httpx.Request("POST", "https://provider.test")),
            body={"error": {"message": "schema unsupported"}},
        ),
        response(missing), response(plan),
    ]
    calls = []

    async def create(**kwargs):
        calls.append(deepcopy(kwargs))
        result = choices.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=create)
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        result = await api.generate_json("Teach the topic.", Blueprint, context())
    assert result.title == plan["title"]
    assert len(calls) == 3  # request ceiling is unchanged, including negotiation
    assert all(call["response_format"] == {"type": "json_object"} for call in calls[1:])
    prompt_contract = json.loads(calls[1]["messages"][0]["content"].split("JSON schema:\n")[1].split("\nGenerate")[0])
    assert prompt_contract == api.authoring_contract(Blueprint, context())
    repair = calls[2]["messages"][-1]["content"]
    assert all(f"{scene['id']}.evidence" in repair for scene in missing["scenes"][:2])
    assert "not a summary slide" in repair
    assert "AFTER independent_attempt and BEFORE independent_check" in repair
    assert "interactive requires an exact mechanism ID" in repair
    assert "Example of a workshop's STRUCTURE only" in calls[1]["messages"][0]["content"]
    assert "not a fixed length or topic template" in calls[1]["messages"][0]["content"]


def test_workshop_summary_slide_is_still_rejected():
    plan = valid_plan()
    plan["scenes"][-1]["type"] = "slide"
    plan["scenes"][-1]["purpose"] = "reflect"
    with pytest.raises(ValueError, match="ends with work"):
        api.validate_draft(Blueprint, json.dumps(plan), context())


@pytest.mark.asyncio
async def test_full_launch_probe_generates_all_scenes_and_reviews_without_student_records(monkeypatch):
    from app.curriculum.classroom_review import QualityReview
    from app.jobs.launch_probe import _classroom

    reference = estuary_classroom()
    calls = []

    async def generate(_policy, schema, context):
        calls.append(schema.__name__)
        if schema is Blueprint:
            return api.validate_draft(schema, json.dumps(valid_plan()), context)
        if schema is api.Scene:
            scene = next(s for s in reference.scenes if s.id == context["requested_scene"]["id"])
            return api.validate_draft(schema, scene.model_dump_json(), context)
        assert schema is QualityReview
        assert len(context["scenes"]) == len(reference.scenes)
        return schema.model_validate({"findings": [{
            "criterion_id": c["id"], "scene_id": reference.scenes[-1].id,
            "verdict": "pass", "observation": "Fixture asks for a field note containing an independent recommendation.",
        } for c in context["class_quality_rubric"]["criteria"]]})

    monkeypatch.setattr(api, "generate_json", generate)
    assert await _classroom(full=True) == "ok"
    assert calls == ["Blueprint", *(["Scene"] * len(reference.scenes)), "QualityReview"]


@pytest.mark.parametrize("mechanism,fields", [
    ("diagram", {"nodes", "edges"}),
    ("sequence", {"steps"}),
    ("matching", {"choices", "pairs"}),
    ("graph_compare", {"series_a", "series_b", "series_a_label", "series_b_label"}),
    ("molecule_builder", {"formula"}),
    ("matter_properties", {"sample"}),
    ("water_heating", set()),
    ("energy_ramp", set()),
    ("dc_circuit", set()),
    ("fraction_compare", set()),
    ("mass_balance", set()),
    ("air_volume", set()),
])
def test_interaction_authoring_requires_only_its_own_fields(mechanism, fields):
    ctx = {**context(), "requested_scene": {
        "id": "practice", "type": "interactive", "mechanism": mechanism,
    }}
    spec = api.authoring_contract(api.Scene, ctx)["$defs"]["Interaction"]
    expected = {"kind", "prediction_prompt", "observation_prompt"} | fields
    assert set(spec["properties"]) == set(spec["required"]) == expected
    assert spec["additionalProperties"] is False
    assert spec["properties"]["kind"]["enum"] == [mechanism]
    instructions = api.scene_delivery_rules(ctx)
    assert "provide ONLY these fields" in instructions
    assert ('"kind":"matching"' in instructions) == (mechanism == "matching")
    # Only a diagram can have a narration node_id.
    speech = api.authoring_contract(api.Scene, ctx)["$defs"]["Speech"]["properties"]
    assert (speech["node_id"] == {"type": "null"}) == (mechanism != "diagram")


@pytest.mark.parametrize("scene_type", ["slide", "quiz", "pbl"])
def test_scene_schema_disallows_unrendered_activity_and_nonproject_portfolio(scene_type):
    ctx = {**context(), "requested_scene": {"id": "lesson", "type": scene_type}}
    contract = api.authoring_contract(api.Scene, ctx)
    speech = contract["$defs"]["Speech"]["properties"]
    assert speech["focus"]["anyOf"][0]["enum"] == ["content", "task", "visual"]
    assert speech["node_id"] == {"type": "null"}
    assert (contract["properties"]["portfolio_title"] == {"type": "null"}) == (scene_type != "pbl")


def test_diagram_authoring_omits_other_mechanisms_without_weakening_read_validation():
    from app.curriculum.interactive_models import Interaction

    data = {
        "kind": "diagram", "prediction_prompt": "Predict which layer is denser.",
        "observation_prompt": "Compare the diagram nodes and explain the difference.",
        "nodes": [
            {"id": "fresh", "label": "Fresh water", "detail": "Less dense water at the surface."},
            {"id": "salt", "label": "Salt water", "detail": "Denser water nearer the bed."},
        ],
        "edges": [{"source": "fresh", "target": "salt", "label": "Compare density"}],
    }
    validated = Interaction.model_validate(data)
    assert validated.series_a == validated.steps == validated.pairs == []
    with pytest.raises(ValueError, match="Diagrams do not use sequence, matching, or graph data"):
        Interaction.model_validate({**data, "series_a": [1, 2]})


def test_authoring_without_source_images_requires_native_visuals():
    ctx = {**context(), "requested_scene": {
        "id": "explain", "type": "slide", "purpose": "explain",
    }, "supplied_resources": [{"id": "reading", "url": "https://example.test/article"}]}
    contract = api.authoring_contract(api.Scene, ctx)
    visual = contract["$defs"]["VisualElement"]["properties"]
    assert "image" not in visual["type"]["enum"]
    assert visual["url"] == {"type": "null"}
    assert contract["$defs"]["SourceUse"]["properties"]["source_id"]["enum"] == ["reading"]
    assert contract["properties"]["worked_example"]["type"] == "string"
    assert "No source image is supplied" in api.scene_delivery_rules(ctx)


def test_authoring_supplied_images_can_only_use_exact_vetted_urls():
    img = "https://example.test/vetted.png"
    ctx = {**context(), "requested_scene": {"id": "explain", "type": "slide"},
           "supplied_resources": [
               {"id": "reading", "url": "https://example.test/article"},
               {"id": "plate", "url": "https://example.test/page", "image_url": img},
           ]}
    contract = api.authoring_contract(api.Scene, ctx)
    definitions = contract["$defs"]
    assert definitions["Visual"]["properties"]["elements"]["items"]["anyOf"] == [
        {"$ref": "#/$defs/VisualElement"}, {"$ref": "#/$defs/SourcedVisualElement"},
    ]
    image = definitions["SourcedVisualElement"]["properties"]
    assert image["type"]["enum"] == ["image", "annotated_image"]
    assert image["url"]["enum"] == [img]
    assert image["alt"]["minLength"] == 1
    native = definitions["VisualElement"]["properties"]
    assert "image" not in native["type"]["enum"] and native["url"] == {"type": "null"}


def test_only_independent_or_application_projects_can_offer_portfolio_and_practice_needs_steps():
    ctx = {**context(), "requested_scene": {"id": "practice", "type": "pbl", "purpose": "practice"}}
    contract = api.authoring_contract(api.Scene, ctx)
    assert contract["properties"]["portfolio_title"] == {"type": "null"}
    assert contract["properties"]["steps"]["minItems"] == 2
    assert contract["properties"]["source_uses"]["maxItems"] == 0
    for purpose in ("apply", "independent_check"):
        ctx["requested_scene"]["purpose"] = purpose
        assert api.authoring_contract(api.Scene, ctx)["properties"]["portfolio_title"] != {"type": "null"}
        ctx["requested_scene"]["portfolio_title"] = "Field-team sampling note"
        assert api.authoring_contract(api.Scene, ctx)["properties"]["portfolio_title"]["enum"] == ["Field-team sampling note"]
        ctx["requested_scene"].pop("portfolio_title")


def review_contexts():
    plan = valid_plan()
    learner_work = {"text": "Salt water settles below fresh water because it is denser."}
    return (
        {
            "class_quality_rubric": plan["class_quality_rubric"],
            "scene_briefs": plan["scenes"],
            "scenes": [s.model_dump() for s in estuary_classroom().scenes],
        },
        {"targets": [{"id": "SCI.8.TEST", "title": "Compare density"}], "learner_work": learner_work},
        {"rubric": plan["mastery_rubric"], "learner_work": learner_work, "independent": True},
    )


def test_openai_enforces_review_verdicts_and_real_ids_at_generation_time():
    from app.curriculum.classroom_review import QualityReview
    from app.services.classroom_assessment import Review, RubricReview

    quality, skill, formative = review_contexts()
    for schema, ctx, name, field, ids in [
        (QualityReview, quality, "QualityFinding", "criterion_id",
         [c["id"] for c in quality["class_quality_rubric"]["criteria"]]),
        (Review, skill, "Finding", "skill_id", ["SCI.8.TEST"]),
        (RubricReview, formative, "RubricObservation", "criterion_id",
         [c["id"] for c in formative["rubric"]["criteria"]]),
    ]:
        fmt = api.authoring_response_format("openai", schema, ctx)
        assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
        contract = fmt["json_schema"]["schema"]
        properties = contract["$defs"][name]["properties"]
        assert properties[field]["enum"] == ids
        assert set(contract["$defs"][name]["required"]) == set(properties)
        assert contract["$defs"][name]["additionalProperties"] is False
        assert api.authoring_response_format("gemini", schema, ctx) == {"type": "json_object"}
    contract = api.authoring_contract(QualityReview, quality)
    assert contract["$defs"]["QualityFinding"]["properties"]["verdict"]["enum"] == ["pass", "revise"]
    from app.curriculum.classroom_review import scene_evidence_catalog
    props = contract["$defs"]["QualityFinding"]["properties"]
    assert "scene_quote" not in props
    assert props["scene_evidence_ref"]["enum"] == [
        entry["ref"] for entry in scene_evidence_catalog(quality["scenes"])
    ]
    assert contract["$defs"]["QualityFinding"]["properties"]["scene_id"]["enum"] == [
        scene["id"] for scene in quality["scene_briefs"]
    ]
    findings = contract["properties"]["findings"]
    assert findings["minItems"] == findings["maxItems"] == len(quality["class_quality_rubric"]["criteria"])
    skill_contract = api.authoring_contract(Review, skill)
    assert skill_contract["properties"]["findings"]["maxItems"] == 1
    from app.services.classroom_assessment import learner_evidence_catalog
    skill_props = skill_contract["$defs"]["Finding"]["properties"]
    assert "evidence_quote" not in skill_props
    assert skill_props["learner_evidence_ref"]["enum"] == [
        p["ref"] for p in learner_evidence_catalog(skill["learner_work"]["text"])
    ]
    rubric_props = api.authoring_contract(RubricReview, formative)["$defs"]["RubricObservation"]["properties"]
    assert "evidence_quote" not in rubric_props
    assert rubric_props["learner_evidence_ref"]["anyOf"][1] == {"type": "null"}


def test_review_rejects_duplicate_ids_and_invented_quotes_before_persistence():
    from app.curriculum.classroom_review import QualityReview
    from app.services.classroom_assessment import Review, RubricReview

    quality, skill, formative = review_contexts()
    ids = [c["id"] for c in quality["class_quality_rubric"]["criteria"]]
    from app.curriculum.classroom_review import scene_evidence_catalog
    catalog = scene_evidence_catalog(quality["scenes"])
    passage = next(p for p in catalog if p["scene_id"] == quality["scene_briefs"][0]["id"])
    finding = {
        "criterion_id": ids[0], "scene_id": passage["scene_id"],
        "verdict": "pass", "observation": "This is a specific teaching observation.",
        "scene_evidence_ref": passage["ref"], "revision": None,
    }
    with pytest.raises(ValueError, match="exactly once"):
        api.validate_draft(QualityReview, json.dumps({"findings": [finding] * len(ids)}), quality)
    with pytest.raises(ValueError, match="real scene"):
        api.validate_draft(QualityReview, json.dumps({"findings": [
            {**finding, "criterion_id": identity, "scene_id": "invented"} for identity in ids
        ]}), quality)
    with pytest.raises(ValueError, match="supplied scene_evidence_ref"):
        api.validate_draft(QualityReview, json.dumps({"findings": [
            {**finding, "criterion_id": identity, "scene_evidence_ref": "made-up"} for identity in ids
        ]}), quality)
    with pytest.raises(ValueError, match="supplied scene_evidence_ref"):
        api.validate_draft(QualityReview, json.dumps({"findings": [
            {**finding, "criterion_id": identity, "scene_quote": "Made-up scene quote"} for identity in ids
        ]}), quality)
    other = next(p for p in catalog if p["scene_id"] != passage["scene_id"])
    with pytest.raises(ValueError, match="named real scene"):
        api.validate_draft(QualityReview, json.dumps({"findings": [
            {**finding, "criterion_id": identity, "scene_evidence_ref": other["ref"]} for identity in ids
        ]}), quality)
    resolved = api.validate_draft(QualityReview, json.dumps({"findings": [
        {**finding, "criterion_id": identity} for identity in ids
    ]}), quality)
    assert all(f.scene_quote == passage["text"] for f in resolved.findings)
    from app.services.classroom_assessment import learner_evidence_catalog
    passage = learner_evidence_catalog(skill["learner_work"]["text"])[0]
    answer = {
        "skill_id": "SCI.8.TEST", "result": "demonstrated", "confidence": 0.95,
        "learner_evidence_ref": passage["ref"], "reasoning": "A specific justification.",
        "next_step": "Explain a different example.",
    }
    result = api.validate_draft(Review, json.dumps({"findings": [answer]}), skill)
    assert result.findings[0].evidence_quote == passage["text"]
    for bad in (
        {**answer, "evidence_quote": "Invented learner quote"},
        {**answer, "learner_evidence_ref": "made-up"},
        {**answer, "learner_evidence_ref": None},
    ):
        with pytest.raises(ValueError, match="learner_evidence_ref"):
            api.validate_draft(Review, json.dumps({"findings": [bad]}), skill)
    with pytest.raises(ValueError, match="distinct supplied curriculum targets"):
        api.validate_draft(Review, json.dumps({"findings": [answer, answer]}), skill)
    observations = [{
        "criterion_id": c["id"], "level": "proficient", "learner_evidence_ref": passage["ref"],
        "explanation": "A specific explanation.", "next_step": "Try a different example.",
    } for c in formative["rubric"]["criteria"]]
    result = api.validate_draft(RubricReview, json.dumps({"observations": observations}), formative)
    assert all(o.evidence_quote == passage["text"] for o in result.observations)
    invalid = [{**o, "learner_evidence_ref": "made-up"} for o in observations]
    with pytest.raises(ValueError, match="learner_evidence_ref"):
        api.validate_draft(RubricReview, json.dumps({"observations": invalid}), formative)
    from app.services.classroom_assessment import checked_rubric_review
    absent = [{**o, "learner_evidence_ref": None} for o in observations]
    result = api.validate_draft(RubricReview, json.dumps({"observations": absent}), formative)
    checked = checked_rubric_review(result, formative["rubric"], formative["learner_work"], True)
    assert all(o["level"] == "insufficient_evidence" for o in checked)


def test_exact_learner_references_are_bounded_and_attempt_specific():
    from app.services.classroom_assessment import learner_evidence_catalog, resolve_assessment_review, Review

    text = "  I saw a boundary.\n" + ("The measured value changed.  " * 240) + "\nLast observation: 4."
    catalog = learner_evidence_catalog(text)
    assert catalog
    assert len({p["ref"] for p in catalog}) == len(catalog)
    assert all(p["text"] in text and 0 < len(p["text"]) <= 1500 for p in catalog)
    assert any("Last observation: 4." in p["text"] for p in catalog)
    assert any("\n" in p["text"] or "  " in p["text"] for p in catalog)
    assert not learner_evidence_catalog(" \n ")
    other = learner_evidence_catalog(text + " Additional evidence.")
    assert not {p["ref"] for p in catalog}.intersection(p["ref"] for p in other)
    answer = {"skill_id": "ratio", "result": "demonstrated", "confidence": .95,
              "learner_evidence_ref": catalog[0]["ref"], "reasoning": "The observation supports the claim.",
              "next_step": "Try the same concept in another setting."}
    with pytest.raises(ValueError, match="current learner"):
        resolve_assessment_review(Review, json.dumps({"findings": [answer]}), text + " Different work.")


@pytest.mark.asyncio
async def test_skill_provider_uses_current_evidence_catalog_and_reasoning_reviewer(monkeypatch):
    from app.services.classroom_assessment import Review, learner_evidence_catalog

    for key, value in {
        "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "test",
        "GROQ_API_KEY": "", "_provider_retry_at": 0, "_fallback_retry_at": 0,
        "_groq_retry_at": 0,
    }.items():
        monkeypatch.setattr(api, key, value)
    _, ctx, _ = review_contexts()
    passage = learner_evidence_catalog(ctx["learner_work"]["text"])[0]
    valid = {"findings": [{
        "skill_id": ctx["targets"][0]["id"], "result": "demonstrated", "confidence": .95,
        "learner_evidence_ref": passage["ref"], "reasoning": "The learner explains the given mechanism.",
        "next_step": "Apply the same concept to a different setting.",
    }]}
    invalid = deepcopy(valid)
    invalid["findings"][0]["learner_evidence_ref"] = "invented"
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=[response(invalid), response(valid)])
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        result = await api.generate_json("Assess the learner evidence.", Review, ctx)
    assert result.findings[0].evidence_quote == passage["text"]
    calls = client.chat.completions.create.await_args_list
    assert len(calls) == 2
    assert all(c.kwargs["model"] == "gpt-5.4-mini" for c in calls)
    assert all(c.kwargs["max_completion_tokens"] == 3000 for c in calls)
    sent = json.loads(calls[0].kwargs["messages"][1]["content"])
    assert sent["learner_evidence_catalog"] == learner_evidence_catalog(ctx["learner_work"]["text"])
    assert "learner_evidence_ref" in calls[-1].kwargs["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_real_provider_review_contract_retries_invalid_verdict_and_duplicate_id(monkeypatch):
    from app.curriculum.classroom_review import QualityReview

    for key, value in {
        "GEMINI_API_KEY": "", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "test",
        "GROQ_API_KEY": "", "_provider_retry_at": 0, "_fallback_retry_at": 0,
        "_groq_retry_at": 0,
    }.items():
        monkeypatch.setattr(api, key, value)
    from app.curriculum.classroom_review import scene_evidence_catalog
    ctx, _, _ = review_contexts()
    passage = next(p for p in scene_evidence_catalog(ctx["scenes"])
                   if p["scene_id"] == ctx["scene_briefs"][0]["id"])
    valid = {"findings": [{
        "criterion_id": c["id"], "scene_id": ctx["scene_briefs"][0]["id"],
        "verdict": "pass", "observation": "The scene provides a specific teaching example.",
        "scene_evidence_ref": passage["ref"],
        "revision": None,
    } for c in ctx["class_quality_rubric"]["criteria"]]}
    invalid = deepcopy(valid)
    invalid["findings"][0]["verdict"] = "partial"
    duplicate = deepcopy(valid)
    duplicate["findings"][1]["criterion_id"] = duplicate["findings"][0]["criterion_id"]
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=[
        response(invalid), response(duplicate), response(valid),
    ])
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        result = await api.generate_json("Review the classroom.", QualityReview, ctx)
    expected = deepcopy(valid)
    for finding in expected["findings"]:
        finding.pop("scene_evidence_ref")
        finding["scene_quote"] = passage["text"]
        finding.update(gap_type=None, required_gap=None, repair_fields=[])
    assert result.model_dump() == expected
    calls = client.chat.completions.create.await_args_list
    assert "scene_evidence_catalog" in json.loads(calls[0].kwargs["messages"][1]["content"])
    assert len(calls) == 3
    assert all(c.kwargs["response_format"]["json_schema"]["strict"] for c in calls)
    assert all(c.kwargs["model"] == "gpt-5.4-mini" for c in calls)
    assert all(c.kwargs["max_completion_tokens"] == 3000 and c.kwargs["reasoning_effort"] == "low" for c in calls)
    assert all("max_tokens" not in c.kwargs for c in calls)
    assert "exactly once" in calls[-1].kwargs["messages"][-1]["content"]
    assert "independent evidence reviewer, not Adeline the author" in calls[0].kwargs["messages"][0]["content"]


def test_quality_evidence_catalog_does_not_cite_keys_or_stale_passages():
    from app.curriculum.classroom_review import scene_evidence_catalog, resolve_quality_review

    current = {
        "id": "s-test", "content": "a" * 605 + " actual newer explanation",
        "learner_task": "Compare the samples using a clear reasoning step.",
        "question": {"prompt": "How do you compare?", "choices": [],
                     "answer": "hidden-solution-key", "explanation": "hidden-quiz-explanation"},
    }
    catalog = scene_evidence_catalog([current])
    assert all(5 <= len(p["text"]) <= 600 for p in catalog)
    assert all("hidden-" not in p["text"] for p in catalog)
    assert "".join(p["text"] for p in catalog[:2]) == current["content"]
    task = next(p for p in catalog if p["text"] == current["learner_task"])
    findings = [{"criterion_id": key, "scene_id": current["id"],
                 "verdict": "pass", "observation": "The task requires actual comparison.",
                 "scene_evidence_ref": task["ref"], "revision": None}
                for key in ("reasoning", "application")]
    current["learner_task"] = "Use a different comparison after revision."
    resolved = resolve_quality_review(json.dumps({"findings": findings}), [current])
    assert all(f.scene_quote == current["learner_task"] for f in resolved.findings)


def test_mixture_slider_domain_is_explicit_and_fails_closed():
    from app.curriculum.classroom import SCENE_POLICY, Simulation

    sample = {"model": "mixture_fraction",
              "x": {"label": "Water", "unit": "mL", "minimum": 0, "maximum": 100, "initial": 50, "step": 1},
              "y": {"label": "Solution", "unit": "mL", "minimum": 0, "maximum": 100, "initial": 50, "step": 1},
              "output_label": "Fraction", "explanation": "Compare one part to the total.",
              "prediction_prompt": "Predict the fraction.", "observation_prompt": "Compare the actual fraction."}
    with pytest.raises(ValueError, match="nonzero total"):
        Simulation.model_validate(sample)
    sample["x"]["minimum"] = 1
    assert Simulation.model_validate(sample).x.minimum == 1
    assert "SUM\nmust be strictly positive" in SCENE_POLICY


def test_explicit_portfolio_request_requires_planned_independent_artifact():
    from app.curriculum.classroom_quality import portfolio_requested, validate_teaching_plan, validate_teaching_scene

    assert portfolio_requested({"learning_need": "Save a portfolio field-team note."})
    assert portfolio_requested({"portfolio_required": True})
    assert not portfolio_requested({"topic": "History of portfolio management"})
    assert not portfolio_requested({"learning_need": "Do not save a portfolio note."})
    plan = valid_plan()
    with pytest.raises(ValueError, match="explicitly requires a portfolio artifact"):
        validate_teaching_plan(Blueprint.model_validate(plan), authoring_capabilities(), require_portfolio=True)
    independent = next(s for s in plan["scenes"] if s["purpose"] == "independent_check")
    independent["type"] = "pbl"
    independent["portfolio_title"] = "Field-team sampling note"
    bp = Blueprint.model_validate(plan)
    validate_teaching_plan(bp, authoring_capabilities(), require_portfolio=True)
    project = next(s for s in estuary_classroom().scenes if s.portfolio_title)
    project = project.model_copy(update={"id": independent["id"], "portfolio_title": independent["portfolio_title"]})
    sources = [{"id": use.source_id} for use in project.source_uses]
    validate_teaching_scene(project, independent, [], sources)
    with pytest.raises(ValueError, match="planned portfolio_title"):
        validate_teaching_scene(project.model_copy(update={"portfolio_title": None}), independent, [], sources)
    independent["purpose"] = "practice"
    with pytest.raises(ValueError, match="Plan portfolio titles only"):
        Blueprint.model_validate(plan)


def test_portfolio_required_request_has_distinct_cache_identity():
    regular = api.ClassroomRequest(topic="Water sampling", track="CREATION_SCIENCE", level="8")
    required = regular.model_copy(update={"portfolio_required": True})
    assert api.classroom_slug(regular, "student") != api.classroom_slug(required, "student")


@pytest.mark.parametrize("track,center,rows", [
    ("CREATION_SCIENCE", "Atmosphere", [["contains", "Troposphere", "Most weather occurs here."], ["contains", "Stratosphere", "Contains the ozone layer."]]),
    ("HEALTH_NATUROPATHY", "Circulation", [["transports", "Oxygen", "Blood carries oxygen to tissues."], ["returns", "Carbon dioxide", "Blood carries carbon dioxide toward lungs."]]),
    ("HOMESTEADING", "Garden water", [["enters", "Soil", "Water infiltrates soil."], ["leaves through", "Evaporation", "Liquid becomes vapor."]]),
    ("GOVERNMENT_ECONOMICS", "Fixed budget", [["requires", "Choice", "Resources are limited."], ["creates", "Opportunity cost", "A declined alternative has value."]]),
    ("JUSTICE_CHANGEMAKING", "Evidence assessment", [["examines", "Source", "Who made the statement?"], ["distinguishes", "Inference", "An interpretation is not an observation."]]),
    ("DISCIPLESHIP", "Reading a passage", [["examines", "Text", "Read the supplied passage."], ["considers", "Application", "Distinguish application from quotation."]]),
    ("TRUTH_HISTORY", "Historical inquiry", [["compares", "Accounts", "Check who wrote each account."], ["orders", "Events", "Distinguish chronology from cause."]]),
    ("ENGLISH_LITERATURE", "Argument", [["states", "Claim", "A proposition to examine."], ["uses", "Evidence", "Support the proposition."]]),
    ("APPLIED_MATHEMATICS", "Rectangle area", [["uses", "Length and width", "Multiply perpendicular side lengths."], ["expressed in", "Square units", "Area counts unit squares."]]),
    ("CREATIVE_ECONOMY", "Prototype", [["responds to", "User need", "Identify a problem to solve."], ["tested by", "Feedback", "Compare outcomes with criteria."]]),
])
def test_v7_all_ten_tracks_require_visual_and_accept_labelled_maps(track, center, rows):
    from app.curriculum.classroom import VisualElement
    from app.curriculum.runtime_capabilities import REPRESENTATION_RECIPES
    ctx = {**context(), "track": track}
    plan = valid_plan()
    plan["integrated_tracks"] = [track]
    brief = next(b for b in plan["scenes"] if b["purpose"] == "explain")
    brief.update(visual_kind="concept_map", visual_reason=f"Show how {center} relates to two named concepts.")
    assert api.validate_draft(Blueprint, json.dumps(plan), ctx)
    assert "concept_map" in REPRESENTATION_RECIPES[track]["representations"]
    assert REPRESENTATION_RECIPES[track]["illustration"]
    visual = VisualElement(id="map", type="concept_map", text=center, alt=f"Two relationships from {center}.", rows=rows)
    assert visual.rows == rows
    brief["visual_kind"] = "worked_example"
    with pytest.raises(ValueError, match="actual visual explanation"):
        api.validate_draft(Blueprint, json.dumps(plan), ctx)
    if track not in {"APPLIED_MATHEMATICS", "CREATION_SCIENCE"}:
        assert api.validate_draft(Blueprint, json.dumps(plan), {**ctx, "visual_contract": "visual-first-v6"})


def test_v7_plan_rejects_unavailable_images_and_completed_independent_maps():
    plan = valid_plan()
    explanation = next(b for b in plan["scenes"] if b["purpose"] == "explain")
    explanation["visual_kind"] = "annotated_image"
    with pytest.raises(ValueError, match="no supplied image"):
        api.validate_draft(Blueprint, json.dumps(plan), context())
    with_image = {**context(), "supplied_resources": [{"id": "plate", "image_url": "https://example.org/plate.png"}]}
    assert api.validate_draft(Blueprint, json.dumps(plan), with_image)
    for ctx, allowed in [(context(), False), (with_image, True)]:
        schema = api.authoring_contract(Blueprint, ctx)
        visual = schema["$defs"]["ExplanationSceneBrief"]["properties"]["visual_kind"]["anyOf"][0]["enum"]
        assert ("annotated_image" in visual) is allowed
        independent = schema["$defs"]["IndependentCheckSceneBrief"]["properties"]["visual_kind"]["anyOf"][0]["enum"]
        assert "concept_map" not in independent and "annotated_image" not in independent
    check = next(b for b in plan["scenes"] if b["purpose"] == "independent_check")
    check["visual_kind"] = "concept_map"
    with pytest.raises(ValueError, match="independent evidence"):
        api.validate_draft(Blueprint, json.dumps(plan), with_image)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["invalid_draft", "unsupported_schema"])
async def test_single_attempt_calibration_never_retries_or_falls_back(monkeypatch, failure):
    from fastapi import HTTPException
    for name, value in {
        "GEMINI_API_KEY": "test", "GOOGLE_API_KEY": "", "OPENAI_API_KEY": "fallback",
        "GROQ_API_KEY": "", "_provider_retry_at": 0, "_fallback_retry_at": 0,
        "_groq_retry_at": 0,
    }.items():
        monkeypatch.setattr(api, name, value)
    bad = valid_plan()
    bad["scenes"][0]["evidence"] = None
    error = openai.BadRequestError(
        "response_format schema unsupported",
        response=httpx.Response(400, request=httpx.Request("POST", "https://provider.test")),
        body={"error": {"message": "schema unsupported"}},
    )
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=[error if failure == "unsupported_schema" else response(bad)])
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager) as provider:
        with pytest.raises(HTTPException):
            await api.generate_json("Teach the topic.", Blueprint, context(), single_attempt=True)
        assert provider.call_count == 1
    assert client.chat.completions.create.await_count == 1
