"""The class quality gate must not publish a failed lesson."""
from unittest.mock import AsyncMock

import pytest

from app.curriculum.classroom import Blueprint, Scene
from app.curriculum.classroom_review import (
    ClassroomQualityPending, QualityReview, checked_review, review_and_repair,
)
def basic_blueprint():
    return {
        "title": "Mixtures",
        "understanding": "Ratios compare quantities multiplicatively.",
        "essential_question": "How can we compare mixtures?",
        "demonstration": "Compare and explain two new mixtures.",
        "integrated_tracks": ["CREATION_SCIENCE", "APPLIED_MATHEMATICS"],
        "roster": [
            {"id": "adeline", "name": "Adeline", "role": "teacher",
             "persona": "Warm, knowledgeable mentor."},
            {"id": "peer", "name": "Colleague", "role": "assistant",
             "persona": "Asks for evidence and clarification."},
        ],
        "scenes": [
            {"id": f"s{i}", "title": f"Compare mixture {i}",
             "type": "quiz" if i == 3 else "slide",
             "objective": "Explain the quantities.",
             "brief": "Show a concrete example and explain it."}
            for i in range(4)
        ],
        "next_revisit": "Connect ratios to graphs in another context.",
    }


def basic_scene(i):
    scene = {
        "id": f"s{i}",
        "title": "Compare mixtures",
        "type": "quiz" if i == 3 else "slide",
        "content": "One cup to two cups gives a 1:2 ratio.",
        "actions": [
            {"role_id": "adeline", "text": "What changes when both amounts double?"}
        ],
        "learner_task": "Explain the comparison.",
        "success_criteria": ["Use multiplicative reasoning."],
        "family_roles": {
            "elementary": "Draw amounts.",
            "middle": "Compare ratios.",
            "high_school": "Justify scaling.",
        },
    }
    if i == 3:
        scene["question"] = {
            "prompt": "Which equals 1:2?",
            "choices": [
                {"id": "a", "label": "2:4"},
                {"id": "b", "label": "2:3"},
            ],
            "answer": "a",
            "explanation": "Multiplying both amounts by two preserves the ratio.",
        }
    return scene



def reviewed_blueprint():
    data = basic_blueprint()
    data["class_quality_rubric"] = {
        "purpose": "Evaluate whether this ratio lesson actually explains and tests reasoning.",
        "criteria": [
            {
                "id": id,
                "focus": focus,
                "evidence": "A worked ratio explanation and task where independent work is visible.",
                "emerging": "Only mentions a comparison without an example.",
                "developing": "Shows a ratio without explaining why scaling works.",
                "proficient": "Explains proportional scaling and asks for a new use.",
                "advanced": "Shows a new transfer case and explains the model boundary.",
            }
            for id, focus in [
                ("accuracy", "Explanation uses accurate ratio reasoning"),
                ("practice", "Practice includes observable independent reasoning"),
            ]
        ],
    }
    return Blueprint.model_validate(data)


def review(verdict="pass"):
    return QualityReview.model_validate({
        "findings": [
            {
                "criterion_id": id,
                "scene_id": "s0",
                "verdict": verdict if id == "accuracy" else "pass",
                "observation": "The ratio explanation does not show how scaling works.",
                "revision": "Add an explicit worked 1:2 to 2:4 scaling explanation."
                if verdict == "revise" and id == "accuracy" else None,
            }
            for id in ("accuracy", "practice")
        ]
    })


def test_review_validates_rubric_coverage_and_real_scene_ids():
    bp = reviewed_blueprint()
    assert checked_review(review(), bp) == {}
    failures = checked_review(review("revise"), bp)
    assert failures["s0"][0].startswith("accuracy:")
    bad = review().model_dump()
    bad["findings"][1]["criterion_id"] = "accuracy"
    with pytest.raises(ValueError, match="every class-quality criterion"):
        checked_review(QualityReview.model_validate(bad), bp)
    bad = review().model_dump()
    bad["findings"][0]["scene_id"] = "invented"
    with pytest.raises(ValueError, match="real scene"):
        checked_review(QualityReview.model_validate(bad), bp)


@pytest.mark.asyncio
async def test_revises_a_failed_scene_then_rechecks_before_publication():
    bp = reviewed_blueprint()
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    improved = scenes[0].model_copy(update={"content": "A 1:2 ratio scales to 2:4 by multiplying both quantities by two."})
    generate = AsyncMock(side_effect=[review("revise"), improved, review()])
    persist = AsyncMock()
    seen_contexts = []

    def context(brief, earlier, diagnostic):
        seen_contexts.append(diagnostic)
        return {"requested_scene": brief.model_dump(), "blueprint": bp.model_dump()}

    updated, audit = await review_and_repair(
        bp, scenes, generate=generate, make_scene_context=context,
        on_repair=persist,
        review_context={"supplied_resources": [{"id": "test-source", "title": "Ratios"}]},
    )
    calls = generate.await_args_list
    assert calls[0].args[2]["review_context"]["supplied_resources"][0]["id"] == "test-source"
    assert calls[1].args[2]["scene_being_revised"]["content"] == basic_scene(0)["content"]
    assert "previous_review" not in calls[2].args[2]
    assert calls[2].args[2]["scenes"][0]["content"] == improved.content
    assert updated[0].content == improved.content
    assert len(seen_contexts) == 1
    assert "scaling" in seen_contexts[0]
    policy = calls[0].args[0]
    assert "diagnostic BEFORE" in policy
    assert "do not require" in policy and "peer collaboration" in policy
    assert "without concrete evidence" in policy
    assert "class as a whole" in policy
    assert "mastery_rubric" in calls[0].args[2]
    assert "teaching_design" in calls[0].args[2]
    assert "uncoached" in calls[1].args[0] and "unassisted" in calls[1].args[0]
    assert generate.await_count == 3
    persist.assert_awaited_once()
    assert audit["findings"][0]["verdict"] == "pass"


@pytest.mark.asyncio
async def test_unresolved_quality_gaps_fail_closed():
    bp = reviewed_blueprint()
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    generate = AsyncMock(side_effect=[
        review("revise"), scenes[0], review("revise"), scenes[0], review("revise"),
    ])
    with pytest.raises(ClassroomQualityPending, match="instructional gaps"):
        await review_and_repair(
            bp, scenes, generate=generate,
            make_scene_context=lambda brief, previous, text: {
                "requested_scene": brief.model_dump(),
                "blueprint": bp.model_dump(),
            },
            on_repair=AsyncMock(),
        )

    assert generate.await_count == 5


def test_review_routing_rejects_pre_submission_coaching_and_optional_repairs():
    from app.curriculum.classroom_review import validate_review_decisions

    plan = [
        {"id": "s0", "purpose": "explain", "type": "slide"},
        {"id": "s1", "purpose": "practice", "type": "pbl"},
        {"id": "s2", "purpose": "independent_check", "type": "pbl"},
    ]
    data = review("revise").model_dump()
    data["findings"][0].update(
        scene_id="s2", gap_type="practice_feedback",
        required_gap="Practice must support comparison reasoning before independent evidence.",
        repair_fields=["learner_task"],
    )
    with pytest.raises(ValueError, match="belongs in practice"):
        validate_review_decisions(QualityReview.model_validate(data), plan)
    data["findings"][0]["scene_id"] = "s1"
    validate_review_decisions(QualityReview.model_validate(data), plan)
    data["findings"][0]["repair_fields"] = ["question"]
    with pytest.raises(ValueError, match="supported by the named scene"):
        validate_review_decisions(QualityReview.model_validate(data), plan)
    data["findings"][0]["repair_fields"] = []
    with pytest.raises(ValueError, match="specific required_gap"):
        validate_review_decisions(QualityReview.model_validate(data), plan)


def test_noop_repairs_cannot_be_counted_as_material_changes():
    from app.curriculum.classroom_review import validate_repair_changes

    old = {"content": "Compare the samples.", "learner_task": "Write a comparison."}
    with pytest.raises(ValueError, match="learner_task"):
        validate_repair_changes(old, {**old, "content": "Compare two equal volumes."}, ["learner_task"])
    with pytest.raises(ValueError, match="learner_task"):
        validate_repair_changes(old, {**old, "learner_task": "Write a   comparison."}, ["learner_task"])
    validate_repair_changes(old, {**old, "learner_task": "Compare masses at the same volume."}, ["learner_task"])


@pytest.mark.asyncio
async def test_repair_loop_rejects_unchanged_target_field_before_saving():
    bp = reviewed_blueprint()
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    rejected = review("revise").model_dump()
    rejected["findings"][0].update(
        gap_type="concept_explanation", required_gap="Explain why a ratio scales proportionally.",
        repair_fields=["content"],
    )
    wrong_field = scenes[0].model_copy(update={"learner_task": "Write a more detailed comparison."})
    generate = AsyncMock(side_effect=[QualityReview.model_validate(rejected), wrong_field])
    persist = AsyncMock()
    with pytest.raises(ValueError, match="materially change required field"):
        await review_and_repair(
            bp, scenes, generate=generate,
            make_scene_context=lambda brief, previous, text: {
                "requested_scene": brief.model_dump(), "blueprint": bp.model_dump(),
            },
            on_repair=persist,
        )
    persist.assert_not_awaited()
    assert generate.await_args_list[1].args[2]["quality_repair_fields"] == ["content"]


def test_review_can_cite_actual_interaction_without_revealing_solver_keys():
    from app.curriculum.classroom_review import scene_evidence_text

    graph = {"interaction": {"kind": "graph_compare", "series_a_label": "Surface sample",
                             "series_b_label": "Near-bed sample", "series_a": [2, 4], "series_b": [20, 30],
                             "prediction_prompt": "Predict the larger salinity.",
                             "observation_prompt": "Compare a paired sample."}}
    assert "Near-bed sample" in scene_evidence_text(graph)
    matching = {"interaction": {"kind": "matching", "pairs": [
        {"prompt": "Name this observation.", "match_id": "hidden-solution", "reason": "hidden explanation"}],
        "choices": [{"label": "Evidence from equal volumes"}]}}
    visible = scene_evidence_text(matching)
    assert "Name this observation." in visible and "Evidence from equal volumes" in visible
    assert not any("hidden" in passage for passage in visible)


@pytest.mark.asyncio
async def test_truth_first_comparison_gate_overrides_model_pass_without_changing_old_work():
    from app.curriculum.classroom import SourceUse
    from app.curriculum.truth_policy import TRUTH_POLICY_REVISION
    from tests.instructional_source_fixture import cherokee_source_context

    bp = reviewed_blueprint()
    bp.scenes[1] = bp.scenes[1].model_copy(update={"purpose": "practice"})
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    original = [scene.model_dump() for scene in scenes]
    repaired = scenes[1].model_copy(update={
        "learner_task": "Open both original records, compare commitments and claims, and distinguish evidence from inference.",
        "source_uses": [
            SourceUse(source_id="history:cherokee-laws-1828", supports="Inspect Cherokee property rights."),
            SourceUse(source_id="history:holston-treaty-1791", supports="Inspect written treaty obligations."),
        ],
    })
    generate = AsyncMock(side_effect=[review(), repaired, review()])
    persist = AsyncMock()
    updated, _ = await review_and_repair(
        bp, scenes, generate=generate,
        make_scene_context=lambda brief, earlier, diagnostic: {
            "requested_scene": brief.model_dump(), "quality_review_feedback": diagnostic,
        },
        on_repair=persist,
        review_context={"truth_policy_revision": TRUTH_POLICY_REVISION,
                        "request": {"topic": "Cherokee land ownership", "track": "TRUTH_HISTORY"},
                        "supplied_resources": cherokee_source_context()},
    )
    assert updated[1].source_uses == repaired.source_uses
    assert updated[0].model_dump() == original[0]
    assert updated[2].model_dump() == original[2]
    assert updated[3].model_dump() == original[3]
    assert set(generate.await_args_list[1].args[2]["quality_repair_fields"]) == {"learner_task", "source_uses"}
    persist.assert_awaited_once()


@pytest.mark.asyncio
async def test_truth_first_missing_comparison_withholds_publication():
    from app.curriculum.truth_policy import TRUTH_POLICY_REVISION
    from tests.instructional_source_fixture import cherokee_source_context
    bp = reviewed_blueprint()
    bp.scenes[1] = bp.scenes[1].model_copy(update={"purpose": "practice"})
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    persist = AsyncMock()
    with pytest.raises(ClassroomQualityPending):
        await review_and_repair(
            bp, scenes, generate=AsyncMock(return_value=review()),
            make_scene_context=lambda *_: {}, on_repair=persist, max_passes=1,
            review_context={"truth_policy_revision": TRUTH_POLICY_REVISION,
                            "request": {"topic": "Cherokee land ownership", "track": "TRUTH_HISTORY"},
                            "supplied_resources": cherokee_source_context()},
        )
    persist.assert_not_awaited()



def comparison_records():
    from app.curriculum.classroom import SourceUse
    return [
        SourceUse(source_id="history:cherokee-laws-1828", supports="Inspect Cherokee land laws."),
        SourceUse(source_id="history:holston-treaty-1791", supports="Inspect treaty obligations."),
    ]


def comparison_context(sources):
    from app.curriculum.truth_policy import TRUTH_POLICY_REVISION
    return {
        "truth_policy_revision": TRUTH_POLICY_REVISION,
        "request": {"topic": "Cherokee land ownership", "track": "TRUTH_HISTORY"},
        "supplied_resources": sources,
    }


@pytest.mark.parametrize("unavailable", [
    {"availability": "SEARCH_LINK"},
    {"resource_type": "ARTICLE"},
    {"source_claim_boundary": ""},
    {"evidence_scope": "illustrative_example"},
    {"url": "http://example.test/treaty"},
])
@pytest.mark.asyncio
async def test_known_participant_ids_without_reviewed_records_never_publish(unavailable):
    from tests.instructional_source_fixture import cherokee_source_context
    bp = reviewed_blueprint()
    bp.scenes[1] = bp.scenes[1].model_copy(update={"purpose": "practice"})
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    scenes[1] = scenes[1].model_copy(update={"source_uses": comparison_records()})
    # Even a pass and both selected IDs are insufficient if the two required
    # perspectives are not backed by verified, bounded original-record links.
    sources = [{**source, **unavailable} if source["id"] in {
        "history:holston-treaty-1791", "history:jackson-removal-message-1830"
    } else source for source in cherokee_source_context()]
    generate = AsyncMock(return_value=review())
    persist = AsyncMock()
    with pytest.raises(ClassroomQualityPending, match="records are unavailable"):
        await review_and_repair(
            bp, scenes, generate=generate, make_scene_context=lambda *_: {},
            on_repair=persist, max_passes=1, review_context=comparison_context(sources),
        )
    # Missing primary records are not a prose repair. Avoid provider usage.
    generate.assert_not_awaited()
    persist.assert_not_awaited()


@pytest.mark.asyncio
async def test_participant_links_only_in_explanation_are_not_practice_evidence():
    from tests.instructional_source_fixture import cherokee_source_context
    bp = reviewed_blueprint()
    bp.scenes[1] = bp.scenes[1].model_copy(update={"purpose": "practice"})
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    scenes[0] = scenes[0].model_copy(update={"source_uses": comparison_records()})
    with pytest.raises(ClassroomQualityPending, match="instructional gaps"):
        await review_and_repair(
            bp, scenes, generate=AsyncMock(return_value=review()),
            make_scene_context=lambda *_: {}, on_repair=AsyncMock(), max_passes=1,
            review_context=comparison_context(cherokee_source_context()),
        )


@pytest.mark.parametrize("mode", ["unsupplied", "unreviewed", "metadata_only"])
@pytest.mark.asyncio
async def test_comparison_requires_actual_inspection_of_both_eligible_records(mode):
    from tests.instructional_source_fixture import cherokee_source_context
    bp = reviewed_blueprint()
    bp.scenes[1] = bp.scenes[1].model_copy(update={"purpose": "practice"})
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    sources = cherokee_source_context()
    uses = comparison_records()
    if mode in {"unsupplied", "unreviewed"}:
        # A valid Holston treaty remains available, but the learner's task
        # attaches a different known participant record which cannot qualify.
        uses[1] = uses[1].model_copy(update={"source_id": "history:jackson-removal-message-1830"})
        if mode == "unsupplied":
            sources = [source for source in sources if source["id"] != uses[1].source_id]
        else:
            sources = [{**source, "availability": "SEARCH_LINK"} if source["id"] == uses[1].source_id
                       else source for source in sources]
    else:
        uses[1] = uses[1].model_copy(update={"evidence_purpose": "metadata_evidence",
                                              "metadata_excerpt": "Treaty text specifies territorial limits"})
    scenes[1] = scenes[1].model_copy(update={"source_uses": uses})
    with pytest.raises(ClassroomQualityPending, match="instructional gaps"):
        await review_and_repair(
            bp, scenes, generate=AsyncMock(return_value=review()),
            make_scene_context=lambda *_: {}, on_repair=AsyncMock(), max_passes=1,
            review_context=comparison_context(sources),
        )


@pytest.mark.asyncio
async def test_old_saved_review_without_truth_revision_does_not_retroactively_require_sources():
    bp = reviewed_blueprint()
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(4)]
    before = [scene.model_dump() for scene in scenes]
    persist = AsyncMock()
    updated, _ = await review_and_repair(
        bp, scenes, generate=AsyncMock(return_value=review()),
        make_scene_context=lambda *_: {}, on_repair=persist, max_passes=1,
        review_context={"request": {"topic": "Cherokee land ownership", "track": "TRUTH_HISTORY"}},
    )
    assert [scene.model_dump() for scene in updated] == before
    persist.assert_not_awaited()


def independent_fraction_draft(scene_id="s3"):
    # Synthetic negative control mirroring the inspected provider artifact:
    # the task requests two comparisons, but its sole rendered fraction is
    # 1/1; other apparent examples are in ignored renderer fields.
    return {
        **basic_scene(3),
        "id": scene_id,
        "type": "pbl",
        "content": "Solve fresh problems using the given fraction representations.",
        "learner_task": "Identify two equivalent pairs from the given representations and justify each.",
        "question": None,
        "steps": ["Identify the two equivalent pairs from the given representations.", "Explain each comparison."],
        "actions": [
            {"role_id": "adeline", "text": "Use the representation to reason about the pairs.",
             "kind": "annotate", "target_id": "fraction_area_model", "note": "These fractions are already equivalent."}
        ],
        "visual": {
            "reading": "Using fraction area models will help you reason about these pairs.",
            "elements": [{
                "id": "fraction_area_model", "type": "fraction_area",
                "text": "Fraction area model", "alt": "Visual representation of equivalent fractions.",
                "values": [1, 1], "labels": ["1/2", "2/4"],
                "headers": ["Pre-matched first fraction", "Pre-matched second fraction"],
                "rows": [["1/2", "2/4"], ["1/3", "2/6"]],
            }],
        },
    }


def test_independent_review_cites_actual_visual_caption_and_annotation_not_ignored_data():
    from app.curriculum.classroom_review import scene_evidence_catalog, scene_evidence_text
    draft = independent_fraction_draft()
    visible = scene_evidence_text(draft)
    catalog = scene_evidence_catalog([draft])
    assert "Fraction area model" in visible
    assert "Using fraction area models will help you reason about these pairs." in visible
    assert "These fractions are already equivalent." in visible
    assert "Pre-matched first fraction" not in visible
    assert "1/2" not in visible and "2/6" not in visible
    assert not any("Pre-matched" in entry["text"] for entry in catalog)
    # Actual table cells and headers, unlike unused fraction_area fields, are
    # legitimate learner-facing text. Open-ended physical/source tasks need
    # not contain a table or numbers.
    draft["visual"]["elements"][0].update(type="table", text="Given data table")
    visible = scene_evidence_text(draft)
    assert "Pre-matched first fraction" in visible and "2/6" in visible


def test_independent_scene_delivery_instructions_require_real_inputs_and_fresh_work():
    from app.curriculum.classroom_authoring_contract import scene_delivery_rules
    for purpose in ("independent_attempt", "independent_check", "apply"):
        rules = scene_delivery_rules({"requested_scene": {
            "id": "transfer", "type": "pbl", "purpose": purpose,
            "review_targets": ["target-id"],
        }})
        assert "concrete fresh task now" in rules
        assert "accessible supplied source" in rules
        assert "pre-matched results" in rules and "alt text" in rules
        assert "equal-sized wholes" in rules and "unequal whole sizes" in rules
    practice = scene_delivery_rules({"requested_scene": {"id": "practice", "purpose": "practice", "type": "pbl"}})
    assert "concrete fresh task now" not in practice  # Supported practice can still teach and coach.
    assert "equal-sized wholes" in practice  # Conceptual accuracy applies throughout.


@pytest.mark.asyncio
async def test_unusable_independent_fraction_task_can_be_rejected_with_actual_evidence():
    import json
    from app.curriculum.classroom_review import (
        POLICY, resolve_quality_review, scene_evidence_catalog, validate_review_decisions,
    )

    bp = reviewed_blueprint()
    bp.scenes[3] = bp.scenes[3].model_copy(update={"type": "pbl", "purpose": "independent_check"})
    scenes = [Scene.model_validate(basic_scene(i)) for i in range(3)]
    scenes.append(Scene.model_validate(independent_fraction_draft()))
    payloads = [scene.model_dump() for scene in scenes]
    catalog = scene_evidence_catalog(payloads)
    task = next(entry for entry in catalog if entry["text"] == scenes[3].learner_task)
    explanation = next(entry for entry in catalog if entry["scene_id"] == "s0")
    findings = {"findings": [
        {"criterion_id": "accuracy", "scene_id": "s0", "verdict": "pass",
         "observation": "The first scene describes proportional reasoning.", "scene_evidence_ref": explanation["ref"],
         "revision": None, "required_gap": None, "gap_type": None, "repair_fields": []},
        {"criterion_id": "practice", "scene_id": "s3", "verdict": "revise",
         "observation": "The task requests two given fraction comparisons, but its only rendered model is one whole; the data are missing.",
         "scene_evidence_ref": task["ref"],
         "revision": "Supply an unsolved fresh pair-comparison case with explicit equal-sized wholes, and remove annotations that state the conclusion.",
         "required_gap": "Provide visible concrete independent comparisons without pre-matched answers.",
         "gap_type": "independent_evidence", "repair_fields": ["learner_task", "visual", "actions"]},
    ]}
    judgment = resolve_quality_review(json.dumps(findings), payloads)
    validate_review_decisions(judgment, [brief.model_dump() for brief in bp.scenes])
    assert judgment.findings[1].scene_quote == scenes[3].learner_task
    assert checked_review(judgment, bp)["s3"]
    assert "fresh transfer case" in POLICY and "actual rendered problem inputs" in POLICY
    assert "equal-sized wholes" in POLICY and "answer leakage" in POLICY

    # A reviewer rejection leaves the lesson pending, rather than publishing
    # a structural pass. The review is mocked: this test does not certify
    # model reasoning or claim the policy automatically detects every defect.
    generate, persist = AsyncMock(return_value=judgment), AsyncMock()
    with pytest.raises(ClassroomQualityPending):
        await review_and_repair(
            bp, scenes, generate=generate,
            make_scene_context=lambda *args: {},
            on_repair=persist, max_passes=1,
        )
    persist.assert_not_awaited()
    generate.assert_awaited_once()

