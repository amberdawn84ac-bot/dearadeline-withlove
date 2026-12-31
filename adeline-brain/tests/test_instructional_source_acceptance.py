"""Offline contract regression for the optional paid source-comparison case."""
import json
from pathlib import Path
import re

import pytest

from app.curriculum.classroom import CLASSROOM_AUTHORING_REVISION, Scene
from app.curriculum.classroom_authoring_contract import authoring_response_format
from app.curriculum.classroom_quality import validate_teaching_scene
from tests.instructional_source_fixture import (
    cherokee_records, cherokee_source_context, require_participant_inspection,
)


def test_reviewed_fixture_matches_immutable_catalog_migration():
    # Parse only this immutable migration's one-line JSON INSERT literals, not
    # arbitrary SQL. This catches snapshot drift without a database or paid call.
    migration = (Path(__file__).resolve().parents[1] / "prisma" / "migrations"
                 / "20261230_truth_first_cherokee_sources" / "migration.sql")
    catalog = {}
    for line in migration.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"\('[^']+', 'cherokee', '(\{.*\})'::jsonb\),?", line)
        if match:
            record = json.loads(match[1].replace("''", "'"))
            catalog[record["id"]] = record
    records = cherokee_records()
    assert {record["id"] for record in records} == {
        "history:cherokee-laws-1828", "history:holston-treaty-1791",
        "history:jackson-removal-message-1830",
    }
    assert all(record == catalog[record["id"]] for record in records)


def test_packet_preserves_provenance_without_claiming_to_supply_original_text():
    records = {record["id"]: record for record in cherokee_records()}
    sources = {source["id"]: source for source in cherokee_source_context()}
    assert sources.keys() == records.keys()
    for identity, source in sources.items():
        raw = records[identity]
        assert source["kind"] == "link"
        assert source["evidence_scope"] == "link_metadata"
        assert source["content"] == raw["description"]
        assert source["url"] == raw["source_url"]
        assert source["source_claim_boundary"] == raw["evidence_scope"]
        for field in ("creator_or_issuer", "source_date", "holding_institution",
                      "source_identifier", "resource_type", "availability"):
            assert source[field] == raw[field]


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_provider_schema_binds_only_supplied_catalog_ids(provider):
    sources = cherokee_source_context()
    response = authoring_response_format(provider, Scene, {
        "requested_scene": {"id": "practice", "type": "pbl", "purpose": "practice"},
        "authoring_revision": CLASSROOM_AUTHORING_REVISION,
        "supplied_resources": sources,
    })
    definitions = response["json_schema"]["schema"]["$defs"]
    assert definitions["SourceUse"]["properties"]["source_id"]["enum"] == sorted(
        source["id"] for source in sources
    )
    # A catalog page is not a vetted image or supplied original text.
    assert "SourcedVisualElement" not in definitions


@pytest.fixture
def sources():
    return cherokee_source_context()


def make_scene(uses):
    return Scene.model_validate({
        "id": "practice", "type": "pbl", "title": "Compare participant records",
        "content": "A written commitment establishes what a document declares, not that its promises were fulfilled.",
        "actions": [{"role_id": "adeline", "text": "Open the linked records before drawing a conclusion."}],
        "learner_task": "Open both original records, cite one relevant passage in each, and compare their claims and limitations.",
        "success_criteria": ["Identify creators and dates; distinguish claims, evidence and uncertainties."],
        "family_roles": {"elementary": "Identify who made the records.",
                         "middle": "Write a comparison table with dates and claims.",
                         "high_school": "Evaluate how each record can and cannot support a conclusion."},
        "steps": ["Read the original records with guidance.", "Write a cited comparison and identify a claim needing corroboration."],
        "source_uses": uses,
    })


def inspection(source_id):
    return {"source_id": source_id, "supports": "Inspect the original record and identify its declared claims."}


def test_acceptance_requires_actual_inspection_of_both_supplied_perspectives(sources):
    scene = make_scene([inspection("history:cherokee-laws-1828"), inspection("history:holston-treaty-1791")])
    validate_teaching_scene(scene, {"purpose": "practice"}, [], sources)
    assert require_participant_inspection(scene, sources) == [
        "history:cherokee-laws-1828", "history:holston-treaty-1791",
    ]


@pytest.mark.parametrize("uses", [
    [inspection("history:cherokee-laws-1828")],
    [inspection("history:holston-treaty-1791"), inspection("history:jackson-removal-message-1830")],
    [inspection("history:cherokee-laws-1828"), {
        "source_id": "history:holston-treaty-1791", "supports": "Identify only what the catalog description says.",
        "evidence_purpose": "metadata_evidence", "metadata_excerpt": "Treaty text specifies territorial limits",
    }],
])
def test_one_sided_or_metadata_only_comparison_does_not_qualify(sources, uses):
    scene = make_scene(uses)
    validate_teaching_scene(scene, {"purpose": "practice"}, [], sources)
    with pytest.raises(ValueError, match="both|Cherokee and other participant records"):
        require_participant_inspection(scene, sources)


def test_unsupplied_real_record_is_not_available_to_this_isolated_case(sources):
    # Ross's record exists elsewhere in the main catalog, but this same source
    # ID is not in this deliberately scoped fixture and must not be cited.
    scene = make_scene([inspection("history:john-ross-protest"), inspection("history:holston-treaty-1791")])
    with pytest.raises(ValueError, match="exact ID"):
        validate_teaching_scene(scene, {"purpose": "practice"}, [], sources)
    with pytest.raises(ValueError, match="unsupplied record"):
        require_participant_inspection(scene, sources)


def test_unverified_metadata_record_cannot_count_as_inspected_primary_evidence(sources):
    scene = make_scene([inspection("history:cherokee-laws-1828"), inspection("history:holston-treaty-1791")])
    downgraded = [{**source, "availability": "SEARCH_LINK"} if source["id"] == "history:holston-treaty-1791"
                  else source for source in sources]
    validate_teaching_scene(scene, {"purpose": "practice"}, [], downgraded)
    with pytest.raises(ValueError, match="Cherokee and other participant records"):
        require_participant_inspection(scene, downgraded)


def test_metadata_excerpt_cannot_be_an_invented_quote_from_the_original(sources):
    scene = make_scene([{
        "source_id": "history:cherokee-laws-1828",
        "supports": "Identify the exact words supplied in the catalog description.",
        "evidence_purpose": "metadata_evidence", "metadata_excerpt": "This invented quotation is not provided by any source.",
    }])
    with pytest.raises(ValueError, match="metadata evidence excerpt must occur exactly"):
        validate_teaching_scene(scene, {"purpose": "practice"}, [], sources)
