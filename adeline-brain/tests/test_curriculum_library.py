"""Curriculum library uses actual assignable entries, not generated titles or invented skills."""
from app.services.curriculum_library import (
    TRACK_NAMES, catalog_page, filter_catalog, library_item_id, prepare_rows,
)


def standard(ident, description, grade=5, status="VERIFIED_IDENTITY", terminal=True, **overrides):
    return dict(id=ident, description=description, track="CREATION_SCIENCE",
                subject="Science", grade=grade, strand="PS3", grade_band="3-5",
                lane="science:5:PS3", ordinal=1, review_status=status,
                terminal=terminal, source_title="Published standards",
                source_url="https://example.test/standards", source_version="2020",
                **overrides)


def test_contents_excludes_unassignable_and_keeps_real_identifiers():
    rows = prepare_rows([
        standard("actual-energy", "Explain the transfer of energy."),
        standard("actual-energy", "Duplicate"),
        standard("container", "Energy", terminal=False),
        standard("historic", "Energy", status="LEGACY"),
        standard("support", "Energy", status="SUPPORT"),
        standard("subskill", "Compare sources of energy", status="VERIFIED_SUBSKILL"),
        standard("context", "Use energy wisely", status="CONTEXTUAL"),
        standard("young", "Observe energy", grade=-1),
    ], [dict(id="local-farm", title="Farm energy", description="Study energy on the farm",
             track="HOMESTEADING", grade_band="35", standard_code=None)])
    assert {row["id"] for row in rows} == {"actual-energy", "subskill", "context", "young", "local-farm"}
    contents = catalog_page(rows, None, "", "", "", 1, 24)
    assert [track["id"] for track in contents["tracks"]] == list(TRACK_NAMES)
    assert contents["catalog_count"] == 5 and contents["items"] == []
    chapter = catalog_page(rows, 5, "ENERGY", "CREATION_SCIENCE", "Energy", 1, 1)
    assert chapter["match_count"] == 2
    second = catalog_page(rows, 5, "energy", "CREATION_SCIENCE", "Energy", 2, 1)
    assert chapter["items"][0]["id"] != second["items"][0]["id"]
    entry = next(item for item in chapter["items"] + second["items"] if item["id"] == "actual-energy")
    assert entry["item_id"] == library_item_id("actual-energy")
    assert entry["source_url"] == "https://example.test/standards"
    assert "progress" not in entry and "saved_lesson" not in entry
    assert [r["id"] for r in filter_catalog(rows, -1, "energy")] == ["young"]
    assert [r["id"] for r in filter_catalog(rows, 4, "farm energy")] == ["local-farm"]
    assert filter_catalog(rows, 6, "farm energy") == []
