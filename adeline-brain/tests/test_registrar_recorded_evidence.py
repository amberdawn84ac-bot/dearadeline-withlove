"""Admin report regressions: recorded evidence must not become invented credit."""
import unittest
import shutil
from pathlib import Path

from fastapi import HTTPException

from app.api.registrar_reports import get_graduation_readiness, get_transcript_translation


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def one(self):
        assert len(self.rows) == 1
        return self.rows[0]

    def scalar_one_or_none(self):
        return next(iter(self.rows[0].values())) if self.rows else None

    def __iter__(self):
        return iter(self.rows)


class _ReadOnlyDB:
    def __init__(self, summary=None, courses=(), exists=True):
        self.summary = summary
        self.courses = courses
        self.exists = exists
        self.calls = []

    async def execute(self, statement, params):
        query = str(statement)
        self.calls.append(query)
        assert params == {"student_id": "synthetic-learner"}
        assert query.lstrip().startswith(("SELECT", "WITH mastery AS"))
        if 'FROM "User"' in query:
            assert "role='STUDENT'" in query
            return _Result([{"exists": 1}] if self.exists else [])
        assert '"sealedAt" IS NOT NULL' in query
        if 'FROM "CourseAward"' in query:
            assert 's."studentId"=a."studentId"' in query
            assert 't."studentId"=a."studentId"' in query
            assert 'a."studentId"=:student_id' in query
            return _Result(self.courses)
        assert 'FROM "StandardMastery"' in query
        assert 'FROM "TranscriptEntry"' in query
        assert query.count('"studentId"=:student_id') == 2
        assert self.summary is not None
        return _Result([self.summary])


def _course(**changes):
    return {"title": "Recorded parent-approved course", "track": "HEALTH_NATUROPATHY",
            "oas_codes": ["HEALTH_G0_1.HR.2.1"], "credit_hours": 0.5,
            "grade_letter": None, "bucket": "ELECTIVES", "rationale": "Recorded scope rationale", **changes}


class RegistrarEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_perfect_observed_mastery_cannot_establish_graduation(self):
        db = _ReadOnlyDB({"recorded": 10, "mastered": 10, "total_credits": 0})
        report = await get_graduation_readiness("synthetic-learner", db)
        assert report.oas_saturation == 100
        assert report.oas_record_count == report.oas_mastered_record_count == 10
        assert report.total_credits == 0
        assert report.approved_course_credits_by_bucket == {}
        assert report.graduation_status == "not_evaluated"
        assert report.readiness_score is None
        assert all(getattr(report.osrhe_core_status, key) is None
                   for key in ("english", "math", "lab_science", "social_studies"))
        assert "not been evaluated" in report.recommendations[0]

    async def test_recorded_credits_and_approved_bucket_totals_are_distinct(self):
        db = _ReadOnlyDB({"recorded": 0, "mastered": 0, "total_credits": 7.25},
                         [_course(), _course(title="Second recorded course", credit_hours=1.25)])
        report = await get_graduation_readiness("synthetic-learner", db)
        assert report.oas_record_count == 0
        assert report.oas_saturation == 0
        assert report.total_credits == 7.25
        assert report.approved_course_credits_by_bucket == {"ELECTIVES": 1.75}
        assert report.graduation_status == "not_evaluated"
        assert report.readiness_score is None

    async def test_translation_preserves_records_without_invented_courses_or_grades(self):
        db = _ReadOnlyDB(courses=[_course(), _course(title="Graded recorded course", grade_letter="B")])
        report = await get_transcript_translation("synthetic-learner", "oklahoma_college_prep", db)
        assert report.profile == "oklahoma_college_prep"
        assert report.translation_status == "not_evaluated"
        assert report.courses == []
        assert report.total_credits is None
        assert report.osrhe_core_compliant is None
        assert report.recorded_course_credits == 1
        assert report.recorded_courses[0].oas_codes == ["HEALTH_G0_1.HR.2.1"]
        assert report.recorded_courses[0].grade_letter is None
        assert report.recorded_courses[1].grade_letter == "B"
        assert len(db.calls) == 2  # Student existence and record query only; no inferred equivalency.

    async def test_unknown_student_is_not_a_successful_empty_report(self):
        db = _ReadOnlyDB(exists=False)
        with self.assertRaises(HTTPException) as readiness:
            await get_graduation_readiness("synthetic-learner", db)
        assert readiness.exception.status_code == 404
        with self.assertRaises(HTTPException) as translation:
            await get_transcript_translation("synthetic-learner", "oklahoma_college_prep", db)
        assert translation.exception.status_code == 404

    async def test_database_failure_does_not_create_empty_successful_report(self):
        class UnavailableDB:
            async def execute(self, *args, **kwargs):
                raise RuntimeError("synthetic outage")

        with self.assertRaises(HTTPException) as readiness:
            await get_graduation_readiness("synthetic-learner", UnavailableDB())
        assert readiness.exception.status_code == 500
        with self.assertRaises(HTTPException) as translation:
            await get_transcript_translation("synthetic-learner", "oklahoma_college_prep", UnavailableDB())
        assert translation.exception.status_code == 500

    async def test_disposable_postgres_filters_unsealed_and_cross_student_rows(self):
        root = Path(__file__).resolve().parents[2]
        if not shutil.which("node") or not (root / "node_modules/@electric-sql/pglite").exists():
            self.skipTest("Run pnpm install for the PostgreSQL integration engine")
        from tests.test_learning_loop import DB

        bridge = DB()
        try:
            bridge.query('''
                CREATE TYPE "Track" AS ENUM ('HEALTH_NATUROPATHY');
                CREATE TYPE "UserRole" AS ENUM ('STUDENT','PARENT','ADMIN');
                CREATE TYPE "GradeLetter" AS ENUM ('B');
                CREATE TYPE "OASProficiencyLevel" AS ENUM ('DEVELOPING','APPROACHING','UNDERSTANDING','EXTENDING');
                CREATE TABLE "User"(id text PRIMARY KEY, role "UserRole");
                CREATE TABLE "StandardMastery"("studentId" text,proficiency "OASProficiencyLevel");
                CREATE TABLE "TranscriptEntry"(id text PRIMARY KEY,"studentId" text,"courseTitle" text,
                    track "Track","oasStandards" text[],"creditHours" float,"gradeLetter" "GradeLetter","sealedAt" timestamp);
                CREATE TABLE "CourseScope"(id text PRIMARY KEY,"studentId" text,bucket text,rationale text);
                CREATE TABLE "CourseAward"("scopeId" text PRIMARY KEY,"studentId" text,"transcriptId" text UNIQUE,"approvedAt" timestamp);
                INSERT INTO "User" VALUES ('synthetic-learner','STUDENT'),('empty','STUDENT'),('other','STUDENT'),('parent','PARENT');
                INSERT INTO "StandardMastery" VALUES ('synthetic-learner','UNDERSTANDING'),('synthetic-learner','APPROACHING'),('other','EXTENDING');
                INSERT INTO "TranscriptEntry" VALUES
                    ('own','synthetic-learner','Actual award','HEALTH_NATUROPATHY',ARRAY['HEALTH_G0_1.HR.2.1'],0.5,NULL,NOW()),
                    ('legacy','synthetic-learner','Legacy sealed','HEALTH_NATUROPATHY',ARRAY[]::text[],3,NULL,NOW()),
                    ('draft','synthetic-learner','Unsealed draft','HEALTH_NATUROPATHY',ARRAY[]::text[],99,NULL,NULL),
                    ('foreign','other','Foreign sealed','HEALTH_NATUROPATHY',ARRAY[]::text[],100,'B',NOW());
                INSERT INTO "CourseScope" VALUES ('s1','synthetic-learner','ELECTIVES','Recorded rationale'),
                    ('s2','other','ELECTIVES','Wrong scope owner'),('s3','synthetic-learner','ELECTIVES','Wrong transcript owner'),
                    ('s4','synthetic-learner','ELECTIVES','Unsealed course');
                INSERT INTO "CourseAward" VALUES ('s1','synthetic-learner','own',NOW()),
                    ('s2','synthetic-learner','legacy',NOW()),('s3','synthetic-learner','foreign',NOW()),
                    ('s4','synthetic-learner','draft',NOW());
            ''', exec=True)

            class Session:
                async def execute(self, statement, params):
                    return _Result(bridge.query(str(statement).replace(':student_id', '$1'), [params['student_id']]))

            session = Session()
            report = await get_graduation_readiness('synthetic-learner', session)
            assert report.oas_record_count == 2 and report.oas_saturation == 50
            assert report.total_credits == 3.5
            assert report.approved_course_credits_by_bucket == {'ELECTIVES': 0.5}
            translated = await get_transcript_translation('synthetic-learner', 'oklahoma_college_prep', session)
            assert [course.title for course in translated.recorded_courses] == ['Actual award']
            assert translated.recorded_courses[0].grade_letter is None
            assert translated.courses == [] and translated.total_credits is None
            empty = await get_graduation_readiness('empty', session)
            assert empty.oas_record_count == 0 and empty.total_credits == 0
            assert empty.graduation_status == 'not_evaluated'
            for student in ('missing', 'parent'):
                with self.assertRaises(HTTPException) as error:
                    await get_graduation_readiness(student, session)
                assert error.exception.status_code == 404
        finally:
            bridge.process.terminate()
            bridge.process.wait(timeout=10)
