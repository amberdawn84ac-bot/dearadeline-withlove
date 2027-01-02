"""Regression for visual-first authoring, deterministic representations and saved reference lessons."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException, Response
from pydantic import ValidationError

from app.api import classrooms as api
from app.curriculum.classroom import (
    Blueprint, CLASSROOM_AUTHORING_REVISION, Scene, VisualElement, VISUAL_CONTRACT_REVISION,
    public_classroom,
)
from app.curriculum.classroom_quality import validate_teaching_scene
from app.curriculum.energy_classroom import ENERGY_ITEM, ENERGY_TITLE, energy_classroom
from app.curriculum.fraction_classroom import FRACTION_ITEM, FRACTION_TARGET, FRACTION_TITLE, fraction_classroom
from app.curriculum.runtime_capabilities import authoring_capabilities
from app.curriculum.reference_investigations import (
    CIRCUIT_ITEM, CIRCUIT_TITLE, EQUIVALENCE_ITEM, EQUIVALENCE_TITLE,
    circuit_classroom, equivalence_classroom,
)
from app.schemas.api_models import Track


@pytest.mark.parametrize("kind,values,labels", [
    ("number_line", [0, .5, 1], ["Zero", "Half", "One"]),
    ("number_line", [-3, -1, 2], ["Start", "Second", "End"]),
    ("fraction_area", [0, 4], []),
    ("fraction_area", [5, 8], []),
    ("fraction_area", [12, 12], []),
    ("process", [], ["Observe", "Compare", "Explain"]),
    ("timeline", [-44, 79, 79], ["First", "Second", "Third"]),
    ("chart", [-2, 0, 4], ["Loss", "None", "Gain"]),
])
def test_valid_native_representation(kind, values, labels):
    element = VisualElement(id="model", type=kind, text="Compare the values",
                            alt="A representation with labelled values.", values=values, labels=labels)
    assert element.values == values


@pytest.mark.parametrize("kind,values,labels", [
    ("fraction_area", [1, 0], []),
    ("fraction_area", [3, 2], []),
    ("fraction_area", [1.5, 4], []),
    ("fraction_area", [2, 13], []),
    ("number_line", [0, 0, 1], ["First", "Second", "Third"]),
    ("number_line", [1, 0], ["First", "Second"]),
    ("number_line", [0, float("inf")], ["First", "Second"]),
    ("number_line", [0, 1], ["Only one"]),
    ("process", [], ["Start", " start "]),
    ("process", [1], ["Start", "End"]),
    ("timeline", [79, -44], ["First", "Second"]),
    ("timeline", [-1, 0, 1], ["First", "Second", "Third"]),
    ("timeline", [2.5, 3], ["First", "Second"]),
])
def test_bad_native_visual_data_is_rejected(kind, values, labels):
    with pytest.raises(ValidationError):
        VisualElement(id="bad", type=kind, text="Visual", alt="A text alternative.",
                      values=values, labels=labels)


def test_visual_first_plan_and_scene_cannot_silently_fall_back_to_prose():
    lesson = fraction_classroom()
    context = {
        "authoring_revision": CLASSROOM_AUTHORING_REVISION,
        "visual_contract": VISUAL_CONTRACT_REVISION,
        "runtime_capabilities": authoring_capabilities(),
        "track": "APPLIED_MATHEMATICS",
    }
    assert api.validate_draft(Blueprint, lesson.blueprint.model_dump_json(), context)
    draft = lesson.blueprint.model_dump()
    draft["scenes"][1].update(visual_kind=None, visual_reason=None)
    with pytest.raises(ValueError, match="teaching representation"):
        api.validate_draft(Blueprint, Blueprint(**draft).model_dump_json(), context)
    draft["scenes"][1].update(visual_kind="worked_example", visual_reason="Explain how equal pieces compare in a worked example.")
    with pytest.raises(ValueError, match="actual visual explanation"):
        api.validate_draft(Blueprint, Blueprint(**draft).model_dump_json(), context)
    # Old saved plans are still readable. They are not retroactively rejected.
    assert api.validate_draft(Blueprint, Blueprint(**draft).model_dump_json(),
                              {**context, "visual_contract": None})
    brief = lesson.blueprint.scenes[1].model_dump()
    explanation = lesson.scenes[1].model_dump()
    explanation.update(visual=None, actions=[{"role_id": "adeline", "text": "Compare the two fractions."}])
    with pytest.raises(ValueError, match="planned fraction_area"):
        validate_teaching_scene(Scene(**explanation), brief, [], [])
    timeline = {"id": "year", "type": "timeline", "text": "Two events", "alt": "Early and later event",
                "values": [1900, 1920], "labels": ["Early", "Later"]}
    explanation["visual"] = {"reading": "The events happened in this order.", "elements": [timeline]}
    with pytest.raises(ValueError, match="supplied cited source"):
        validate_teaching_scene(Scene(**explanation), {**brief, "visual_kind": "timeline"}, [], [])


def test_new_fraction_scene_rejects_hidden_comparison_data_but_saved_schema_is_readable():
    lesson = fraction_classroom()
    scene = lesson.scenes[1].model_dump()
    brief = lesson.blueprint.scenes[1].model_dump()
    brief["purpose"] = "independent_check"
    scene["worked_example"] = None  # isolate the hidden-fields regression
    scene["actions"] = [{"role_id": "adeline", "text": "Compare the shown values."}]
    scene["visual"] = {
        "reading": "Compare the given representations and explain your reasoning.",
        "elements": [{
            "id": "fraction_area_model", "type": "fraction_area", "text": "Fraction Area Model",
            "alt": "Visual representation of equivalent fractions with area models.",
            "labels": ["1/2", "2/4"], "values": [1, 1], "headers": ["Part A", "Part B"],
            "rows": [["1/2", "2/4"], ["1/3", "2/6"]],
        }],
    }
    # Saved documents still parse. The new authoring gate must not approve a
    # task whose visible strip is 1/1 but whose comparison data disappears.
    legacy_scene = Scene(**scene)
    assert legacy_scene.visual.elements[0].values == [1, 1]
    with pytest.raises(ValueError, match="fraction_area renders one strip"):
        validate_teaching_scene(legacy_scene, brief, [], [])
    scene["visual"]["elements"] = [
        {"id": "first", "type": "fraction_area", "text": "First strip",
         "alt": "One of two equal parts shaded.", "values": [1, 2]},
        {"id": "second", "type": "fraction_area", "text": "Second strip",
         "alt": "Three of six equal parts shaded.", "values": [3, 6]},
    ]
    # Two separate elements carry all inputs without relying on ignored fields.
    validate_teaching_scene(Scene(**scene), brief, [], [])


def test_new_table_scene_rejects_data_in_fields_the_renderer_does_not_show():
    lesson = fraction_classroom()
    scene = lesson.scenes[1].model_dump()
    brief = {**lesson.blueprint.scenes[1].model_dump(), "visual_kind": "table"}
    scene["actions"] = [{"role_id": "adeline", "text": "Compare the shown values."}]
    scene["visual"] = {
        "reading": "Compare the numerator and denominator for the two fractions.",
        "elements": [{
            "id": "example", "type": "table", "text": "Example of Equivalent Fractions",
            "labels": ["Fraction", "Equivalent Fraction"], "values": [1, 2, 2, 4],
            "headers": ["1/2", "2/4"], "rows": [["1", "2"], ["2", "4"]],
        }],
    }
    legacy_scene = Scene(**scene)
    assert legacy_scene.visual.elements[0].rows == [["1", "2"], ["2", "4"]]
    with pytest.raises(ValueError, match="table renders headers and rows"):
        validate_teaching_scene(legacy_scene, brief, [], [])
    scene["visual"]["elements"][0].update(
        labels=[], values=[], headers=["Quantity", "First fraction", "Second fraction"],
        rows=[["Numerator", "1", "2"], ["Denominator", "2", "4"]],
    )
    validate_teaching_scene(Scene(**scene), brief, [], [])


@pytest.mark.asyncio
async def test_visual_cache_revision_isolated_but_saved_attempt_locks_survive():
    request = api.ClassroomRequest(topic="Synthetic fractions", track=Track.APPLIED_MATHEMATICS, level="6")
    assert VISUAL_CONTRACT_REVISION == "visual-first-v7"
    assert CLASSROOM_AUTHORING_REVISION == "rich-lessons-v2"
    with patch.object(api, "VISUAL_CONTRACT_REVISION", "visual-first-v4"):
        legacy_slug = api.classroom_slug(request, "student")
    with patch.object(api, "VISUAL_CONTRACT_REVISION", "visual-first-v5"):
        v5_slug = api.classroom_slug(request, "student")
    with patch.object(api, "VISUAL_CONTRACT_REVISION", "visual-first-v6"):
        v6_slug = api.classroom_slug(request, "student")
    assert len({legacy_slug, v5_slug, v6_slug, api.classroom_slug(request, "student")}) == 4
    lesson = fraction_classroom()
    # Existing private experience keeps its prior opaque slug/request and
    # authoring revision. Do not reconstruct or replace it from a new cache.
    doc = {
        **lesson.model_dump(),
        "canonical_slug": legacy_slug,
        "visual_contract": "visual-first-v1",
        "authoring_revision": "rich-lessons-v2",
        "request": request.model_dump(mode="json"),
        "phase": "ready",
        "responses": {},
    }
    record = {"id": "saved", "title": "Saved lesson", "metadata": doc}
    original = deepcopy(record)
    with (
        patch("app.services.rate_limit.enforce_rate_limit", AsyncMock()),
        patch.object(api.student_experience_store, "get", AsyncMock(return_value=record)),
        patch.object(api.student_experience_store, "claim", AsyncMock()) as claim,
        patch.object(api.canonical_store, "get", AsyncMock()) as shared,
        patch.object(api, "generate_json", AsyncMock()) as generate,
    ):
        reopened = await api.prepare_classroom("student", "saved-item", request)
        assert reopened["phase"] == "ready"
        assert reopened["classroom"]["scenes"][0]["response_required"]
        claim.assert_not_called()
        shared.assert_not_called()
        generate.assert_not_called()
        assert record == original

    # The server navigation guard still rejects skipping the first unsaved
    # attempt on that same legacy private document, not only the UI flag.
    conn = AsyncMock()
    conn.transaction = MagicMock()
    conn.fetchrow.return_value = {"id": "saved", "metadataJson": doc}
    with patch.object(api, "get_db_conn", AsyncMock(return_value=conn)):
        with pytest.raises(HTTPException) as denied:
            await api.save_classroom_position(
                "student", "saved-item",
                api.ClassroomPositionBody(scene_id=lesson.scenes[1].id, revision=0),
                Response(),
            )
    assert denied.value.status_code == 422
    assert "required attempt" in denied.value.detail
    conn.execute.assert_not_called()
    assert record == original


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_authoring_schema_exposes_native_visuals_and_requires_planned_visual(provider):
    lesson = fraction_classroom()
    context = {
        "authoring_revision": CLASSROOM_AUTHORING_REVISION,
        "requested_scene": lesson.blueprint.scenes[1].model_dump(),
        "blueprint": lesson.blueprint.model_dump(),
        "runtime_capabilities": authoring_capabilities(),
        "supplied_resources": [],
    }
    contract = api.authoring_response_format(provider, Scene, context)["json_schema"]["schema"]
    assert contract["properties"]["visual"]["$ref"] == "#/$defs/Visual"
    types = contract["$defs"]["VisualElement"]["properties"]["type"]["enum"]
    assert {"number_line", "fraction_area", "process", "timeline"}.issubset(types)
    assert "image" not in types


@pytest.mark.asyncio
async def test_reference_fractions_opens_without_generation_and_preserves_private_work():
    conn = AsyncMock()
    records = {}

    async def get(student_id, item_id):
        return records.get((student_id, item_id))

    async def save(student_id, item_id, **data):
        record = {"id": student_id, "title": data["title"], "metadata": deepcopy(data["metadata"])}
        records[student_id, item_id] = record
        return record

    skips = AsyncMock()
    with (
        patch("app.services.rate_limit.enforce_rate_limit", AsyncMock()),
        patch("app.services.learning_loop.known_skills", AsyncMock(return_value=[{
            "id": FRACTION_TARGET, "title": "Compare fractions", "track": "APPLIED_MATHEMATICS",
            "description": "Compare fractions related to the same whole.",
        }])) as known,
        patch.object(api, "get_db_conn", AsyncMock(return_value=conn)),
        patch.object(api.student_experience_store, "get", side_effect=get),
        patch.object(api.student_experience_store, "claim", AsyncMock(return_value=SimpleNamespace(claimed=True))),
        patch.object(api.student_experience_store, "save_ready", side_effect=save),
        patch.object(api, "generate_json", skips),
    ):
        request = api.ClassroomRequest(topic="Ignored forged topic", track=Track.CREATION_SCIENCE)
        first = await api.prepare_classroom("first", FRACTION_ITEM, request)
        assert first["phase"] == "ready"
        assert first["title"] == FRACTION_TITLE
        assert first["request"]["targets"] == [FRACTION_TARGET]
        assert first["request"]["track"] == "APPLIED_MATHEMATICS"
        assert first["classroom"]["scenes"][0]["response_required"]
        records["first", api.plan_key(FRACTION_ITEM)]["metadata"]["responses"]["first-comparison"] = {"text": "My first answer."}
        reopened = await api.get_classroom("first", FRACTION_ITEM)
        second = await api.prepare_classroom("second", FRACTION_ITEM, request)
        assert known.await_args_list[0].args[1] == [FRACTION_TARGET]
        assert reopened["responses"]["first-comparison"]["text"] == "My first answer."
        assert second["responses"] == {}
        assert first["classroom"] == second["classroom"]
        skips.assert_not_called()
    visible = public_classroom(fraction_classroom())
    assert "answer" not in visible["scenes"][-1]["question"]
    assert visible["scenes"][1]["visual"]["elements"][0]["values"] == [2, 4]


@pytest.mark.asyncio
async def test_reference_energy_opens_without_generation_for_each_learner():
    conn = AsyncMock()
    records = {}

    async def get(student_id, item_id):
        return records.get((student_id, item_id))

    async def save(student_id, item_id, **data):
        record = {"id": student_id, "title": data["title"], "metadata": deepcopy(data["metadata"])}
        records[student_id, item_id] = record
        return record

    skips = AsyncMock()
    with (
        patch("app.services.rate_limit.enforce_rate_limit", AsyncMock()),
        patch("app.services.learning_loop.known_skills", AsyncMock(return_value=[])),
        patch.object(api, "get_db_conn", AsyncMock(return_value=conn)),
        patch.object(api.student_experience_store, "get", side_effect=get),
        patch.object(api.student_experience_store, "claim", AsyncMock(return_value=SimpleNamespace(claimed=True))),
        patch.object(api.student_experience_store, "save_ready", side_effect=save),
        patch.object(api, "generate_json", skips),
    ):
        request = api.ClassroomRequest(topic="Forged topic", track=Track.APPLIED_MATHEMATICS)
        first = await api.prepare_classroom("first", ENERGY_ITEM, request)
        assert first["phase"] == "ready"
        assert first["title"] == ENERGY_TITLE
        assert first["request"]["track"] == "CREATION_SCIENCE"
        assert first["request"]["targets"] == []
        assert first["classroom"]["scenes"][2]["interaction"]["kind"] == "energy_ramp"
        records["first", api.plan_key(ENERGY_ITEM)]["metadata"]["responses"]["predict-energy"] = {"text": "My own prediction."}
        opened = await api.get_classroom("first", ENERGY_ITEM)
        second = await api.prepare_classroom("second", ENERGY_ITEM, request)
        assert opened["responses"]["predict-energy"]["text"] == "My own prediction."
        assert second["responses"] == {}
        skips.assert_not_called()
    assert "answer" not in public_classroom(energy_classroom())["scenes"][-1]["question"]


@pytest.mark.parametrize("item,title,track,kind,factory", [
    (CIRCUIT_ITEM, CIRCUIT_TITLE, "CREATION_SCIENCE", "dc_circuit", circuit_classroom),
    (EQUIVALENCE_ITEM, EQUIVALENCE_TITLE, "APPLIED_MATHEMATICS", "fraction_compare", equivalence_classroom),
])
@pytest.mark.asyncio
async def test_new_reference_labs_open_and_save_privately(item, title, track, kind, factory):
    records = {}

    async def get(student_id, item_id):
        return records.get((student_id, item_id))

    async def save(student_id, item_id, **data):
        record = {"id": student_id, "title": data["title"], "metadata": deepcopy(data["metadata"])}
        records[student_id, item_id] = record
        return record

    provider = AsyncMock()
    with (
        patch("app.services.rate_limit.enforce_rate_limit", AsyncMock()),
        patch("app.services.learning_loop.known_skills", AsyncMock(return_value=[])),
        patch.object(api, "get_db_conn", AsyncMock(return_value=AsyncMock())),
        patch.object(api.student_experience_store, "get", side_effect=get),
        patch.object(api.student_experience_store, "claim", AsyncMock(return_value=SimpleNamespace(claimed=True))),
        patch.object(api.student_experience_store, "save_ready", side_effect=save),
        patch.object(api, "generate_json", provider),
    ):
        request = api.ClassroomRequest(topic="Forged topic", track=Track.DISCIPLESHIP, targets=["fake"])
        first = await api.prepare_classroom("one", item, request)
        assert first["phase"] == "ready"
        assert first["title"] == title
        assert first["request"]["track"] == track
        assert first["request"]["targets"] == []
        assert first["classroom"]["scenes"][2]["interaction"]["kind"] == kind
        key = first["classroom"]["scenes"][0]["id"]
        records["one", api.plan_key(item)]["metadata"]["responses"][key] = {"text": "My own prediction."}
        reopened = await api.get_classroom("one", item)
        second = await api.prepare_classroom("two", item, request)
        assert reopened["responses"][key]["text"] == "My own prediction."
        assert second["responses"] == {}
        provider.assert_not_called()
    visible = public_classroom(factory())
    assert "answer" not in visible["scenes"][-1]["question"]


def test_source_evidence_excerpt_must_come_from_actual_supplied_metadata():
    lesson = fraction_classroom()
    brief = lesson.blueprint.scenes[1].model_dump()
    scene = lesson.scenes[1].model_dump()
    supplied = [{"id":"reference", "title":"Equal wholes",
                 "content":"The two strips show equal-sized wholes."}]
    scene["source_uses"] = [{"source_id":"reference","supports":"Compare equal-sized wholes before comparing fractions.",
                             "evidence_purpose":"metadata_evidence","metadata_excerpt":"show equal-sized wholes"}]
    validate_teaching_scene(Scene(**scene),brief,[],supplied)
    scene["source_uses"][0]["metadata_excerpt"] = "The source proves something it did not say."
    with pytest.raises(ValueError, match="occur exactly"):
        validate_teaching_scene(Scene(**scene),brief,[],supplied)
    scene["source_uses"][0].update(evidence_purpose="inspect_source", metadata_excerpt=None)
    validate_teaching_scene(Scene(**scene),brief,[],supplied)



@pytest.mark.parametrize("purpose,targets,title", [
    ("independent_attempt", [], None),
    ("independent_check", ["synthetic"], None),
    ("apply", ["synthetic"], None),
    ("apply", [], "Independent comparison"),
])
def test_new_independent_evidence_rejects_learner_visible_worked_example(purpose, targets, title):
    lesson = fraction_classroom()
    scene = lesson.scenes[1].model_dump()
    brief = {**lesson.blueprint.scenes[1].model_dump(), "purpose": purpose,
             "review_targets": targets, "portfolio_title": title}
    scene["worked_example"] = "1/2 and 2/4 are equivalent; 3/6 and 1/2 are also equivalent."
    # Legacy scene schema remains readable; new authoring cannot accept this.
    loaded = Scene(**scene)
    assert loaded.worked_example
    with pytest.raises(ValueError, match="Independent evidence cannot include"):
        validate_teaching_scene(loaded, brief, [], [])
    for provider in ("openai", "gemini"):
        context = {
            "authoring_revision": CLASSROOM_AUTHORING_REVISION,
            "requested_scene": brief,
            "blueprint": lesson.blueprint.model_dump(),
            "runtime_capabilities": authoring_capabilities(),
            "supplied_resources": [],
        }
        contract = api.authoring_response_format(provider, Scene, context)["json_schema"]["schema"]
        assert contract["properties"]["worked_example"] == {"type": "null"}

@pytest.mark.parametrize("field", ["actions", "steps", "visual"])
def test_independent_fraction_check_rejects_reused_worked_pair_in_visible_fields(field):
    from app.curriculum.classroom_quality import reject_reused_fraction_comparison

    prior = [{"worked_example": "Multiply 1/3 by 2/2 to get the equivalent fraction 2/6."}]
    brief = {"purpose": "independent_check", "objective": "Compare equivalent fractions independently."}
    scene = {"worked_example": None, "learner_task": "Compare the supplied fractions."}
    if field == "actions":
        scene[field] = [{"text": "Shade 2/6 and 1/3; compare the areas."}]
    elif field == "steps":
        scene[field] = ["Draw 2/6 and 1/3."]
    else:
        scene[field] = {"elements": [
            {"type": "fraction_area", "values": [2, 6]},
            {"type": "fraction_area", "values": [1, 3]},
        ]}
    with pytest.raises(ValueError, match="repeats an already solved pair"):
        reject_reused_fraction_comparison(scene, brief, prior)
    # One familiar operand with a new comparison is not the old solved pair.
    reject_reused_fraction_comparison({"steps": ["Compare 1/3 and 3/8."]}, brief, prior)
    reject_reused_fraction_comparison({"steps": ["Compare 2/4 and 4/8."]}, brief, prior)
    reject_reused_fraction_comparison(scene, {**brief, "purpose": "practice"}, prior)
    reject_reused_fraction_comparison(scene, {**brief, "objective": "Inspect source records."}, prior)

def test_new_authoring_invokes_fraction_repeat_guard_before_accepting_scene():
    lesson = fraction_classroom()
    scene = lesson.scenes[1].model_dump()
    scene["worked_example"] = None
    scene["actions"] = [{"role_id": "adeline", "text": "Draw 1/3 and 2/6."}]
    brief = {**lesson.blueprint.scenes[1].model_dump(),
             "purpose": "independent_check", "objective": "Compare equivalent fractions."}
    with pytest.raises(ValueError, match="repeats an already solved pair"):
        validate_teaching_scene(Scene(**scene), brief,
                                [{"worked_example": "1/3 and 2/6 are equivalent."}], [])



@pytest.mark.parametrize("kind,rows", [
    ("concept_map", [["contains", "A", "Explanation"], ["contains", " a ", "Other explanation"]]),
    ("concept_map", [["contains", "A"], ["contains", "B"]]),
    ("annotated_image", [["A", "Observation"], ["B", ""]]),
])
def test_illustrated_elements_reject_ambiguous_or_missing_labels(kind, rows):
    with pytest.raises(ValidationError):
        VisualElement(id="visual", type=kind, text="A clear subject", alt="A useful alternative.",
                      rows=rows, url="https://example.org/plate.png" if kind == "annotated_image" else None)


def test_completed_map_and_image_plate_require_safe_scene_and_provenance():
    from app.curriculum.estuary_classroom import estuary_classroom
    lesson = estuary_classroom()
    scene = next(s for s in lesson.scenes if s.id == next(b.id for b in lesson.blueprint.scenes if b.purpose == "explain"))
    brief = next(b for b in lesson.blueprint.scenes if b.purpose == "explain").model_dump()
    data = scene.model_dump()
    data["actions"] = [{"role_id": "adeline", "text": "Inspect the relationship."}]
    data["source_uses"] = []
    data["visual"] = {"reading": "Inspect the relationship.", "elements": [
        {"id": "map", "type": "concept_map", "text": "Estuary", "alt": "Two water types.",
         "rows": [["contains", "Fresh water", "Flows from rivers."], ["contains", "Salt water", "Arrives from the sea."]]},
    ]}
    validate_teaching_scene(Scene(**data), {**brief, "visual_kind": "concept_map"}, [], [])
    with pytest.raises(ValueError, match="Independent"):
        validate_teaching_scene(Scene(**data), {**brief, "purpose": "independent_check"}, [], [])
    data["visual"]["elements"][0] = {
        "id": "plate", "type": "annotated_image", "text": "Estuarine water", "alt": "A photograph of a river meeting the sea.",
        "url": "https://example.org/estuary.png", "rows": [["River", "Flows toward sea."], ["Sea", "Receives the river."]],
    }
    with pytest.raises(ValueError, match="exact image_url"):
        validate_teaching_scene(Scene(**data), {**brief, "visual_kind": "annotated_image"}, [], [])
