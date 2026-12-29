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


@pytest.mark.asyncio
async def test_fetch_biblical_text_preferred_version_is_identified_from_payload():
    client = _client_with(_response(200, {
        "ref": "Genesis 1:1-2", "he": ["Hebrew test 1", "Hebrew test 2"],
        "text": ["<small>First test verse</small>", "Second test verse"],
        "versionTitle": "The Five Books of Moses, by Everett Fox",
    }))
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Genesis.1.1-2")
    assert result["english"] == "First test verse Second test verse"
    assert result["hebrew"] == "Hebrew test 1 Hebrew test 2"
    assert result["is_fox"] is True
    assert result["url"] == "https://www.sefaria.org/Genesis.1.1-2"
    assert client.get.await_args.kwargs["params"]["version"] == f"english|{sefaria.EVERETT_FOX_VERSION}"


@pytest.mark.asyncio
async def test_fetch_biblical_text_falls_back_on_json_error_and_empty_version():
    client = _client_with(
        _response(200, {"error": "Unavailable"}),
        _response(200, {"text": [], "he": []}),
        _response(200, {"ref": "Isaiah 43:1", "he": "Hebrew fixture",
                        "text": "English fixture", "versionTitle": "Other translation"}),
    )
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("Isaiah.43.1")
    assert result["english"] == "English fixture"
    assert result["version_title"] == "Other translation"
    assert result["is_fox"] is False
    assert client.get.await_count == 3
    assert client.get.await_args.kwargs["params"] == {"context": 0}


@pytest.mark.asyncio
async def test_fetch_biblical_text_invalid_reference_returns_no_text():
    client = _client_with(*[_response(200, {"error": "Unknown reference"}) for _ in range(3)])
    with patch("app.services.sefaria.httpx.AsyncClient", return_value=client):
        result = await fetch_biblical_text("InvalidBook.1.1")
    assert result is None
    assert client.get.await_count == 3


def test_nested_text_preserves_verses_and_strips_markup():
    assert extract_text([["One &amp; two", "Three<br/>Four"], ["Five"]]) == "One & two Three\nFour Five"
