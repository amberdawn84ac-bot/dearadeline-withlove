import json
from unittest.mock import AsyncMock

import pytest
from fastapi import Response

from app.api import daily_bread as api
from app.api.daily_bread import _FALLBACKS, _complete_lesson, _json_object, daily_bread


def test_daily_bread_decodes_langchain_content_blocks():
    content = [{
        "type": "text",
        "text": "```json\n{\"reference\":\"Mishlei 3:5\",\"verse\":\"Trust in YHWH.\"}\n```",
    }]

    assert _json_object(content) == {
        "reference": "Mishlei 3:5",
        "verse": "Trust in YHWH.",
    }


def test_daily_bread_extracts_object_without_accepting_explanation_as_json():
    content = "Here is the object:\n{\"rendering\": \"Hear, Yisrael.\"}\nDone."

    assert _json_object(content)["rendering"] == "Hear, Yisrael."


def test_daily_bread_rejects_missing_json_object():
    with pytest.raises(ValueError, match="did not contain"):
        _json_object([{"type": "text", "text": "No structured response"}])


@pytest.mark.asyncio
async def test_daily_bread_reads_today_cache_before_history(monkeypatch):
    from app.connections import redis_client as redis_module

    cached = _complete_lesson(dict(_FALLBACKS[0]))
    redis = AsyncMock()
    redis.get.return_value = json.dumps(cached)
    monkeypatch.setattr(redis_module, "redis_client", redis)

    result = await daily_bread(Response())

    assert result.reference == cached["reference"]
    redis.get.assert_awaited_once()


@pytest.mark.asyncio
async def test_english_only_source_never_claims_hebrew_or_model_rendering(monkeypatch):
    from app.services import sefaria
    fetch = AsyncMock(return_value={
        "ref": "Leviticus 23:22", "hebrew": "", "english": "Other published version",
        "version_title": "Other edition", "url": "https://www.sefaria.org/Leviticus.23.22",
        "is_fox": False,
    })
    monkeypatch.setattr(sefaria, "fetch_biblical_text", fetch)
    ground = AsyncMock(return_value="Should never be generated without Hebrew")
    monkeypatch.setattr(api, "_ground_close_rendering", ground)
    data = await api._hydrate_daily_source({
        "reference": "Vayiqra 23:22", "verse": "Unverified model claim",
        "originalText": "Invented by the model", "isFoxTranslation": True,
    })
    assert data["originalText"] is None
    assert data["isFoxTranslation"] is False
    assert data["translationLabel"] == "Source verification unavailable"
    assert "Unverified model claim" not in data["verse"]
    ground.assert_not_awaited()


@pytest.mark.asyncio
async def test_legacy_cache_repairs_source_without_changing_the_daily_lesson(monkeypatch):
    from app.connections import redis_client as redis_module
    from app.services import sefaria

    old = _complete_lesson(dict(_FALLBACKS[0]))
    old.update(reference="Vayiqra 23:22", lessonTitle="Today's family investigation",
               originalText=None, verse="A close English rendering is temporarily unavailable.",
               translationLabel="Source text available; close rendering unavailable")
    redis = AsyncMock()
    redis.get.side_effect = [None, json.dumps(old)]
    monkeypatch.setattr(redis_module, "redis_client", redis)
    fetch = AsyncMock(return_value={
        "ref": "Leviticus 23:22", "hebrew": "Verified Hebrew fixture",
        "hebrew_version_title": "Actual source edition",
        "english": "Published fixture", "version_title": "Other edition",
        "url": "https://www.sefaria.org/Leviticus.23.22", "is_fox": False,
    })
    monkeypatch.setattr(sefaria, "fetch_biblical_text", fetch)
    monkeypatch.setattr(api, "_ground_close_rendering", AsyncMock(return_value="Grounded rendering fixture"))
    generator = AsyncMock()
    monkeypatch.setattr(api, "_gemini_json", generator)
    result = await daily_bread(Response())
    assert result.lessonTitle == "Today's family investigation"
    assert result.reference == "Leviticus 23:22"
    assert result.originalText == "Verified Hebrew fixture"
    assert result.originalVersion == "Actual source edition"
    assert result.verse == "Grounded rendering fixture"
    generator.assert_not_awaited()
    assert redis.set.await_args.args[0].startswith("daily-bread:v6:")
    assert "_source_retry_after" not in json.loads(redis.set.await_args.args[1])


@pytest.mark.asyncio
async def test_partial_cache_retries_source_instead_of_regenerating_lesson(monkeypatch):
    from app.connections import redis_client as redis_module
    from app.services import sefaria

    cached = _complete_lesson(dict(_FALLBACKS[0]))
    cached.update(originalText=None, translationLabel="Source verification unavailable", _source_retry_after=0)
    redis = AsyncMock()
    redis.get.return_value = json.dumps(cached)
    monkeypatch.setattr(redis_module, "redis_client", redis)
    fetch = AsyncMock(return_value=None)
    monkeypatch.setattr(sefaria, "fetch_biblical_text", fetch)
    generator = AsyncMock()
    monkeypatch.setattr(api, "_gemini_json", generator)
    result = await daily_bread(Response())
    assert result.reference == cached["reference"]
    assert result.originalText is None
    assert result.translationLabel == "Source verification unavailable"
    assert json.loads(redis.set.await_args.args[1])["_source_retry_after"] > 0
    generator.assert_not_awaited()
    fetch.assert_awaited_once()


@pytest.mark.asyncio
async def test_actual_fox_text_is_published_not_generated_when_hebrew_unavailable(monkeypatch):
    from app.services import sefaria
    monkeypatch.setattr(sefaria, "fetch_biblical_text", AsyncMock(return_value={
        "ref": "Leviticus 23:22", "hebrew": "", "english": "Published fixture",
        "version_title": "Actual Everett Fox edition", "is_fox": True,
    }))
    ground = AsyncMock()
    monkeypatch.setattr(api, "_ground_close_rendering", ground)
    data = await api._hydrate_daily_source({"reference": "Vayiqra 23:22"})
    assert data["originalText"] is None
    assert data["verse"] == "Published fixture"
    assert data["translationLabel"] == "Everett Fox published translation"
    ground.assert_not_awaited()
