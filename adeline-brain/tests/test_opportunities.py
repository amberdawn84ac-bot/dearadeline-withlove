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
                {"href": "https://4-h.org/show", "title": "Livestock show"},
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
