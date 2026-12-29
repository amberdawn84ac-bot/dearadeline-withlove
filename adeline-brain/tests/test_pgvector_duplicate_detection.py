"""Real pgvector/SQLAlchemy integration. Run with --noconftest in disposable CI."""
import asyncio
import os
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from sqlalchemy import text

from app import config
from app.connections.pgvector_client import HippocampusClient, EMBEDDING_DIM, HippocampusDocument

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_FAMILY_JOURNEY") != "1",
    reason="Requires isolated migrated PostgreSQL and pgvector, without conftest mocks",
)


@pytest.mark.asyncio
async def test_duplicate_concurrent_acquisition_preserves_chunks_and_tracks():
    db = urlparse(config.POSTGRES_DSN)
    assert config.ADELINE_ENV == "test" and db.hostname in {"localhost", "127.0.0.1", "::1"}
    assert db.path in {"/adeline_test", "/adeline_ci"}
    assert HippocampusDocument.__tablename__ == "hippocampus_documents"
    client = HippocampusClient()
    await client.connect()
    url = f"https://example.test/source/{uuid4().hex}"
    async def insert(chunk, track="TRUTH_HISTORY", source_type="PRIMARY_SOURCE"):
        return await client.upsert_document(
            source_title="Synthetic fixture source", track=track, chunk=chunk,
            embedding=[0.1] * EMBEDDING_DIM, source_url=url, source_type=source_type,
            citation_author="Synthetic fixture", citation_year=1900,
            citation_archive_name="Fixture archive",
        )
    try:
        ids = await asyncio.gather(*(insert("same exact chunk") for _ in range(4)))
        assert len(set(ids)) == 1
        distinct = await insert("another chunk")
        across_track = await insert("same exact chunk", "JUSTICE_CHANGEMAKING", "DECLASSIFIED_GOV")
        assert len(set([ids[0], distinct, across_track])) == 3
        async with client._session_factory() as session:
            rows = (await session.execute(
                text("SELECT id::text, track, chunk, source_type FROM hippocampus_documents WHERE source_url = :url"),
                {"url": url},
            )).mappings().all()
            assert len(rows) == 3
            assert {r["id"] for r in rows} == {ids[0], distinct, across_track}
            assert next(r for r in rows if r["id"] == across_track)["source_type"] == "DECLASSIFIED_GOV"
        results = await client.similarity_search([0.1] * EMBEDDING_DIM, "JUSTICE_CHANGEMAKING", top_k=100)
        matching = next(r for r in results if r["id"] == across_track)
        assert matching["source_url"] == url and matching["source_type"] == "DECLASSIFIED_GOV"
        assert matching["similarity_score"] > 0.99
    finally:
        async with client._session_factory() as session:
            await session.execute(text("DELETE FROM hippocampus_documents WHERE source_url = :url"), {"url": url})
            await session.commit()
        await client._engine.dispose()
