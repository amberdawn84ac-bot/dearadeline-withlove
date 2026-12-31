"""Cross-track evidence constitution, source fidelity, and scoped regression."""
import os
from urllib.parse import urlparse

import pytest

from app.agents.persona import ADELINE_CLASSROOM_PERSONA, ADELINE_SYSTEM_PROMPT
from app.curriculum.canonical_author import CANONICAL_LESSON_AUTHOR_SYSTEM_PROMPT
from app.curriculum.classroom_review import POLICY
from app.curriculum.scene_materials import available_sources
from app.curriculum.teaching_policy import TEACHING_POLICY
from app.curriculum.truth_policy import (
    TRACK_EVIDENCE, TRUTH_FIRST_POLICY, authoring_truth_policy,
    cherokee_land_inquiry, participant_comparison,
)
from app.schemas.api_models import Track
from app.services.resource_router import ResourceQuery, _history_packs


def test_every_track_has_a_distinct_evidence_method_and_shared_constitution():
    assert set(TRACK_EVIDENCE) == {t.value for t in Track}
    assert len(set(TRACK_EVIDENCE.values())) == 10
    for track in Track:
        assert TRACK_EVIDENCE[track.value] in authoring_truth_policy({"track": track.value})
        assert TRACK_EVIDENCE[track.value] in authoring_truth_policy({"request": {"track": track.value}})
        assert TRACK_EVIDENCE[track.value] in authoring_truth_policy({"subject": {"track": track.value}})
    for prompt in (ADELINE_CLASSROOM_PERSONA, ADELINE_SYSTEM_PROMPT, TEACHING_POLICY,
                   CANONICAL_LESSON_AUTHOR_SYSTEM_PROMPT):
        assert TRUTH_FIRST_POLICY in prompt
    assert "TRUTH-FIRST REVIEW" in POLICY
    assert "source fidelity" in CANONICAL_LESSON_AUTHOR_SYSTEM_PROMPT.lower() or "firsthand" in CANONICAL_LESSON_AUTHOR_SYSTEM_PROMPT.lower()


def test_screenshot_curriculum_objective_routes_to_real_participant_records():
    title = "Compare cultural perspectives of American Indians and settlers regarding land ownership, social structures (e.g., kinship)"
    assert cherokee_land_inquiry(title)
    for track in ("TRUTH_HISTORY", "JUSTICE_CHANGEMAKING", "GOVERNMENT_ECONOMICS"):
        assert "cherokee" in _history_packs(ResourceQuery(topic=title, track=track))
    assert not _history_packs(ResourceQuery(topic=title, track="CREATION_SCIENCE"))
    assert not cherokee_land_inquiry("Cherokee syllabary and spelling")
    assert not cherokee_land_inquiry("How do we calculate a rectangle area?")
    assert not _history_packs(ResourceQuery(topic="How do we calculate a rectangle area?", track="APPLIED_MATHEMATICS"))


def test_comparison_cannot_pass_with_only_one_side_or_metadata():
    assert not participant_comparison(["history:john-ross-protest"])
    assert not participant_comparison(["history:holston-treaty-1791", "history:jackson-removal-message-1830"])
    assert participant_comparison(["history:cherokee-laws-1828", "history:holston-treaty-1791"])
    assert not participant_comparison(["invented-record", "history:jackson-removal-message-1830"])


def test_source_provenance_survives_without_turning_metadata_into_original_text():
    source = {
        "id": "history:john-ross-protest", "title": "Protest",
        "source_url": "https://example.org/record", "description": "Catalog description.",
        "creator_or_issuer": "John Ross", "source_date": "1836",
        "holding_institution": "Archive", "source_identifier": "item-1",
        "resource_type": "PRIMARY_SOURCE", "availability": "VERIFIED_ARCHIVE_ITEM",
        "evidence_scope": "The protest records the author's claims, not every person's view.",
    }
    item = available_sources([source], include_catalog=False)[source["id"]]
    assert item["evidence_scope"] == "link_metadata"
    assert item["source_claim_boundary"] == source["evidence_scope"]
    for key in ("creator_or_issuer", "source_date", "holding_institution", "source_identifier", "resource_type", "availability"):
        assert item[key] == source[key]
    assert item["content"] == "Catalog description."


# This uses the same disposable Postgres schema bootstrap as the existing CI.
# No production database or real learner data is permitted.
@pytest.mark.asyncio
async def test_migrated_catalog_has_both_participant_perspectives_and_other_packs(monkeypatch):
    dsn = os.environ.get("POSTGRES_DSN")
    if os.environ.get("ADELINE_ENV") != "test" or not dsn:
        pytest.skip("Requires disposable CI database")
    parsed = urlparse(dsn)
    assert parsed.hostname in {"localhost", "127.0.0.1"} and parsed.path == "/adeline_test"
    import asyncpg
    from app.services.resource_router import _history_catalog
    from app.curriculum.truth_policy import CHEROKEE_VOICES, OTHER_PARTICIPANT_RECORDS

    # pytest uses a fresh event loop per test; do not borrow the application-wide
    # asyncpg pool created in a preceding test. This still queries real Postgres.
    async def isolated_connection():
        return await asyncpg.connect(dsn)
    monkeypatch.setattr("app.config.get_db_conn", isolated_connection)
    topic = "Compare cultural perspectives of American Indians and settlers regarding land ownership"
    resources = await _history_catalog(ResourceQuery(topic=topic, track="TRUTH_HISTORY"), None)
    ids = {item.id for item in resources}
    assert CHEROKEE_VOICES | OTHER_PARTICIPANT_RECORDS <= ids
    assert len(ids) >= 9
    assert all(item.source_identifier and item.creator_or_issuer and item.evidence_scope for item in resources)
    assert all(item.availability == "VERIFIED_ARCHIVE_ITEM" for item in resources)
    dakota = await _history_catalog(ResourceQuery(topic="Dakota 38+2", track="TRUTH_HISTORY"), None)
    assert "history:treaty-traverse-des-sioux-1851" in {item.id for item in dakota}
