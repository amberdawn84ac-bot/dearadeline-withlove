import pytest

from app.api.opportunities import _cache_key, _fallbacks, refresh_opportunity_index
from app.jobs import seed_scheduler


def test_opportunity_cache_key_is_stable():
    assert _cache_key("Oklahoma", "Oklahoma", 8) == "oklahoma|oklahoma|8"


def test_fallbacks_hide_paid_work_from_younger_grades():
    young = _fallbacks("Oklahoma", 6)
    assert young
    assert all(item["category"] != "PAID_WORK" for item in young)
    assert all(item["verification_status"] == "DIRECTORY" for item in young)


@pytest.mark.asyncio
async def test_weekly_refresh_swallows_search_failures(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("search down")

    monkeypatch.setattr("app.api.opportunities._live_search", boom)
    stored = await refresh_opportunity_index()
    assert stored == 0


def test_scheduler_registers_weekly_opportunity_scrape():
    source = open(seed_scheduler.__file__, encoding="utf-8").read()
    assert "refresh_opportunity_index" in source
    assert "refresh_opportunities_weekly" in source
    assert "Sunday" in source or "sun" in source


def test_search_areas_deadlines_and_age(monkeypatch):
    import sys
    from types import SimpleNamespace
    from app.api.opportunities import _live_search, _expired, _trusted, _category

    queries = []

    class Search:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def text(self, query, **kwargs):
            queries.append(query)
            return [
                {"href": "https://4-h.org/old", "title": "Deadline: May 2, 2001"},
                {"href": "https://4-h.org/job", "title": "Paid internship"},
                {"href": "https://4-h.org/show", "title": "Livestock show", "body": "Youth 4-H registration"},
            ]

    monkeypatch.setitem(sys.modules, "duckduckgo_search", SimpleNamespace(DDGS=lambda **kw: Search()))
    hits = _live_search("Oklahoma", "Oklahoma", 6, "AGRICULTURE")
    assert len(queries) == 2 and all("livestock" in q for q in queries)
    assert [h["title"] for h in hits] == ["Livestock show"]
    assert hits[0]["scope"] == "STATE"
    assert _expired("01/01/2000") and not _expired("May 1")
    assert not _trusted("https://4-h.org.example.com")
    assert not _trusted("javascript://example.edu")
    assert _category("Art scholarship", "") == "SCHOLARSHIP"


def test_personalization_never_sends_raw_interests():
    from app.api.opportunities import _buckets
    buckets = _buckets({"state": "Oklahoma", "gradeLevel": "7", "interests": ["horses", "coding", "paid work"]})
    assert set(buckets) == {"oklahoma|7|AGRICULTURE", "oklahoma|7|SCIENCE_MATH"}


@pytest.mark.asyncio
async def test_account_board_postgres(monkeypatch):
    import os
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock, Mock
    from fastapi import HTTPException, Response
    from app.api import opportunities as scout, activities

    if os.getenv("PGDATABASE") != "adeline_test":
        pytest.skip("Requires disposable CI database")
    import asyncpg
    conn = await asyncpg.connect()
    tx = conn.transaction()
    await tx.start()
    try:
        await conn.execute('''CREATE SCHEMA scout_test;
            SET LOCAL search_path TO scout_test;
            CREATE TABLE "User"(id text PRIMARY KEY, "parentId" text, name text,
                state text, "gradeLevel" text, role text, interests text[]);
            INSERT INTO "User" VALUES
                ('p',null,'Parent',null,null,'PARENT',null),
                ('s','p','Child','Oklahoma','8','STUDENT',ARRAY['horses']),
                ('other',null,'Other',null,null,'PARENT',null)''')
        await conn.execute(scout._SCHEMA)

        @asynccontextmanager
        async def connection():
            yield conn

        monkeypatch.setattr(scout, "_connection", connection)
        item = scout._fallbacks("Oklahoma", 8)[0]
        plan = scout.Plan(owner="s", item=item, rules="Grade 8", decision="Eligible")
        with pytest.raises(HTTPException) as denied:
            await scout.save_plan(plan, "other")
        assert denied.value.status_code == 403
        await scout.save_plan(plan, "s")
        assert await scout.board(Response(), "other") == []
        child = (await scout.board(Response(), "p"))[0]
        assert child["managed"] and child["plans"][0]["decision"] == "Unchecked"
        with pytest.raises(HTTPException) as stale:
            await scout.save_plan(plan, "s")
        assert stale.value.status_code == 409
        plan.revision = 1
        await scout.save_plan(plan, "p")
        assert (await scout.board(Response(), "s"))[0]["plans"][0]["decision"] == "Eligible"
        plan.revision = 2
        plan.project = True
        plan.evidence = "I evaluated three designs by comparing material costs and loads."
        plan.action = "assess"
        report = Mock()
        report.model_dump.return_value = {"sealed": True}
        assess = AsyncMock(return_value=report)
        monkeypatch.setattr(activities, "report_activity", assess)
        await scout.save_plan(plan, "s")
        plan.revision = 4
        with pytest.raises(HTTPException) as duplicate:
            await scout.save_plan(plan, "s")
        assert duplicate.value.status_code == 409
        assess.assert_awaited_once()
    finally:
        await tx.rollback()
        await conn.close()


def test_nowata_relevance():
    from app.api.opportunities import _relevant, _local_directory
    for title, snippet in [
        ("Shingles (Herpes Zoster) | CDC", "Identify symptoms, causes and spread."),
        ("Oklahoma.gov Home", "Governor of Oklahoma"),
        ("Oklahoma", "State facts for students"),
    ]:
        assert not _relevant(title, snippet)
        assert not _relevant(title, snippet, "ACADEMIC")
    assert _relevant("Nowata youth livestock show", "Register", "AGRICULTURE", "Nowata")
    assert not _relevant("Tulsa youth livestock show", "", "AGRICULTURE", "Nowata")
    assert not _relevant("Student robotics contest", "", "AGRICULTURE")
    assert _local_directory("74048", "")[0]["verification_status"] == "DIRECTORY"
    assert not _local_directory("74048", "SCHOLARSHIP")
