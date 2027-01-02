"""Direct route integration with disposable evidence; no real DB or provider."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException, Response

from app.api import classrooms, unit_maps
from app.curriculum.classroom import CLASSROOM_VERSION
from app.services import weekly_planning


@pytest.mark.asyncio
async def test_hold_refuses_active_instruction_and_writes_but_keeps_saved_work(monkeypatch):
    monkeypatch.setenv("CURRICULUM_TEACHING_HOLD", "true")
    draft = {"scene-local": {"practice": {"text": "synthetic learner draft"}}}
    record = {
        "metadata": {
            "format_version": CLASSROOM_VERSION,
            "phase": "ready",
            "private_drafts": draft,
        }
    }
    history_row = {
        "id": "disposable-attempt",
        "content": {"scene_id": "scene-local", "text": "synthetic prior attempt"},
        "createdAt": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "planItemId": f"{CLASSROOM_VERSION}:old-item",
        "title": "Historical work",
        "status": "saved",
        "review": {},
    }
    conn = AsyncMock()
    conn.fetch.return_value = [history_row]
    with (
        patch.object(classrooms.student_experience_store, "get", AsyncMock(return_value=record)) as get,
        patch.object(classrooms, "get_db_conn", AsyncMock(return_value=conn)) as db,
    ):
        for endpoint, args in (
            (classrooms.get_classroom, ("student", "old-item")),
            (classrooms.prepare_classroom, ("student", "old-item", None)),
            (classrooms.save_classroom_draft, ("student", "old-item", None, Response())),
            (classrooms.save_classroom_position, ("student", "old-item", None, Response())),
            (classrooms.save_response, ("student", "old-item", None)),
            (classrooms.converse, ("student", "old-item", None)),
            (classrooms.scene_materials, ("student", "old-item", None)),
            (classrooms.assess_response, ("student", "old-item", None)),
        ):
            with pytest.raises(HTTPException) as held:
                await endpoint(*args)
            assert held.value.status_code == 423
        assert await classrooms.list_classrooms("student") == []
        await classrooms.build_document("student", "old-item")
        get.assert_not_awaited()
        db.assert_not_awaited()
        assert await classrooms.get_classroom_drafts("student", "old-item", Response()) == draft
        history = await classrooms.list_saved_classroom_work("student")
        assert history[0]["text"] == "synthetic prior attempt"
        assert history[0]["id"] == "disposable-attempt"
        assert history[0]["item_id"] == "old-item"
        conn.execute.assert_not_awaited()
        assert conn.close.await_count == 1


@pytest.mark.asyncio
async def test_hold_blocks_family_content_before_any_provider_or_db(monkeypatch):
    monkeypatch.setenv("CURRICULUM_TEACHING_HOLD", "true")
    with (
        patch.object(unit_maps, "generate_json", AsyncMock()) as provider,
        patch.object(unit_maps, "database") as db,
    ):
        for endpoint, args in (
            (unit_maps.outline, (None,)),
            (unit_maps.guide, (None,)),
            (unit_maps.read, ("map",)),
            (unit_maps.save, ("map", None)),
            (unit_maps.assign, ("map", "part", None)),
            (unit_maps.assign_journey, ("map", None)),
            (unit_maps.adapt, (None,)),
            (unit_maps.next_lesson, (None,)),
            (unit_maps.weekly_prepare, (None,)),
            (weekly_planning.prepare, ("parent", None)),
        ):
            with pytest.raises(HTTPException) as held:
                await endpoint(*args)
            assert held.value.status_code == 423
        await weekly_planning.scheduled_weekly_packs()
        provider.assert_not_awaited()
        db.assert_not_called()


@pytest.mark.asyncio
async def test_cached_today_teaching_is_masked_without_changing_the_plan(monkeypatch):
    from app.api import learning_plan
    from app.schemas.learning_plan import LearningPlanResponse, LessonSuggestion

    monkeypatch.setenv("CURRICULUM_TEACHING_HOLD", "true")
    suggestion = LessonSuggestion.model_construct(
        id="target", title="Planned objective", canonical_ready=True
    )
    old_material = {"assignment": "synthetic retired instruction"}
    plan = LearningPlanResponse.model_construct(
        suggestions=[suggestion],
        individual_skills=[suggestion],
        family_investigations=[suggestion],
        family_investigation=suggestion,
        individual_lessons=[old_material],
        total_credits_earned=2.5,
    )
    with patch.object(learning_plan, "_family_investigation_suggestions", AsyncMock()) as refresh:
        projected = await learning_plan._attach_individual_lessons(plan, refresh_family=True)
    assert projected.individual_lessons == []
    assert projected.suggestions[0].id == "target"
    assert not projected.suggestions[0].canonical_ready
    assert not projected.family_investigation.canonical_ready
    assert projected.total_credits_earned == 2.5
    assert plan.individual_lessons == [old_material]
    assert plan.suggestions[0].canonical_ready
    refresh.assert_not_awaited()
