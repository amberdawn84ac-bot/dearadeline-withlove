"""
Registrar Reports API - /api/registrar/reports endpoints
Provides reading progress analytics, OAS standards tracking, and graduation readiness reports.
"""
import logging
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime

import asyncpg
from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.schemas.api_models import UserRole
from app.api.middleware import require_role
from app.config import POSTGRES_DSN as _DSN
from app.connections.postgres import get_db_session
from app.services.standards_mapper import StandardsMapper

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/registrar/reports", tags=["registrar-reports"])

# Pydantic models for responses
class ReadingProgressStats(BaseModel):
    studentId: str
    studentName: str
    gradeLevel: str
    booksCompleted: int
    averageReadingLevel: float
    totalReadingMinutes: int
    adaptiveLexileMin: int
    adaptiveLexileMax: int
    confidenceScore: float
    lastRecommendationDate: Optional[datetime]

class GradeLevelStats(BaseModel):
    gradeLevel: str
    totalStudents: int
    studentsWithRecommendations: int
    averageBooksCompleted: float
    averageReadingLevel: float
    averageConfidenceScore: float

class RecommendationAnalytics(BaseModel):
    totalRecommendations: int
    uniqueStudentsRecommended: int
    averageBooksPerRecommendation: float
    mostRecommendedTracks: List[Dict[str, Any]]
    adaptiveLevelDistribution: Dict[str, int]

# Database connection helper
async def _get_conn():
    """Get database connection."""
    return await asyncpg.connect(_DSN)

@router.get(
    "/reading-progress",
    response_model=List[ReadingProgressStats],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def get_reading_progress_report(
    grade_level: Optional[str] = Query(None, description="Filter by grade level"),
    days_since_last_recommendation: Optional[int] = Query(None, description="Filter students with no recommendations in X days"),
) -> List[ReadingProgressStats]:
    """
    Get comprehensive reading progress report for all students.
    
    Query Parameters:
    - grade_level: Filter by specific grade level (optional)
    - days_since_last_recommendation: Filter students who haven't received recommendations in X days (optional)
    
    Returns:
    - List of student reading progress statistics including adaptive levels and confidence scores
    """
    conn = await _get_conn()
    try:
        # Build base query
        query = """
        SELECT 
            u.id as "studentId",
            u.name as "studentName", 
            u."gradeLevel",
            COUNT(CASE WHEN rs.status = 'finished' THEN 1 END) as "booksCompleted",
            AVG(b.lexile_level) as "averageReadingLevel",
            COALESCE(SUM(rs."minutesRead"), 0) as "totalReadingMinutes",
            MAX(rrl."adaptiveLexileMin") as "adaptiveLexileMin",
            MAX(rrl."adaptiveLexileMax") as "adaptiveLexileMax",
            MAX(rrl."confidenceScore") as "confidenceScore",
            MAX(rrl."recommendationDate") as "lastRecommendationDate"
        FROM "User" u
        LEFT JOIN "ReadingSession" rs ON u.id = rs."studentId"
        LEFT JOIN "Book" b ON rs."bookId" = b.id AND rs.status = 'finished'
        LEFT JOIN "ReadingRecommendationsLog" rrl ON u.id = rrl."studentId"
        WHERE u.role = 'STUDENT'
        """
        
        params = []
        param_count = 0
        
        # Add grade level filter if specified
        if grade_level:
            param_count += 1
            query += f' AND u."gradeLevel" = ${param_count}'
            params.append(grade_level)
        
        # Add days since last recommendation filter if specified
        if days_since_last_recommendation:
            param_count += 1
            query += f' AND (rrl."recommendationDate" < NOW() - INTERVAL \'1 day\' * ${param_count} OR rrl."recommendationDate" IS NULL)'
            params.append(days_since_last_recommendation)
        
        query += """
        GROUP BY u.id, u.name, u."gradeLevel"
        ORDER BY u."gradeLevel", u.name
        """
        
        rows = await conn.fetch(query, *params)
        
        # Convert to response models
        progress_stats = []
        for row in rows:
            stats = ReadingProgressStats(
                studentId=row["studentId"],
                studentName=row["studentName"] or "Unknown",
                gradeLevel=row["gradeLevel"] or "Unknown",
                booksCompleted=row["booksCompleted"] or 0,
                averageReadingLevel=float(row["averageReadingLevel"] or 0),
                totalReadingMinutes=row["totalReadingMinutes"] or 0,
                adaptiveLexileMin=row["adaptiveLexileMin"] or 0,
                adaptiveLexileMax=row["adaptiveLexileMax"] or 0,
                confidenceScore=float(row["confidenceScore"] or 0),
                lastRecommendationDate=row["lastRecommendationDate"],
            )
            progress_stats.append(stats)
        
        logger.info(f"[Registrar] Generated reading progress report for {len(progress_stats)} students")
        return progress_stats
        
    except Exception as e:
        logger.error(f"[Registrar] Failed to generate reading progress report: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate report")
    finally:
        await conn.close()

@router.get(
    "/grade-level-stats",
    response_model=List[GradeLevelStats],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def get_grade_level_stats() -> List[GradeLevelStats]:
    """
    Get reading statistics aggregated by grade level.
    
    Returns:
    - List of grade-level statistics including completion rates and adaptive reading levels
    """
    conn = await _get_conn()
    try:
        rows = await conn.fetch("""
        SELECT 
            u."gradeLevel",
            COUNT(*) as "totalStudents",
            COUNT(DISTINCT rrl."studentId") as "studentsWithRecommendations",
            AVG(CASE WHEN rs.status = 'finished' THEN 1 ELSE 0 END) as "averageBooksCompleted",
            AVG(b.lexile_level) as "averageReadingLevel",
            AVG(rrl."confidenceScore") as "averageConfidenceScore"
        FROM "User" u
        LEFT JOIN "ReadingSession" rs ON u.id = rs."studentId"
        LEFT JOIN "Book" b ON rs."bookId" = b.id AND rs.status = 'finished'
        LEFT JOIN "ReadingRecommendationsLog" rrl ON u.id = rrl."studentId"
        WHERE u.role = 'STUDENT' AND u."gradeLevel" IS NOT NULL
        GROUP BY u."gradeLevel"
        ORDER BY u."gradeLevel"
        """)
        
        grade_stats = []
        for row in rows:
            stats = GradeLevelStats(
                gradeLevel=row["gradeLevel"] or "Unknown",
                totalStudents=row["totalStudents"] or 0,
                studentsWithRecommendations=row["studentsWithRecommendations"] or 0,
                averageBooksCompleted=float(row["averageBooksCompleted"] or 0),
                averageReadingLevel=float(row["averageReadingLevel"] or 0),
                averageConfidenceScore=float(row["averageConfidenceScore"] or 0),
            )
            grade_stats.append(stats)
        
        logger.info(f"[Registrar] Generated grade level stats for {len(grade_stats)} grades")
        return grade_stats
        
    except Exception as e:
        logger.error(f"[Registrar] Failed to generate grade level stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate grade stats")
    finally:
        await conn.close()

@router.get(
    "/recommendation-analytics",
    response_model=RecommendationAnalytics,
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def get_recommendation_analytics(
    days_back: int = Query(30, description="Number of days to analyze"),
) -> RecommendationAnalytics:
    """
    Get analytics about book recommendations for registrar oversight.
    
    Query Parameters:
    - days_back: Number of days to look back for analysis (default: 30)
    
    Returns:
    - Comprehensive analytics about recommendations, tracks, and adaptive levels
    """
    conn = await _get_conn()
    try:
        # Get overall recommendation stats
        overall_stats = await conn.fetchrow("""
        SELECT 
            COUNT(*) as "totalRecommendations",
            COUNT(DISTINCT "studentId") as "uniqueStudentsRecommended",
            AVG(array_length("recommendedBookIds", 1)) as "averageBooksPerRecommendation"
        FROM "ReadingRecommendationsLog" 
        WHERE "recommendationDate" >= NOW() - INTERVAL '1 day' * $1
        """, days_back)
        
        # Get most recommended tracks
        track_stats = await conn.fetch("""
        SELECT 
            b.track,
            COUNT(*) as "recommendationCount"
        FROM "ReadingRecommendationsLog" rrl
        JOIN unnest(rrl."recommendedBookIds") as book_id ON true
        JOIN "Book" b ON book_id = b.id
        WHERE rrl."recommendationDate" >= NOW() - INTERVAL '1 day' * $1
        GROUP BY b.track
        ORDER BY "recommendationCount" DESC
        LIMIT 10
        """, days_back)
        
        # Get adaptive level distribution
        level_dist = await conn.fetch("""
        SELECT 
            CASE 
                WHEN "adaptiveLexileMin" < 300 THEN 'Emerging (K-2)'
                WHEN "adaptiveLexileMin" < 600 THEN 'Developing (3-5)'
                WHEN "adaptiveLexileMin" < 900 THEN 'Expanding (6-8)'
                ELSE 'Mastering (9-12)'
            END as "levelCategory",
            COUNT(*) as "count"
        FROM "ReadingRecommendationsLog" 
        WHERE "recommendationDate" >= NOW() - INTERVAL '1 day' * $1
        GROUP BY "levelCategory"
        ORDER BY "count" DESC
        """, days_back)
        
        # Build response
        analytics = RecommendationAnalytics(
            totalRecommendations=overall_stats["totalRecommendations"] or 0,
            uniqueStudentsRecommended=overall_stats["uniqueStudentsRecommended"] or 0,
            averageBooksPerRecommendation=float(overall_stats["averageBooksPerRecommendation"] or 0),
            mostRecommendedTracks=[
                {"track": row["track"], "count": row["recommendationCount"]} 
                for row in track_stats
            ],
            adaptiveLevelDistribution={
                row["levelCategory"]: row["count"] for row in level_dist
            },
        )
        
        logger.info(f"[Registrar] Generated recommendation analytics for {days_back} days")
        return analytics
        
    except Exception as e:
        logger.error(f"[Registrar] Failed to generate recommendation analytics: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate analytics")
    finally:
        await conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
# OAS Standards Progress & Graduation Readiness (Cached)
# ═══════════════════════════════════════════════════════════════════════════════

class OASSubjectProgress(BaseModel):
    """OAS standards progress for a single subject."""
    subject: str
    total_standards: int
    developing: int
    approaching: int
    understanding: int
    extending: int
    saturation_percentage: float


class OASStandardsProgress(BaseModel):
    """Student's OAS standards mastery progress."""
    student_id: str
    by_subject: list[OASSubjectProgress]
    total_standards: int
    mastered_standards: int
    overall_saturation: float
    last_updated: datetime


class OSRHECoreStatus(BaseModel):
    """Deprecated compatibility fields: external compliance is not evaluated."""
    english: Optional[float] = None
    math: Optional[float] = None
    lab_science: Optional[float] = None
    social_studies: Optional[float] = None


class GraduationReadiness(BaseModel):
    """Recorded academic evidence, not an external graduation determination."""
    student_id: str
    osrhe_core_status: OSRHECoreStatus
    total_credits: float
    oas_saturation: float
    oas_record_count: int
    oas_mastered_record_count: int
    approved_course_credits_by_bucket: Dict[str, float]
    readiness_score: Optional[float] = None
    graduation_status: Literal["not_evaluated"] = "not_evaluated"
    scope: str
    recommendations: list[str]
    last_updated: datetime


class RecordedCourse(BaseModel):
    """An actual parent-approved, sealed course record; no external equivalency."""
    title: str
    track: str
    oas_codes: list[str]
    credit_hours: float
    grade_letter: Optional[str] = None
    bucket: str
    rationale: str


async def _require_recorded_student(db: AsyncSession, student_id: str) -> None:
    result = await db.execute(text('SELECT 1 FROM "User" WHERE id=:student_id AND role=\'STUDENT\''),
                              {"student_id": student_id})
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Student not found")


async def _recorded_approved_courses(db: AsyncSession, student_id: str) -> list[RecordedCourse]:
    # Require all three records to belong to the requested learner. CourseAward
    # is unique by scope and transcript; a sealed transcript record is required.
    result = await db.execute(text("""
        SELECT t."courseTitle" AS title,t.track::text AS track,
               t."oasStandards" AS oas_codes,t."creditHours" AS credit_hours,
               t."gradeLetter"::text AS grade_letter,s.bucket,s.rationale
        FROM "CourseAward" a
        JOIN "CourseScope" s ON s.id=a."scopeId" AND s."studentId"=a."studentId"
        JOIN "TranscriptEntry" t ON t.id=a."transcriptId" AND t."studentId"=a."studentId"
        WHERE a."studentId"=:student_id AND t."sealedAt" IS NOT NULL
        ORDER BY a."approvedAt",a."scopeId"
        """), {"student_id": student_id})
    return [RecordedCourse(**row) for row in result.mappings()]


@router.get(
    "/oas-standards-progress/{student_id}",
    response_model=OASStandardsProgress,
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def get_oas_standards_progress(
    student_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Get student's OAS standards mastery progress.
    
    Uses StandardsMapper for comprehensive progress tracking.
    Admin-only for privacy; parents see their own children via parent dashboard.
    """
    try:
        mapper = StandardsMapper(db)
        report = await mapper.get_student_standards_progress(
            student_id=student_id,
            pg_session=db,
        )
        
        return OASStandardsProgress(
            student_id=report.student_id,
            by_subject=[
                OASSubjectProgress(
                    subject=s.subject,
                    total_standards=s.total_standards,
                    developing=s.standards_by_proficiency["developing"],
                    approaching=s.standards_by_proficiency["approaching"],
                    understanding=s.standards_by_proficiency["understanding"],
                    extending=s.standards_by_proficiency["extending"],
                    saturation_percentage=s.saturation_percentage,
                )
                for s in report.by_subject.values()
            ],
            total_standards=report.total_standards,
            mastered_standards=report.mastered_standards,
            overall_saturation=report.overall_saturation,
            last_updated=datetime.utcnow(),
        )
    except Exception as e:
        logger.error(f"[Registrar] Failed to get OAS progress: {e}")
        raise HTTPException(status_code=500, detail="Failed to get standards progress")


@router.get(
    "/graduation-readiness/{student_id}",
    response_model=GraduationReadiness,
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def get_graduation_readiness(
    student_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Report sealed credit records and recorded standards progress separately."""
    try:
        await _require_recorded_student(db, student_id)
        # Use the same proficiency definition as StandardsMapper, but report
        # the denominator explicitly: observed mastery rows, not full standards.
        # The old cached saturation average and legacy hours ledger cannot
        # establish OSRHE course requirements or external graduation eligibility.
        result = await db.execute(text("""
            WITH mastery AS (
                SELECT COUNT(*) AS recorded,
                    COUNT(*) FILTER (WHERE proficiency IN ('UNDERSTANDING','EXTENDING')) AS mastered
                FROM "StandardMastery" WHERE "studentId"=:student_id
            )
            SELECT mastery.recorded,mastery.mastered,
                (SELECT COALESCE(SUM("creditHours"),0)
                 FROM "TranscriptEntry" WHERE "studentId"=:student_id
                 AND "sealedAt" IS NOT NULL) AS total_credits
            FROM mastery
            """), {"student_id": student_id})
        row = result.mappings().one()
        recorded, mastered = row["recorded"], row["mastered"]
        courses = await _recorded_approved_courses(db, student_id)
        buckets: Dict[str, float] = {}
        for course in courses:
            buckets[course.bucket] = buckets.get(course.bucket, 0.0) + course.credit_hours

        return GraduationReadiness(
            student_id=student_id,
            osrhe_core_status=OSRHECoreStatus(),
            total_credits=round(float(row["total_credits"]), 2),
            oas_saturation=round(mastered / recorded * 100, 2) if recorded else 0.0,
            oas_record_count=recorded,
            oas_mastered_record_count=mastered,
            approved_course_credits_by_bucket={bucket: round(units, 2) for bucket, units in buckets.items()},
            scope="Total credits are amounts on sealed transcript records, including legacy records. "
                  "Bucket totals include only sealed parent-approved course awards. "
                  "OAS saturation is the percentage of existing mastery records rated understanding or extending, "
                  "not completeness of the curriculum, OSRHE core compliance, or graduation eligibility.",
            recommendations=["External graduation and college-admission requirements have not been evaluated. "
                             "Review the recorded course scopes, transcript and applicable requirements independently."],
            last_updated=datetime.utcnow(),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Registrar] Failed to get graduation readiness: {e}")
        raise HTTPException(status_code=500, detail="Failed to get graduation readiness")


# ═══════════════════════════════════════════════════════════════════════════════
# Transcript Translation — compatibility endpoint, no inferred external awards
# ═══════════════════════════════════════════════════════════════════════════════

class TranslatedCourse(BaseModel):
    """Legacy response shape for an externally validated course equivalency."""
    traditional_name: str
    oas_codes: list[str]
    track_sources: list[str]
    credit_hours: float
    grade_letter: str
    rationale: str


class TranscriptTranslationResponse(BaseModel):
    """Recorded courses and explicit availability of external equivalency."""
    student_id: str
    profile: str
    courses: list[TranslatedCourse]
    total_credits: Optional[float] = None
    osrhe_core_compliant: Optional[bool] = None
    translation_status: Literal["not_evaluated"] = "not_evaluated"
    recorded_courses: list[RecordedCourse]
    recorded_course_credits: float
    scope: str


@router.get(
    "/transcript-translation/{student_id}",
    response_model=TranscriptTranslationResponse,
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def get_transcript_translation(
    student_id: str,
    profile: str = Query("oklahoma_college_prep", description="Requested transcript profile; external equivalency is not evaluated"),
    db: AsyncSession = Depends(get_db_session),
):
    """Return actual approved records without inventing an external transcript."""
    try:
        await _require_recorded_student(db, student_id)
        courses = await _recorded_approved_courses(db, student_id)
        return TranscriptTranslationResponse(
            student_id=student_id,
            profile=profile,
            courses=[],
            recorded_courses=courses,
            recorded_course_credits=round(sum(c.credit_hours for c in courses), 2),
            scope="The requested profile is not an external equivalency determination. "
                  "No translated courses, grades, credit total or OSRHE compliance are inferred from saturation. "
                  "Recorded courses preserve sealed parent-approved awards with actual stored titles, standards, "
                  "credits and grades (if recorded); legacy transcript records are unchanged.",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Registrar] Transcript translation failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve recorded courses")
