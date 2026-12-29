"""Deterministic search orchestration; provider/network boundaries replaced only."""
from unittest.mock import AsyncMock, patch

import pytest
from app.tools import researcher
from app.services.embeddings import ResearchUnavailable

Q = [1.0, 0.0] * 768
ORTHOGONAL = [0.0, 1.0] * 768


def candidate(slug, snippet="Synthetic archive entry for a relevant document"):
    return {"title": slug, "url": f"https://catalog.archives.gov/{slug}",
            "archive": "NARA", "snippet": snippet}


@pytest.mark.asyncio
async def test_fallback_only_persists_documents_meeting_track_threshold():
    weak, strong = candidate("weak"), candidate("strong")
    with patch.object(researcher, "_embed", new=AsyncMock(side_effect=[Q, ORTHOGONAL, Q])) as embed, \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock(return_value=[])), \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock(return_value=[weak, strong])) as archives, \
         patch.object(researcher.hippocampus, "upsert_document", new=AsyncMock(return_value="new-id")) as save:
        results = await researcher.search_witnesses("fixture query", "TRUTH_HISTORY")
    archives.assert_awaited_once_with("fixture query", "TRUTH_HISTORY")
    assert embed.await_count == 3
    save.assert_awaited_once()
    assert save.await_args.kwargs["source_url"] == strong["url"]
    # A search result from an archive does not establish declassification.
    assert save.await_args.kwargs["source_type"] == "PRIMARY_SOURCE"
    assert save.await_args.kwargs["citation_archive_name"] == "NARA"
    assert len(results) == 1 and results[0]["source_id"] == "new-id"
    assert results[0]["source_url"] == strong["url"]
    assert results[0]["retrieval_scope"] == "search_snippet"
    assert results[0]["verdict"] == "VERIFIED"  # means threshold met, not claim entailed


@pytest.mark.asyncio
async def test_below_threshold_cached_source_uses_fallback_not_vacuous_success():
    cached = {"id": "weak", "similarity_score": 0.01}
    with patch.object(researcher, "_embed", new=AsyncMock(return_value=Q)), \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock(return_value=[cached])), \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock(return_value=[])) as archives, \
         patch.object(researcher.hippocampus, "upsert_document", new=AsyncMock()) as save:
        assert await researcher.search_witnesses("no match", "TRUTH_HISTORY") == []
    archives.assert_awaited_once()
    save.assert_not_awaited()


@pytest.mark.asyncio
async def test_embedding_unavailable_never_promotes_unscored_documents():
    with patch.object(researcher, "_embed", new=AsyncMock(side_effect=ResearchUnavailable("test outage"))), \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock()) as cache, \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock()) as archives:
        assert await researcher.search_witnesses("query", "TRUTH_HISTORY") == []
        with pytest.raises(ResearchUnavailable):
            await researcher.search_witnesses("query", "TRUTH_HISTORY", raise_on_unavailable=True)
    cache.assert_not_awaited()
    archives.assert_not_awaited()


@pytest.mark.asyncio
async def test_age_gate_considers_untruncated_source_and_unknown_age():
    source = candidate("long", "Synthetic neutral description. " * 60 + " surveillance")
    with patch.object(researcher, "_embed", new=AsyncMock(return_value=Q)), \
         patch.object(researcher.hippocampus, "similarity_search", new=AsyncMock(return_value=[])), \
         patch.object(researcher, "search_all_archives_parallel", new=AsyncMock(return_value=[source])), \
         patch.object(researcher.hippocampus, "upsert_document", new=AsyncMock(return_value="id")):
        assert await researcher.search_witnesses("query", "JUSTICE_CHANGEMAKING") == []
        assert await researcher.search_witnesses("query", "JUSTICE_CHANGEMAKING", student_age=12) == []
        allowed = await researcher.search_witnesses("query", "JUSTICE_CHANGEMAKING", student_age=16)
    assert len(allowed) == 1 and allowed[0]["source_url"] == source["url"]
