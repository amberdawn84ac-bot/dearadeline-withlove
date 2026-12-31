"""Historical source text is learner evidence, not provider-fabricated metadata."""
from copy import deepcopy

import pytest

from app.curriculum.classroom import Blueprint, Classroom, Scene, public_classroom
from app.curriculum.classroom_quality import validate_teaching_scene
from app.curriculum.scene_materials import MaterialDraft, available_sources, learner_source, resolve_materials
from tests.instructional_source_fixture import cherokee_records
from tests.test_classroom import blueprint, scene


EXPECTED = {
    "history:cherokee-laws-1828": (
        "The lands within the sovereign limits of the Cherokee Nation, as defined by treaties, are, and shall be, the common property of the nation.",
        "Article 1",
    ),
    "history:holston-treaty-1791": (
        "The United States solemnly guarantee to the Cherokee nation, all their lands not hereby ceded.",
        "Article VII",
    ),
}


def catalog():
    return available_sources(cherokee_records(), include_catalog=False)


def test_reviewed_passages_are_exact_separate_and_only_learner_visible():
    sources = catalog()
    original = deepcopy(sources)
    assert all("reviewed_excerpt" not in resource for resource in sources.values())
    for source_id, (expected_text, locator) in EXPECTED.items():
        source = sources[source_id]
        rendered = learner_source(source)
        excerpt = rendered["reviewed_excerpt"]
        assert excerpt["text"] == expected_text
        assert excerpt["locator"].startswith(locator)
        assert "public domain" in excerpt["rights_basis"]
        assert excerpt["reviewed_on"] == "2026-12-30"
        assert rendered["evidence_scope"] == "link_metadata"
        assert rendered["content"] == source["content"] != expected_text
        assert rendered["url"] == source["url"]
        assert rendered["source_claim_boundary"] == source["source_claim_boundary"]
    assert "reviewed_excerpt" not in learner_source(sources["history:jackson-removal-message-1830"])
    assert sources == original


@pytest.mark.parametrize("field", (
    "id", "url", "title", "creator_or_issuer", "source_date", "holding_institution",
    "source_identifier", "resource_type", "availability", "source_claim_boundary",
    "kind", "evidence_scope",
))
def test_mismatched_or_unreviewed_source_never_receives_historical_excerpt(field):
    source = catalog()["history:holston-treaty-1791"]
    source = {**source, field: None, "reviewed_excerpt": {"text": "Invented words"}}
    assert "reviewed_excerpt" not in learner_source(source)


def test_caller_supplied_excerpt_cannot_override_reviewed_words():
    records = cherokee_records()
    records[0]["reviewed_excerpt"] = {"text": "Invented historical quotation"}
    projected = available_sources(records, include_catalog=False)
    source = projected[records[0]["id"]]
    assert "reviewed_excerpt" not in source
    with_injected_excerpt = {**source, "reviewed_excerpt": records[0]["reviewed_excerpt"]}
    assert learner_source(with_injected_excerpt)["reviewed_excerpt"]["text"] == EXPECTED[source["id"]][0]


def test_original_excerpt_is_not_provider_metadata_evidence():
    source_id = "history:holston-treaty-1791"
    lesson = Scene(**{
        **scene(0),
        "source_uses": [{
            "source_id": source_id,
            "supports": "Identify the exact words supplied in the catalog description.",
            "evidence_purpose": "metadata_evidence",
            "metadata_excerpt": EXPECTED[source_id][0],
        }],
    })
    with pytest.raises(ValueError, match="metadata evidence excerpt must occur exactly"):
        validate_teaching_scene(lesson, {}, [], list(catalog().values()))


def test_material_resolution_attaches_excerpts_only_for_selected_sources():
    resolved = resolve_materials(MaterialDraft(source_ids=list(EXPECTED)), catalog())
    assert [material["reviewed_excerpt"]["text"] for material in resolved] == [
        quote for quote, _ in EXPECTED.values()
    ]
    assert len(resolved) == 2


def test_saved_classroom_projection_preserves_scene_and_separates_primary_passage():
    documents = [scene(i) for i in range(4)]
    documents[0]["source_uses"] = [
        {"source_id": identity, "supports": "Inspect the linked primary record before drawing a conclusion."}
        for identity in EXPECTED
    ]
    classroom = Classroom(blueprint=Blueprint(**blueprint()), scenes=[Scene(**doc) for doc in documents])
    saved = classroom.model_dump()
    learner = public_classroom(classroom, cherokee_records())
    resources = learner["scenes"][0]["resources"]
    assert [resource["reviewed_excerpt"]["text"] for resource in resources] == [
        quote for quote, _ in EXPECTED.values()
    ]
    assert all(resource["metadata_excerpt"] is None for resource in resources)
    assert all(resource["evidence_purpose"] == "inspect_source" for resource in resources)
    assert learner["scenes"][1]["resources"] == []
    assert "answer" not in learner["scenes"][3]["question"]
    assert classroom.model_dump() == saved
