from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api import unit_maps as maps
from app.curriculum.energy_week import build_energy_week
from app.services import weekly_planning as weekly


def test_week_uses_sunday_in_central_time():
    assert weekly.week_start(datetime(2027, 1, 3, 5, 59, tzinfo=timezone.utc)) == "2026-12-27"
    assert weekly.week_start(datetime(2027, 1, 3, 6, 0, tzinfo=timezone.utc)) == "2027-01-03"
    assert weekly.pack_id("a", "2027-01-03", "x") != weekly.pack_id("b", "2027-01-03", "x")
    assert weekly.pack_id("a", "2027-01-03", "x") != weekly.pack_id("a", "2027-01-03", "y")


def test_reference_week_contains_teaching_and_independent_keys():
    grades = ["5", "7", "8", "10"]
    pack = build_energy_week(grades)
    weekly.validate_week(pack, grades)
    assert len(pack.days) == 4
    assert all(d.guide.reading and d.guide.materials and len(d.guide.teacher_key) == 4 for d in pack.days)
    assert "0.67°C/min" in pack.days[1].guide.teacher_key[-1]
    assert "actual" in pack.days[1].guide.lanes[-1].task
    pack.days[0].guide.lanes.pop()
    with pytest.raises(ValueError):
        weekly.validate_week(pack, grades)


@pytest.mark.asyncio
async def test_weekly_context_denies_student_before_any_household_read(monkeypatch):
    class Conn:
        async def fetchval(self, sql, *args):
            assert 'SELECT role' in sql
            return "STUDENT"
    @asynccontextmanager
    async def database():
        yield Conn()
    monkeypatch.setattr(maps, "database", database)
    with pytest.raises(HTTPException) as denied:
        await weekly.context("learner")
    assert denied.value.status_code == 403


@pytest.mark.asyncio
async def test_reference_preparation_is_idempotent_and_never_calls_provider(monkeypatch):
    snapshot = {"week": "2027-01-03", "source": None, "stamp": "fingerprint",
                "students": [{"grade": "6", "interests": [], "next": [], "courses": [],
                    "records_available": True, "credit_gaps": [], "saved_priorities": [], "plan_date": None}]}
    monkeypatch.setattr(weekly, "context", AsyncMock(return_value=snapshot))
    provider = AsyncMock(side_effect=AssertionError("Reference pack must not call AI"))
    monkeypatch.setattr(maps, "generate_json", provider)
    records = {}
    class Conn:
        async def fetchrow(self, sql, owner, item):
            return records.get((owner, item))
        async def fetchval(self, sql, owner, item, data):
            assert "INSERT INTO family_unit_maps" in sql
            records[(owner, item)] = {"data": data, "rev": 1}
            return 1
    @asynccontextmanager
    async def database():
        yield Conn()
    monkeypatch.setattr(maps, "database", database)
    request = maps.WeekRequest(direction="Energy, heat & survival")
    first = await weekly.prepare("parent", request)
    repeat = await weekly.prepare("parent", request)
    assert repeat["item"] == first["item"]
    assert len(records) == 1
    assert first["unit"]["weekly"]["parent_choice"]
    assert len(first["unit"]["parts"]) == 4
    assert first["unit"]["parts"][1]["needs_keys"] == [first["unit"]["parts"][0]["key"]]
    revised = await weekly.prepare("parent", request.model_copy(update={"revise": True}))
    assert revised["item"] != first["item"] and len(records) == 2
    provider.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_active_unit_does_not_invent_sequence(monkeypatch):
    monkeypatch.setattr(weekly, "context", AsyncMock(return_value={"source": None}))
    with pytest.raises(HTTPException) as error:
        await weekly.prepare("parent", maps.WeekRequest())
    assert error.value.status_code == 409


def test_source_records_are_server_bound_not_model_authored():
    day = build_energy_week(["6"]).days[0]
    original = {"id": "verified", "title": "Archive record", "url": "https://example.org/record",
                "description": "Catalog metadata", "primary": True}
    day.guide.source_ids = ["verified"]
    day.guide.sources = [maps.GuideSource(id="fake", title="Invented", url="https://example.org/fake")]
    weekly.bind_sources(day.guide, {"verified": original}, require_primary=True)
    assert [s.id for s in day.guide.sources] == ["verified"]
    day.guide.source_ids = ["invented"]
    with pytest.raises(HTTPException):
        weekly.bind_sources(day.guide, {"verified": original})



@pytest.mark.asyncio
async def test_family_source_projection_preserves_reviewed_archive_boundary(monkeypatch):
    from app.curriculum.truth_policy import participant_comparison, reviewed_archive_primary_ids
    from app.services.resource_router import resource_router
    from tests.instructional_source_fixture import cherokee_records

    records = cherokee_records()
    monkeypatch.setattr(resource_router, "search", AsyncMock(return_value={"resources": records}))
    sources = await weekly.teaching_sources("Cherokee land ownership", "TRUTH_HISTORY", ["6"])
    assert participant_comparison(reviewed_archive_primary_ids(sources.values()))
    for source in sources.values():
        assert source["evidence_scope"] == "link_metadata"
        assert source["source_claim_boundary"]
        assert source["resource_type"] == "PRIMARY_SOURCE"
        assert source["availability"] == "VERIFIED_ARCHIVE_ITEM"


@pytest.mark.asyncio
async def test_focus_and_week_refuse_unreviewed_known_participant_pair_before_provider(monkeypatch):
    from tests.instructional_source_fixture import cherokee_source_context

    sources = {source["id"]: source for source in cherokee_source_context()}
    # The IDs have been reviewed elsewhere, but this supplied packet contains
    # only catalog search results for the other side of the dispute.
    sources = {identity: ({**source, "source_claim_boundary": None}
                          if identity != "history:cherokee-laws-1828" else source)
               for identity, source in sources.items()}
    monkeypatch.setattr(weekly, "teaching_sources", AsyncMock(return_value=sources))
    provider = AsyncMock(side_effect=AssertionError("Missing records are not a prose repair."))
    monkeypatch.setattr(maps, "generate_json", provider)
    monkeypatch.setattr(maps, "enforce_rate_limit", AsyncMock())
    focus = maps.GuideRequest(
        subject=maps.ClassroomRequest(topic="Cherokee land ownership", track="TRUTH_HISTORY"),
        focus=maps.Node(section="History", title="Land ownership", question="What did the treaties establish?"),
        grades=["6"], depth="foundation", options=[],
    )
    with pytest.raises(HTTPException) as denied:
        await maps.guide(focus, uid="synthetic-parent")
    assert denied.value.status_code == 503

    snapshot = {"week": "2027-01-03", "source": None, "stamp": "fingerprint",
                "students": [{"grade": "6", "interests": [], "next": [], "courses": [],
                    "records_available": True, "credit_gaps": [], "saved_priorities": [], "plan_date": None}]}
    monkeypatch.setattr(weekly, "context", AsyncMock(return_value=snapshot))

    class Conn:
        async def fetchrow(self, sql, owner, item):
            return None
    @asynccontextmanager
    async def database():
        yield Conn()
    monkeypatch.setattr(maps, "database", database)
    with pytest.raises(HTTPException) as denied:
        await weekly.prepare("synthetic-parent", maps.WeekRequest(
            direction="Cherokee land ownership", track="TRUTH_HISTORY",
        ))
    assert denied.value.status_code == 503
    provider.assert_not_awaited()
