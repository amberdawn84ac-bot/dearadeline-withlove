import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import openai
import pytest
from app.tools import researcher
from app.services import embeddings


@pytest.mark.asyncio
async def test_exhausted_credits_open_circuit_without_repeated_api_calls(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(embeddings, '_embedding_retry_at', 0)
    response = httpx.Response(429, request=httpx.Request('POST', 'https://provider.test'))
    client = MagicMock()
    client.embeddings.create = AsyncMock(side_effect=openai.RateLimitError(
        'No credits', response=response, body={'code': 'credit_balance_exhausted'}
    ))
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch('openai.AsyncOpenAI', return_value=manager):
        for _ in range(2):
            with pytest.raises(researcher.ResearchUnavailable):
                await researcher._embed('A research query')
    client.embeddings.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_live_research_never_bypasses_evidence_gate_during_outage(monkeypatch):
    monkeypatch.setattr(researcher, '_embed', AsyncMock(side_effect=researcher.ResearchUnavailable('Unavailable')))
    assert await researcher.search_witnesses('A question', 'TRUTH_HISTORY') == []
    with pytest.raises(researcher.ResearchUnavailable):
        await researcher.search_witnesses('A question', 'TRUTH_HISTORY', raise_on_unavailable=True)


@pytest.mark.asyncio
async def test_nightly_job_stops_and_reports_dependency_failure(monkeypatch):
    from app.jobs.seed_thin_tracks import seed_thin_tracks
    search = AsyncMock(side_effect=researcher.ResearchUnavailable('No credits'))
    monkeypatch.setattr(researcher, 'search_witnesses', search)
    with pytest.raises(researcher.ResearchUnavailable):
        await seed_thin_tracks()
    search.assert_awaited_once()
    assert search.await_args.kwargs['raise_on_unavailable'] is True


@pytest.mark.asyncio
async def test_rejected_key_stops_repeated_calls(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", ' "Bearer test" ')
    monkeypatch.setattr(embeddings, "_embedding_retry_at", 0)
    response = httpx.Response(401, request=httpx.Request("POST", "https://provider.test"))
    client = MagicMock()
    client.embeddings.create = AsyncMock(side_effect=openai.AuthenticationError(
        "Unauthorized", response=response, body=None
    ))
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager) as factory:
        with pytest.raises(researcher.ResearchUnavailable, match="401"):
            await researcher._embed("test")
        with pytest.raises(researcher.ResearchUnavailable, match="paused"):
            await researcher._embed("test")
        factory.assert_called_once_with(api_key="test", max_retries=0, timeout=10.0)
    client.embeddings.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_shared_circuit_blocks_concurrent_failed_requests(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(embeddings, "_embedding_retry_at", 0)
    monkeypatch.setattr(embeddings, "_embedding_lock", asyncio.Lock())
    response = httpx.Response(401, request=httpx.Request("POST", "https://provider.test"))
    client = MagicMock()
    client.embeddings.create = AsyncMock(side_effect=openai.AuthenticationError(
        "sensitive upstream diagnostic", response=response, body=None
    ))
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        outcomes = await asyncio.gather(
            *(embeddings.embed_text("query") for _ in range(4)),
            return_exceptions=True,
        )
        health = await embeddings.check_embedding_health()
    assert all(isinstance(outcome, embeddings.ResearchUnavailable) for outcome in outcomes)
    assert all(outcome.reason == "invalid_key" for outcome in outcomes)
    assert all("sensitive upstream diagnostic" not in str(outcome) for outcome in outcomes)
    assert health == {"status": "error", "reason": "invalid_key"}
    client.embeddings.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_success_and_health_reuse_corpus_model(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(embeddings, "_embedding_retry_at", 0)
    monkeypatch.setattr(embeddings, "_health_ok_until", 0)
    monkeypatch.setattr(embeddings, "_embedding_lock", asyncio.Lock())
    vector = [0.05] * embeddings.EMBED_DIM
    client = MagicMock()
    client.embeddings.create = AsyncMock(return_value=SimpleNamespace(
        data=[SimpleNamespace(embedding=vector)]
    ))
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        assert await embeddings.embed_text("query") == vector
        assert await embeddings.check_embedding_health() == {"status": "ok", "reason": "available"}
    client.embeddings.create.assert_awaited_once_with(model="text-embedding-3-small", input="query")


@pytest.mark.asyncio
async def test_malformed_vectors_fail_closed(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(embeddings, "_embedding_retry_at", 0)
    monkeypatch.setattr(embeddings, "_embedding_lock", asyncio.Lock())
    client = MagicMock()
    client.embeddings.create = AsyncMock(return_value=SimpleNamespace(
        data=[SimpleNamespace(embedding=[float("nan")])]
    ))
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        with pytest.raises(embeddings.ResearchUnavailable) as error:
            await embeddings.embed_text("query")
    assert error.value.reason == "invalid_embedding"


@pytest.mark.asyncio
async def test_connection_outage_opens_circuit(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(embeddings, "_embedding_retry_at", 0)
    monkeypatch.setattr(embeddings, "_embedding_lock", asyncio.Lock())
    client = MagicMock()
    client.embeddings.create = AsyncMock(side_effect=openai.APIConnectionError(
        request=httpx.Request("POST", "https://provider.test")
    ))
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)
    with patch("openai.AsyncOpenAI", return_value=manager):
        for _ in range(2):
            with pytest.raises(embeddings.ResearchUnavailable) as error:
                await embeddings.embed_text("query")
            assert error.value.reason == "network_unavailable"
    client.embeddings.create.assert_awaited_once()
