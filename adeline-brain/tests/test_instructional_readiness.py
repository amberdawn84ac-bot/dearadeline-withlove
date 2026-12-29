"""Readiness is a planning input, never a source of credit or a mastery update."""
import pytest
from pydantic import ValidationError

from app.api.classrooms import ClassroomRequest, classroom_slug
from app.api.unit_maps import Part, Unit
from app.schemas.api_models import Track
from app.services.instructional_readiness import (
    MAX_FOUNDATIONS, TRACK_STRATEGIES, make_readiness_packet, teaching_action, unmapped_context,
)


def test_every_existing_track_has_a_distinct_instructional_strategy():
    assert set(TRACK_STRATEGIES) == {t.value for t in Track}
    assert len(set(TRACK_STRATEGIES.values())) == 10
    for t in Track:
        context = unmapped_context(t.value)
        assert context["scope"] == "unmapped"
        assert context["targets"] == []


def test_readiness_plan_distinguishes_unknown_reteach_retrieval_and_transfer():
    assert teaching_action("unknown") == "diagnose_then_teach"
    assert teaching_action("developing") == "reteach"
    assert teaching_action("developing", foundation=True) == "reinforce"
    assert teaching_action("demonstrated") == "transfer"
    assert teaching_action("demonstrated", True) == "retrieve"
    assert teaching_action("secure", foundation=True) == "retrieve"


def test_bounded_graph_reports_unresolved_targets_truncation_and_cycles():
    rows = [dict(id=str(i), title=str(i), depth=16-i, status="unknown", due=False,
                 depth_limited=i == 0, cycle=False) for i in range(16)]
    rows.append(dict(id="cycle", title="Cycle", depth=2, status="unknown", due=False, depth_limited=False, cycle=True))
    packet = make_readiness_packet(["cycle", "missing"], rows)
    assert packet["graph_incomplete"]
    assert packet["unresolved_targets"] == ["missing"]
    assert packet["additional_foundations"] == 16-MAX_FOUNDATIONS
    assert [row["id"] for row in packet["foundations"]] == [str(i) for i in range(MAX_FOUNDATIONS)]


def test_personalized_canonical_changes_with_readiness_and_never_crosses_learners():
    request = ClassroomRequest(topic="Ratios", track=Track.APPLIED_MATHEMATICS, level="6", targets=["ratio-1"])
    initial = {"targets": [{"id": "ratio-1", "status": "unknown"}]}
    improved = {"targets": [{"id": "ratio-1", "status": "demonstrated"}]}
    assert classroom_slug(request, "a", initial) != classroom_slug(request, "b", initial)
    assert classroom_slug(request, "a", initial) != classroom_slug(request, "a", improved)
    assert classroom_slug(request, "a", initial) == classroom_slug(request, "a", initial)


def unit(parts):
    return Unit(
        request=ClassroomRequest(topic="Ratios", track=Track.APPLIED_MATHEMATICS),
        parts=parts, depth="Comprehensive", options=[], revision=0,
    )


def part(key, **kw):
    return Part(key=key, selected=True, section="Ratios", title=f"Part {key}",
                question="How do these quantities compare?", **kw)


def test_unit_dependencies_reject_invalid_cycles_but_allow_display_reordering():
    assert len(unit([part("b", needs_keys=["a"]), part("a")]).parts) == 2
    for parts in (
        [part("a", needs_keys=["a"])],
        [part("a", needs_keys=["b"]), part("b", needs_keys=["a"])],
        [part("a", parent="a")],
        [part("a", parent="b"), part("b", parent="a")],
        [part("a", parent="missing")],
    ):
        with pytest.raises(ValidationError):
            unit(parts)


@pytest.mark.asyncio
async def test_new_targeted_classroom_plans_with_server_context_and_persists_snapshot():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from app.api import classrooms as api
    from app.curriculum.classroom import Blueprint
    from tests.test_classroom_authoring_contract import valid_plan

    conn = AsyncMock()
    request = ClassroomRequest(topic="Estuaries", track=Track.CREATION_SCIENCE,
                               level="6", targets=["actual-skill"])
    context = {**unmapped_context(request.track.value), "scope": "targeted",
               "targets": [{"id": "actual-skill", "title": "Explain density",
                            "status": "developing", "action": "reteach"}]}
    targets = [{"id": "actual-skill", "title": "Explain density", "description": "Explain density."}]
    def row(_student, _item, **data):
        return {"id": "experience", "title": data["title"], "metadata": data["metadata"]}

    planned = valid_plan()
    next(b for b in planned["scenes"] if b["purpose"] in {"independent_check","apply"} and b["type"] == "pbl")["review_targets"] = ["actual-skill"]
    with (
        patch("app.services.rate_limit.enforce_rate_limit", AsyncMock()),
        patch.object(api, "get_db_conn", AsyncMock(return_value=conn)),
        patch.object(api, "lesson_context", AsyncMock(return_value=(targets, context))) as resolve,
        patch.object(api.student_experience_store, "get", AsyncMock(return_value=None)),
        patch.object(api.student_experience_store, "claim", AsyncMock(return_value=SimpleNamespace(claimed=True))) as claim,
        patch.object(api.student_experience_store, "save_ready", side_effect=row) as save,
        patch.object(api.canonical_store, "get", AsyncMock(return_value=None)),
        patch.object(api.canonical_store, "save", AsyncMock()),
        patch("app.services.resource_router.resource_router.search", AsyncMock(return_value={})),
        patch.object(api, "generate_json", AsyncMock(return_value=Blueprint.model_validate(planned))) as author,
    ):
        first = await api.prepare_classroom("child", "new-a", request)
        second = await api.prepare_classroom("sibling", "new-a", request)
    assert resolve.await_args_list[0].args[1] == "child"
    assert resolve.await_args_list[1].args[1] == "sibling"
    assert author.await_args_list[0].args[2]["instructional_context"] == context
    assert first["instructional_context"] == second["instructional_context"] == context
    assert save.await_args.kwargs["metadata"]["instructional_context"] == context
    assert claim.await_args_list[0].args[2] != claim.await_args_list[1].args[2]
