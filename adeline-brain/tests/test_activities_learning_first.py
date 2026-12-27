"""Everyday learning can suggest concepts without awarding credit."""

from app.api.activities import (
    ActivityReportRequest,
    ActivityReportResponse,
    _map_activity_locally,
)


def test_activity_time_is_optional():
    report = ActivityReportRequest(
        student_id="student-1",
        grade_level="8",
        description="I baked bread and watched the dough rise.",
    )

    assert report.time_minutes is None


def test_activity_receipt_defaults_to_unreviewed():
    receipt = ActivityReportResponse(
        activity_id="activity-example", course_title="Fermentation",
        activity_description="I baked bread and observed the dough.", credit_hours=0,
        credited_tracks=[], sealed=False, adeline_note="Saved for review.",
    )
    assert receipt.standards_mastered == []
    assert not receipt.sealed
    assert receipt.credit_hours == 0


def test_bread_maps_without_an_llm_or_duration():
    mapped = _map_activity_locally("I baked bread and watched the dough rise.")

    assert mapped is not None
    assert mapped["categories"][0] == "baking"
    assert mapped["course_title"] == "Applied Chemistry: Bread Fermentation"
    assert mapped["primary_track"] == "CREATION_SCIENCE"
    assert "fermentation" in mapped["activity_description"].lower()


def test_finished_experiment_maps_to_lab_science():
    mapped = _map_activity_locally(
        "We finished the yeast balloon experiment. The balloon stood up in 12 minutes because yeast made CO2."
    )

    assert mapped is not None
    assert mapped["primary_track"] == "CREATION_SCIENCE"
    assert "Laboratory Science" in mapped["course_title"]


def test_unknown_activity_has_safe_reflection_fallback():
    mapped = _map_activity_locally("I completed something meaningful.", allow_generic=True)

    assert mapped is not None
    assert mapped["course_title"] == "Independent Study"
    assert mapped["primary_track"] == "DISCIPLESHIP"


def test_activity_date_is_parsed_for_asyncpg_instead_of_left_as_string():
    report = ActivityReportRequest(
        student_id="student-1",
        grade_level="8",
        description="I baked bread and watched the dough rise.",
        activity_date="2026-08-18",
    )

    assert report.activity_date is not None
    assert report.activity_date.isoformat() == "2026-08-18"
