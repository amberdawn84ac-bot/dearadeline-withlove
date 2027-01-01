"""Mounted read-only portfolio export through canonical academic records."""
import json

import pytest

from app.api import activities, journal
from app.curriculum.classroom import CLASSROOM_VERSION
from app.services import portfolio_generator, portfolio_records
from tests.fixtures_quality_accounts import quality_accounts as _quality_accounts  # noqa: F401
from tests.fixtures_quality_accounts import headers_for, requires_db


@requires_db
@pytest.mark.asyncio
async def test_portfolio_pdf_includes_owner_records_and_never_signs_private_links(
    quality_accounts, monkeypatch,
):
    a = quality_accounts
    conn = a.conn
    book = f"book-{a.learner}"
    classroom = f"classroom-{a.learner}"
    note_id = f"note-{a.learner}"
    activity_id = f"activity-{a.learner}"
    legacy_id = f"legacy-{a.learner}"
    owners = [a.learner, a.sibling]
    seen = []

    builder = portfolio_generator.build_mastery_portfolio_pdf

    def capture(student, items):
        seen.append((student, items))
        return builder(student, items)

    async def never_sign(*args, **kwargs):
        pytest.fail("An offline portfolio must not sign private attachment links")

    monkeypatch.setattr(portfolio_generator, "build_mastery_portfolio_pdf", capture)
    monkeypatch.setattr(journal, "get_evidence_url", never_sign)
    monkeypatch.setattr(activities, "get_evidence_url", never_sign)
    try:
        for uid, title in [(a.learner, "Journal & project <original>"), (a.sibling, "Sibling secret")]:
            sources = [
                {"type": "artifact", "title": title, "url": "evidence-key://private-journal-key"},
                {"type": "learner_reflection", "content": f"Reflection {title}"},
            ]
            await conn.execute(
                """INSERT INTO student_journal (student_id, lesson_id, track, completed_blocks,
                    sources_json, sealed_at) VALUES ($1,$2,'CREATION_SCIENCE',3,$3,'2026-04-03T00:00:00Z')""",
                uid, f"project-{uid}", json.dumps(sources),
            )
        meta = {"responses": {"scene1": {"feedback": {"submission_key": note_id}}}}
        await conn.execute(
            """INSERT INTO "StudentExperience"(id,"studentId","planItemId","canonicalSlug",
                title,track,status,"metadataJson","updatedAt")
                VALUES($1,$2,$3,'synthetic-classroom','Classroom skill','APPLIED_MATHEMATICS',
                       'ready',$4::jsonb,now())""",
            classroom, a.learner, f"{CLASSROOM_VERSION}:synthetic", json.dumps(meta),
        )
        for uid, attempt_id, lesson_id, kind, content in [
            (a.learner, note_id, classroom, "note",
             {"scene_id":"scene1", "portfolio_title":"Classroom portfolio note", "text":"Original note"}),
            (a.learner, f"response-{a.learner}", classroom, "response",
             {"scene_id":"scene2", "text":"Other classroom response"}),
            (a.sibling, f"bad-owner-{a.sibling}", classroom, "response",
             {"scene_id":"scene2", "text":"Sibling secret"}),
            (a.learner, activity_id, activity_id, "real_world_action",
             {"title":"Everyday gardening", "track":"HOMESTEADING",
              "text":"Garden reflection", "activity_date":"2026-04-03", "credit_type":"ELECTIVE"}),
        ]:
            await conn.execute(
                """INSERT INTO "EvidenceAttempt"(id,"studentId","canonicalSlug","canonicalRevision",
                    "lessonId",kind,content,"submissionKey") VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$1)""",
                attempt_id, uid, "everyday-learning" if kind == "real_world_action" else "synthetic-classroom",
                "" if kind == "real_world_action" else CLASSROOM_VERSION, lesson_id, kind, json.dumps(content),
            )
        review = {"message": "Review recorded", "findings": [{"next_step": "Measure again"}]}
        await conn.execute(
            """INSERT INTO "ClassroomAssessment"("attemptId","studentId",status,review)
                VALUES($1,$2,'reviewed',$3::jsonb)""", note_id, a.learner, json.dumps(review),
        )
        await conn.execute(
            """INSERT INTO "ActivityEvidence"(id,"studentId","activityId","fileUrl","contentType")
                VALUES($1,$2,$3,'private-activity-key','image/png')""",
            f"attachment-{activity_id}", a.learner, activity_id,
        )
        await conn.execute(
            """INSERT INTO "TranscriptEntry"(id,"studentId","lessonId","courseTitle",track,
                "creditHours","completedAt","sealedAt")
                VALUES($1,$2,$3,'Historic garden record','HOMESTEADING',0.125,'2026-04-03T00:00:00Z','2026-04-03T00:00:00Z')""",
            legacy_id, a.learner, f"activity-{legacy_id}",
        )
        await conn.execute(
            """INSERT INTO "Book"(id,title,author,track,"updatedAt")
                VALUES($1,'Synthetic source','Synthetic author','ENGLISH_LITERATURE',now())""", book,
        )
        for uid, message in [(a.learner, "Reading reflection"), (a.sibling, "Sibling secret")]:
            await conn.execute(
                """INSERT INTO "ReadingSession"(id,"studentId","bookId",status,"completedAt",
                    "minutesRead","studentReflection","updatedAt")
                    VALUES($1,$2,$3,'finished','2026-04-03T00:00:00Z',25,$4,now())""",
                f"reading-{uid}", uid, book, message,
            )
        path = f"/brain/transcripts/{a.learner}/portfolio/download"
        assert (await a.client.get(path)).status_code == 401
        assert (await a.client.get(path, headers=headers_for(a.sibling))).status_code == 403
        assert not seen
        for actor in [a.learner, a.parent]:
            response = await a.client.get(path, headers=headers_for(actor))
            assert response.status_code == 200, response.text
            assert response.content.startswith(b"%PDF")
            assert response.headers["Cache-Control"] == "private, no-store"
            student, records = seen[-1]
            assert student["id"] == a.learner
            assert len(records) == 6
            by_title = {row["title"]: row for row in records}
            assert by_title["Journal & project <original>"]["attachmentCount"] == 1
            assert by_title["Classroom portfolio note"]["reviewMessage"] == "Review recorded"
            assert by_title["Classroom portfolio note"]["nextSteps"] == ["Measure again"]
            assert by_title["Classroom skill"]["description"] == "Other classroom response"
            assert by_title["Everyday gardening"]["attachmentCount"] == 1
            assert "credit is separate" in by_title["Everyday gardening"]["status"]
            assert "0.125" in by_title["Historic garden record"]["impact"]
            assert by_title["Read: Synthetic source by Synthetic author"]["description"] == "Reading reflection"
            assert "private-journal-key" not in repr(records)
            assert "private-activity-key" not in repr(records)
            assert "Sibling secret" not in repr(records)
        assert await conn.fetchval('SELECT count(*) FROM "EvidenceAttempt" WHERE "studentId"=ANY($1::text[])', owners) == 4
        assert await conn.fetchval('SELECT count(*) FROM "TranscriptEntry" WHERE "studentId"=$1', a.learner) == 1

        async def failed_read(*args):
            raise RuntimeError("Synthetic required source read failed")

        monkeypatch.setattr(portfolio_records, "collect_portfolio_records", failed_read)
        response = await a.client.get(path, headers=headers_for(a.parent))
        assert response.status_code == 500
        assert not response.content.startswith(b"%PDF")
    finally:
        await conn.execute('DELETE FROM "ClassroomAssessment" WHERE "studentId"=ANY($1::text[])', owners)
        await conn.execute('DELETE FROM "ActivityEvidence" WHERE "studentId"=ANY($1::text[])', owners)
        # The quality_accounts fixture asserts test mode and a local disposable
        # CI database. Temporarily suspend only user triggers during fixture
        # teardown; the transaction restores them even if the cleanup fails.
        # Application requests above always run with append-only enforcement.
        async with conn.transaction():
            await conn.execute('ALTER TABLE "EvidenceAttempt" DISABLE TRIGGER USER')
            await conn.execute('DELETE FROM "EvidenceAttempt" WHERE "studentId"=ANY($1::text[])', owners)
            await conn.execute('ALTER TABLE "EvidenceAttempt" ENABLE TRIGGER USER')
        await conn.execute('DELETE FROM "StudentExperience" WHERE "studentId"=ANY($1::text[])', owners)
        await conn.execute('DELETE FROM "TranscriptEntry" WHERE "studentId"=ANY($1::text[])', owners)
        await conn.execute('DELETE FROM "ReadingSession" WHERE "studentId"=ANY($1::text[])', owners)
        await conn.execute('DELETE FROM "Book" WHERE id=$1', book)
