"""Mounted PDF export and historical activity-report truth regressions."""
from datetime import datetime

import pytest

from app.api import transcripts
from tests.fixtures_quality_accounts import quality_accounts as _quality_accounts  # noqa: F401
from tests.fixtures_quality_accounts import headers_for, requires_db
from tests.test_transcript_pdf import _capture_pdf_text


def test_legacy_activity_report_preserves_references_without_invented_credit_or_truth_score():
    text = _capture_pdf_text(
        transcripts._build_pdf,
        student_id="synthetic",
        track_progress={"TRUTH_HISTORY": 3},
        mastered_standards=[
            {"track": "TRUTH_HISTORY", "standard_id": "HIST-1", "grade": "7",
             "text": "Recorded standard"},
        ],
        evidence_sources=[
            {"track": "TRUTH_HISTORY", "title": "Recorded & unverified source",
             "url": "https://example.test/reference"},
        ],
    )
    assert "10-TRACK ACTIVITY SUMMARY" in text
    assert "Journal Lessons Sealed" in text
    assert "Recorded & unverified source" in text
    assert "https://example.test/reference" in text
    assert "HIST-1" in text
    assert "CLOCK HOURS" not in text.upper()
    assert "1.5 hr" not in text
    assert "Truth Score" not in text
    assert "cosine similarity" not in text
    assert "not certify" in text


@requires_db
@pytest.mark.asyncio
async def test_mounted_transcript_export_uses_only_sealed_owned_awards_and_preserves_history(
    quality_accounts, monkeypatch,
):
    a = quality_accounts
    conn = a.conn
    ids = [a.learner, a.sibling]
    cases = [
        # suffix, transcript owner, scope owner, award owner, sealed, approved
        ("valid", a.learner, a.learner, a.learner, True, True),
        ("legacy", a.learner, a.learner, a.learner, True, False),
        ("unsealed", a.learner, a.learner, a.learner, False, True),
        ("bad-scope-owner", a.learner, a.sibling, a.learner, True, True),
        ("bad-transcript-owner", a.sibling, a.learner, a.learner, True, True),
        ("sibling", a.sibling, a.sibling, a.sibling, True, True),
    ]
    scope_ids = [f"scope-{a.learner}-{c[0]}" for c in cases]
    tr_ids = [f"transcript-{a.learner}-{c[0]}" for c in cases]
    seen = []
    actual_builder = transcripts.build_official_transcript_pdf

    def capture(**data):
        seen.append(data)
        return actual_builder(**data)

    monkeypatch.setattr(transcripts, "build_official_transcript_pdf", capture)
    try:
        for case, sid, tid in zip(cases, scope_ids, tr_ids, strict=True):
            name, transcript_owner, scope_owner, award_owner, sealed, approved = case
            await conn.execute(
                """
                INSERT INTO "TranscriptEntry"(id,"studentId","lessonId","courseTitle",track,
                    "creditHours","completedAt","sealedAt")
                VALUES($1,$2,$3,$4,'APPLIED_MATHEMATICS',0.125,$5,$6)
                """, tid, transcript_owner, tid, name,
                datetime(2026, 1, 1), datetime(2026, 1, 2) if sealed else None,
            )
            if approved:
                await conn.execute(
                    """
                    INSERT INTO "CourseScope"(id,"studentId",title,track,bucket,"creditUnits",
                        "skillIds",rationale,"createdBy")
                    VALUES($1,$2,$3,'APPLIED_MATHEMATICS','MATH_CORE',0.125,
                        ARRAY['synthetic-target'],'Synthetic isolated award fixture only',$4)
                    """, sid, scope_owner, name, a.parent,
                )
                await conn.execute(
                    """
                    INSERT INTO "CourseAward"("scopeId","studentId","approvedBy",snapshot,"transcriptId")
                    VALUES($1,$2,$3,'{}'::jsonb,$4)
                    """, sid, award_owner, a.parent, tid,
                )

        url = f"/brain/transcripts/{a.learner}/official/download"
        assert (await a.client.get(url)).status_code == 401
        assert (await a.client.get(url, headers=headers_for(a.sibling))).status_code == 403
        assert seen == []

        for path, actor in [
            (url, a.learner),
            (f"/transcripts/{a.learner}/official/download", a.parent),
        ]:
            result = await a.client.get(path, headers=headers_for(actor))
            assert result.status_code == 200, result.text
            assert result.headers["Content-Type"] == "application/pdf"
            assert result.headers["Cache-Control"] == "private, no-store"
            assert result.content.startswith(b"%PDF")
            data = seen[-1]
            assert data["student"]["id"] == a.learner
            assert data["transcript_entries"] == [{
                "courseTitle": "valid", "creditHours": 0.125, "gradeLetter": None,
                "completedAt": datetime(2026, 1, 1), "isApproved": True,
            }]

        # A parent gets the selected child's records, not all siblings' awards.
        result = await a.client.get(
            f"/brain/transcripts/{a.sibling}/official/download", headers=headers_for(a.parent),
        )
        assert result.status_code == 200
        assert [row["courseTitle"] for row in seen[-1]["transcript_entries"]] == ["sibling"]

        # Both learner and parent see the existing exact sealed ledger; only
        # the approved, owner-consistent award enters the course allocation.
        progress_url = f"/brain/transcripts/{a.learner}/osrhe-progress"
        assert (await a.client.get(progress_url)).status_code == 401
        assert (await a.client.get(progress_url, headers=headers_for(a.sibling))).status_code == 403
        for actor in [a.learner, a.parent]:
            progress = await a.client.get(progress_url, headers=headers_for(actor))
            assert progress.status_code == 200, progress.text
            assert progress.headers["Cache-Control"] == "private, no-store"
            payload = progress.json()
            assert payload["student_id"] == a.learner
            assert payload["total_credits"] == 0.375
            assert payload["approved_course_credits_by_bucket"] == {"MATH_CORE": 0.125}
            assert payload["graduation_status"] == "not_evaluated"
            assert payload["readiness_score"] is None
            assert all(value is None for value in payload["osrhe_core_status"].values())
        sibling = await a.client.get(f"/transcripts/{a.sibling}/osrhe-progress",
                                     headers=headers_for(a.parent))
        assert sibling.status_code == 200
        assert sibling.json()["total_credits"] == 0.25
        assert sibling.json()["approved_course_credits_by_bucket"] == {"MATH_CORE": 0.125}

        # An export never alters the existing ledger. Legacy history is not erased.
        history = await a.client.get(f"/brain/learning/transcript/{a.learner}",
                                     headers=headers_for(a.parent))
        assert history.status_code == 200, history.text
        assert "legacy" in {row["courseTitle"] for row in history.json()["entries"]}
        assert await conn.fetchval(
            'SELECT count(*) FROM "TranscriptEntry" WHERE "studentId"=ANY($1::text[])', ids,
        ) == len(cases)
        assert await conn.fetchval(
            'SELECT count(*) FROM "CourseAward" WHERE "studentId"=ANY($1::text[])', ids,
        ) == 5
    finally:
        await conn.execute('DELETE FROM "CourseAward" WHERE "scopeId"=ANY($1::text[])', scope_ids)
        await conn.execute('DELETE FROM "CourseScope" WHERE id=ANY($1::text[])', scope_ids)
        await conn.execute('DELETE FROM "TranscriptEntry" WHERE id=ANY($1::text[])', tr_ids)

