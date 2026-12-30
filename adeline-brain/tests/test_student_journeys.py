from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, Response

from app.api import unit_maps
from app.api.learning_path import get_learning_path_nodes
from app.api.middleware import verify_student_access
from app.services import instructional_readiness, learning_loop


def sample_unit():
    return unit_maps.Unit(
        request=unit_maps.ClassroomRequest(topic="Energy", track="CREATION_SCIENCE", level="1,6,11"),
        parts=[
            unit_maps.Part(key="first", title="Motion", section="Physics", question="How do objects move?",
                           selected=False, complete=True, lesson="new-original",
                           adaptation=unit_maps.Adaptation(targets=["motion"], labels=["Motion"],
                                                           checks=[], instruction="Teach independently.")),
            unit_maps.Part(key="next", title="Project", section="Physics", question="How can a ramp work?",
                           selected=True, needs_keys=["first"], parent=""),
        ],
        depth="One week", revision=4, options=[])


class FakeConnection:
    def __init__(self, unit, allowed=True):
        self.unit = unit
        self.allowed = allowed
        self.writes = []
        self.reads = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchval(self, sql, *args):
        self.reads.append((sql, args))
        if 'SELECT role' in sql:
            return "STUDENT"
        if 'SELECT c.id' in sql:
            return args[1] if self.allowed else None
        if 'SELECT data' in sql:
            return self.unit.model_dump_json() if self.allowed else None
        if 'INSERT INTO' in sql:
            self.writes.append(args)
            return args[1]
        raise AssertionError(sql)


def wire(monkeypatch, conn):
    @asynccontextmanager
    async def database():
        yield conn
    monkeypatch.setattr(unit_maps, "database", database)


@pytest.mark.asyncio
async def test_family_route_copies_selection_and_dependencies_but_never_work(monkeypatch):
    unit = sample_unit()
    unit.weekly = {"week": "2027-01-03"}
    from app.curriculum.energy_week import build_energy_week
    unit.parts[1].guide = build_energy_week(["6"]).days[0].guide
    conn = FakeConnection(unit)
    wire(monkeypatch, conn)
    result = await unit_maps.assign_journey("new-parent", unit_maps.Assignment(
        child="child-1", grade="6", revision=4), "parent")
    assert result["created"]
    child, item, payload = conn.writes[0]
    assert child == "child-1"
    assert item == result["item"]
    copied = unit_maps.Unit.model_validate_json(payload)
    assert copied.journey and copied.journey_started and copied.request.level == "6"
    assert [p.selected for p in copied.parts] == [False, True]
    assert copied.parts[1].needs_keys == ["first"]
    assert all(not p.lesson and not p.complete and p.adaptation is None for p in copied.parts)
    assert not copied.request.targets
    assert copied.weekly is None
    assert copied.parts[1].guide.reading
    assert copied.parts[1].guide.teacher_key == []
    assert conn.unit.parts[1].guide.teacher_key
    assert conn.unit.parts[0].lesson == "new-original"
    assert "ON CONFLICT DO NOTHING" in conn.reads[-1][0]


@pytest.mark.asyncio
async def test_family_route_rejects_unrelated_learner(monkeypatch):
    conn = FakeConnection(sample_unit(), allowed=False)
    wire(monkeypatch, conn)
    with pytest.raises(HTTPException) as denied:
        await unit_maps.assign_journey("new-parent", unit_maps.Assignment(
            child="unrelated", grade="6", revision=4), "parent")
    assert denied.value.status_code == 403 and not conn.writes


@pytest.mark.asyncio
async def test_readiness_reads_only_saved_aligned_targets_for_current_owner(monkeypatch):
    conn = FakeConnection(sample_unit())
    wire(monkeypatch, conn)
    packet = {"targets":[{"id":"motion","title":"Motion","status":"unknown","action":"diagnose_then_teach"}],
              "foundations":[], "graph_incomplete":False,"additional_foundations":0,"unresolved_targets":[]}
    ready = AsyncMock(return_value=packet)
    monkeypatch.setattr(instructional_readiness, "instructional_readiness", ready)
    monkeypatch.setattr(learning_loop, "known_skills", AsyncMock(return_value=[
        {"id":"motion","title":"Motion","track":"CREATION_SCIENCE"}]))
    response = Response()
    result = await unit_maps.journey_readiness("new-owner", "first", response, "child")
    ready.assert_awaited_once_with(conn, "child", ["motion"])
    assert result["targets"][0]["status"] == "unknown"
    assert result["targets"][0]["track"] == "CREATION_SCIENCE"
    assert response.headers["cache-control"] == "private, no-store"
    assert conn.reads[1][1] == ("child", "new-owner")
    assert not conn.writes


def test_concept_map_requires_verified_student_access():
    import inspect
    assert inspect.signature(get_learning_path_nodes).parameters["_user"].default.dependency is verify_student_access


@pytest.mark.asyncio
async def test_discovery_energy_suggestion_uses_seeded_full_map(monkeypatch):
    monkeypatch.setattr(unit_maps, "enforce_rate_limit", AsyncMock())
    provider = AsyncMock(side_effect=AssertionError("Seeded Energy map must not call provider"))
    monkeypatch.setattr(unit_maps, "generate_json", provider)
    async def ground(result, track):
        return result
    monkeypatch.setattr(unit_maps, "ground_outline", ground)
    outline = await unit_maps.outline(unit_maps.MapRequest(
        topic="How does energy work?", track="CREATION_SCIENCE", level="8"), "student")
    assert len(outline.nodes) == 31
    assert len({node.section for node in outline.nodes}) == 8
    provider.assert_not_awaited()
