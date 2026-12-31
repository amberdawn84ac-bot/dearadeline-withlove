from app.services.catalog_coverage import coverage_report, compare_source_baseline, shipped_source_baseline


def standard(grade, status, *, valid_source=True, terminal=True, track="CREATION_SCIENCE"):
    return {"track": track, "grade": grade, "terminal": terminal, "review_status": status,
            "source_title": "Published", "source_url": "https://example.test" if valid_source else "",
            "source_version": "2020"}


def test_matrix_keeps_published_local_unmapped_and_source_gaps_separate():
    report = coverage_report([
        standard(5, "VERIFIED_IDENTITY"),
        standard(5, "VERIFIED_SUBSKILL", valid_source=False),
        standard(5, "CONTEXTUAL"),
        standard(5, "LEGACY"),
        standard(5, "VERIFIED_IDENTITY", terminal=False),
        standard(99, "VERIFIED_IDENTITY"),
        standard(-1, "VERIFIED_IDENTITY"),
    ], [
        {"track":"CREATION_SCIENCE", "grade_band":"3-5"},
        {"track":"CREATION_SCIENCE", "grade_band":""},
    ], 2)
    assert len(report["tracks"]) == 10
    assert all(len(t["grades"]) == 14 for t in report["tracks"])
    science = report["tracks"][0]
    grade5 = next(g for g in science["grades"] if g["grade"] == 5)
    assert grade5 == {"grade":5,"label":"Grade 5","published":1,"subskills":1,"contextual":1,
                      "local":1,"not_assignable":1,"missing_source_metadata":1,"no_allocated_objective":False}
    assert next(g for g in science["grades"] if g["grade"] == 6)["no_allocated_objective"]
    assert science["grades"][0]["published"] == 1
    assert science["flexible_concepts"] == 1
    assert report["nonterminal_containers"] == 1
    assert report["dangling_reviewed_edges"] == 2
    assert report["unallocated_or_unknown_track"] == {"standards":1}
    assert "not proof" in report["scope"]


def test_source_baseline_matches_exact_ids_without_count_substitution():
    expected = {k: {"subject":"Science","grade":5,"track":"CREATION_SCIENCE"} for k in ("present","missing","changed")}
    rows = [{"id":"present", **standard(5, "VERIFIED_IDENTITY")},
            {"id":"changed", **standard(6, "VERIFIED_IDENTITY")},
            {"id":"unrelated", **standard(5, "VERIFIED_IDENTITY")}]
    report = compare_source_baseline(expected, rows)
    assert report["expected"] == 3 and report["present"] == 2 and report["missing"] == 1
    assert report["sample_missing_ids"] == ["missing"]
    assert report["sample_changed_ids"] == ["changed"]
    assert report["allocation_differences"] == 1
    assert not compare_source_baseline({}, rows)["available"]


def test_source_baseline_distinguishes_presence_from_assignability_and_provenance():
    identities = ("ready", "subskill", "contextual", "source-gap", "pending", "container", "wrong-grade", "wrong-track", "missing")
    expected = {k: {"subject":"Science","grade":5,"track":"CREATION_SCIENCE"} for k in identities}
    rows = [
        {"id":"ready", **standard(5, "VERIFIED_IDENTITY")},
        {"id":"subskill", **standard(5, "VERIFIED_SUBSKILL")},
        {"id":"contextual", **standard(5, "CONTEXTUAL")},
        {"id":"source-gap", **standard(5, "VERIFIED_IDENTITY", valid_source=False)},
        {"id":"pending", **standard(5, "LEGACY")},
        {"id":"container", **standard(5, "VERIFIED_IDENTITY", terminal=False)},
        {"id":"wrong-grade", **standard(99, "VERIFIED_IDENTITY")},
        {"id":"wrong-track", **standard(5, "VERIFIED_IDENTITY", track="UNKNOWN")},
        {"id":"unrelated", **standard(5, "VERIFIED_IDENTITY")},
    ]
    report = compare_source_baseline(expected, rows)
    assert report["present"] == 8 and report["missing"] == 1
    assert report["allocation_differences"] == 2
    assert report["present_status"] == {
        "nonterminal": 1, "invalid_allocation": 2, "not_assignable": 1,
        "assignable_missing_source_metadata": 1, "assignable_with_source_metadata": 3,
    }
    assert sum(report["present_status"].values()) == report["present"]
    assert report["sample_present_status_ids"] == {
        "invalid_allocation": ["wrong-grade", "wrong-track"],
        "not_assignable": ["pending"],
        "assignable_missing_source_metadata": ["source-gap"],
    }
    assert "graduation eligibility" in report["scope"]


def test_shipped_baseline_is_source_anchored_and_uses_ten_track_catalog():
    baseline = shipped_source_baseline()
    assert len(baseline) > 1000
    assert all(len(row["sha256"]) == 64 for row in baseline.values())
    assert {"Mathematics","Science","English Language Arts","Social Studies","Health"} <= {row["subject"] for row in baseline.values()}
