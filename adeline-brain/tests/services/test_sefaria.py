"""
Tests for Sefaria API integration service.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services import sefaria
from app.services.sefaria import (
    detect_biblical_reference,
    normalize_reference,
    extract_text,
    fetch_biblical_text,
)


def test_detect_biblical_reference():
    """Test biblical reference detection in topics."""
    # English book names
    assert detect_biblical_reference("Tell me about Genesis 1:1") == "Genesis.1.1"
    assert detect_biblical_reference("Isaiah 43:1 - Fear not") == "Isaiah.43.1"
    assert detect_biblical_reference("Exodus 20") == "Exodus.20"
    
    # Hebrew book names
    assert detect_biblical_reference("Yeshayahu 43:1") == "Isaiah.43.1"
    assert detect_biblical_reference("Bereshit 1") == "Genesis.1"
    
    # No reference
    assert detect_biblical_reference("Tell me about farming") is None
    assert detect_biblical_reference("What is justice?") is None


def test_normalize_reference():
    """Test reference normalization."""
    assert normalize_reference("Genesis 1:1") == "Genesis.1.1"
    assert normalize_reference("Isaiah 43:1") == "Isaiah.43.1"
    assert normalize_reference("Yeshayahu 43:1") == "Isaiah.43.1"
    assert normalize_reference("Bereshit 1") == "Genesis.1"
    assert normalize_reference("Psalms 23:1-6") == "Psalms.23.1-6"
    assert normalize_reference("Vayiqra 23:22") == "Leviticus.23.22"
    assert normalize_reference("vayiqra 23:22") == "Leviticus.23.22"
    assert normalize_reference("1 Shmuel 3:1") == "I_Samuel.3.1"
    assert detect_biblical_reference("Read Vayiqra 23:22") == "Leviticus.23.22"


def test_extract_text():
    """Test text extraction from Sefaria responses."""
    # String response
    assert extract_text("Hello world") == "Hello world"
    
    # Array response
    assert extract_text(["First verse", "Second verse"]) == "First verse Second verse"
    
    # Empty responses
    assert extract_text([]) == ""
    assert extract_text("") == ""
    assert extract_text(None) == ""


def _response(status, payload):
    response = MagicMock(status_code=status)
    response.json.return_value = payload
    return response


def _client_with(*responses):
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.get.side_effect = responses
    return client


def _version(language, title, text):
    return {"languageFamilyName": language, "versionTitle": title, "text": text}


@pytest.mark.asyncio
async def test_fetch_biblical_text_preferred_version_is_identified_from_payload():
    client = _client_with(_response(200, {
        "ref": "Genesis 1:1-2", "versions": [
            _version("hebrew", "Hebrew source fixture", ["Hebrew test 1", "Hebrew test 2"]),
            _version("english", sefaria.EVERETT_FOX_VERSION, ["<small>First test verse</small>", "Second test verse"]),
        ],
    }))
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Genesis.1.1-2")
    assert result["english"] == "First test verse Second test verse"
    assert result["hebrew"] == "Hebrew test 1 Hebrew test 2"
    assert result["hebrew_version_title"] == "Hebrew source fixture"
    assert result["is_fox"] is True
    assert result["url"] == "https://www.sefaria.org/Genesis.1.1-2"
    assert client.get.await_args.args[0].endswith("/api/v3/texts/Genesis.1.1-2")
    params = client.get.await_args.kwargs["params"]
    assert ("version", "hebrew") in params
    assert ("version", f"english|{sefaria.EVERETT_FOX_VERSION}") in params
    assert ("fill_in_missing_segments", "0") in params


@pytest.mark.asyncio
async def test_fetch_biblical_text_preserves_hebrew_when_fox_unavailable():
    client = _client_with(
        _response(200, {"ref": "Leviticus 23:22", "versions": [
            _version("hebrew", "Hebrew edition", "Hebrew fixture"),
        ], "warnings": {"missingVersion": "Fox"}}),
        _response(200, {"ref": "Leviticus 23:22", "versions": [
            _version("english", "Other translation", "English fixture"),
        ]}),
    )
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Vayiqra 23:22")
    assert result["hebrew"] == "Hebrew fixture"
    assert result["english"] == "English fixture"
    assert result["version_title"] == "Other translation"
    assert not result["is_fox"]
    assert client.get.await_count == 2
    assert ("version", "english") in client.get.await_args.kwargs["params"]
    assert result["url"] == "https://www.sefaria.org/Leviticus.23.22"


@pytest.mark.asyncio
async def test_fox_partial_range_is_never_attributed_as_complete():
    client = _client_with(
        _response(200, {"ref": "Genesis 1:1-2", "versions": [
            _version("hebrew", "Hebrew edition", ["one", "two"]),
            _version("english", sefaria.EVERETT_FOX_VERSION, ["one", ""]),
        ]}),
        _response(200, {"ref": "Genesis 1:1-2", "versions": [
            _version("english", "Other translation", ["one", "two"]),
        ]}),
    )
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Genesis.1.1-2")
    assert result["english"] == "one two"
    assert not result["is_fox"]


@pytest.mark.asyncio
async def test_israels_early_prophets_request_actual_fox_title():
    client = _client_with(_response(200, {"ref": "Joshua 1:1", "versions": [
        _version("hebrew", "Hebrew edition", "Hebrew fixture"),
        _version("english", sefaria.EVERETT_FOX_PROPHETS, "English fixture"),
    ]}))
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Joshua 1:1")
    assert result["is_fox"]
    assert ("version", f"english|{sefaria.EVERETT_FOX_PROPHETS}") in client.get.await_args.kwargs["params"]


@pytest.mark.asyncio
async def test_fetch_biblical_text_invalid_reference_returns_no_text():
    client = _client_with(_response(200, {"error": "Unknown reference"}))
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("InvalidBook.1.1")
    assert result is None
    assert client.get.await_count == 1


@pytest.mark.asyncio
async def test_english_only_payload_reports_hebrew_missing_not_invented():
    client = _client_with(_response(200, {"ref": "Isaiah 43:1", "versions": [
        _version("english", "Other translation", "English fixture"),
    ]}))
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Isaiah 43:1")
    assert result["hebrew"] == "" and result["hebrew_version_title"] == ""
    assert result["english"] == "English fixture"
    assert not result["is_fox"]


def test_nested_text_preserves_verses_and_strips_markup():
    assert extract_text([["One &amp; two", "Three<br/>Four"], ["Five"]]) == "One & two Three\nFour Five"
