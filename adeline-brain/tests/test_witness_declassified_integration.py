"""Witness retrieval contract across cached and acquired source types."""
from unittest.mock import AsyncMock, patch

import pytest
from app.protocols.witness import get_witness_threshold
from app.tools import researcher

Q = [0.1] * 1536


def cached(source_id, source_type, score, chunk="Synthetic archive text"):
    return {"id": source_id, "source_title": "Fixture archive entry", "source_type": source_type,
            "source_url": f"https://catalog.archives.gov/{source_id}", "chunk": chunk,
            "similarity_score": score, "citation_author": "Fixture author",
            "citation_year": 1900, "citation_archive_name": "NARA"}


@pytest.mark.asyncio
@pytest.mark.parametrize("track", ["TRUTH_HISTORY", "JUSTICE_CHANGEMAKING", "CREATION_SCIENCE"])
async def test_threshold_keeps_source_type_and_citation_for_indexed_matches(track):
    threshold = get_witness_threshold(track)
    assert 0 < threshold <= 1
    items = [cached("primary", "PRIMARY_SOURCE", threshold),
             cached("declassified", "DECLASSIFIED_GOV", min(1, threshold + 0.01)),
             cached("weak", "PRIMARY_SOURCE", threshold - 0.01)]
    with patch.object(researcher, "_embed", new=AsyncMock(return_value=Q)), \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock(return_value=items)), \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock()) as archives:
        results = await researcher.search_witnesses("fixture", track)
    archives.assert_not_awaited()
    assert [r["source_id"] for r in results] == ["primary", "declassified"]
    assert results[1]["source_type"] == "DECLASSIFIED_GOV"
    assert results[1]["witness_citation"] == {"author": "Fixture author", "year": 1900, "archive_name": "NARA"}
    assert all(r["retrieval_scope"] == "indexed_chunk" for r in results)


@pytest.mark.asyncio
async def test_acquired_chunk_is_reused_on_next_matching_query():
    item = {"title": "Fixture source", "url": "https://catalog.archives.gov/fixture",
            "archive": "NARA", "snippet": "Synthetic accessible archival description"}
    indexed = {**cached("id", "PRIMARY_SOURCE", 0.99, item["snippet"]),
               "source_url": item["url"], "source_title": item["title"]}
    with patch.object(researcher, "_embed", new=AsyncMock(return_value=Q)), \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock(side_effect=[[], [indexed]])), \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock(return_value=[item])) as archives, \
         patch.object(researcher.hippocampus, "upsert_document", new=AsyncMock(return_value="id")) as save:
        first = await researcher.search_witnesses("first", "TRUTH_HISTORY")
        second = await researcher.search_witnesses("next", "TRUTH_HISTORY")
    assert first[0]["source_id"] == second[0]["source_id"] == "id"
    assert first[0]["source_url"] == second[0]["source_url"] == item["url"]
    archives.assert_awaited_once()
    save.assert_awaited_once()


@pytest.mark.asyncio
async def test_sensitive_cached_source_requires_age_even_if_relevance_is_high():
    item = cached("restricted", "DECLASSIFIED_GOV", 0.99, "Synthetic entry about government surveillance")
    with patch.object(researcher, "_embed", new=AsyncMock(return_value=Q)), \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock(return_value=[item])), \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock()) as archives:
        assert await researcher.search_witnesses("fixture", "JUSTICE_CHANGEMAKING") == []
        assert await researcher.search_witnesses("fixture", "JUSTICE_CHANGEMAKING", student_age=12) == []
        assert (await researcher.search_witnesses("fixture", "JUSTICE_CHANGEMAKING", student_age=16))[0]["source_id"] == "restricted"
    archives.assert_not_awaited()
