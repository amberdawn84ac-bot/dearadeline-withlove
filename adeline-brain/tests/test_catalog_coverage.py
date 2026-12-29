from app.services.catalog_coverage import coverage_report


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
