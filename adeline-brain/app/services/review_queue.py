"""Bounded, read-only review queue shared across all units and reviewed work.

The latest learner-owned evaluation is the authority. A clock, card, BKT
probability, or opening a lesson cannot change evidence or earn a credit.
"""
import json
from uuid import NAMESPACE_URL, uuid5

from app.schemas.api_models import Track

REVIEW_QUEUE_LIMIT = 4
# Current platform review interval; a future policy may individualize this
# using actual delayed transfer outcomes rather than guessed probabilities.
QUEUE_SQL = """
WITH eligible AS (
    SELECT s."skillId" AS skill_id, s.status, s."lastEvidenceId" AS evidence_id,
           COALESCE(c.title,o.description) AS title,
           COALESCE(c.track::text,o.track) AS track,
           COALESCE(NULLIF(s."workingLevel",''),u."gradeLevel"::text,'') AS level,
           CASE WHEN s.status='developing' THEN 'reteach' ELSE 'retrieve' END AS action,
           CASE WHEN s.status='developing' THEN ev."createdAt"
                ELSE s."lastDemonstratedAt"+interval '14 days' END AS due_at
    FROM "StudentSkillState" s
    JOIN "User" u ON u.id=s."studentId" AND u.role='STUDENT'
    JOIN "EvidenceAttempt" a ON a.id=s."lastEvidenceId" AND a."studentId"=s."studentId"
    JOIN "EvidenceEvaluation" ev ON ev."attemptId"=a.id AND ev."skillId"=s."skillId"
        AND ev.result=s.status
    LEFT JOIN "CurriculumConcept" c ON c.id=s."skillId"
    LEFT JOIN "OASStandard" o ON o.code=s."skillId"
    WHERE s."studentId"=$1 AND COALESCE(c.track::text,o.track)=ANY($2::text[])
       AND COALESCE(c.title,o.description) IS NOT NULL
       AND (s.status='developing' OR (s.status IN ('demonstrated','secure')
              AND s."lastDemonstratedAt" <= now()-interval '14 days'))
), ranked AS (
    SELECT *,row_number() OVER (PARTITION BY action ORDER BY due_at,skill_id) AS position
    FROM eligible
)
SELECT skill_id,title,track,action,evidence_id,level FROM ranked
ORDER BY position, CASE WHEN action='reteach' THEN 0 ELSE 1 END, due_at,skill_id
LIMIT $3
"""

STRATEGIES = {
    "reteach": (
        "Start with a neutral readiness probe to check the possible misconception. "
        "Teach with a different concrete representation and a worked example. "
        "Guide one practice, then give a fresh independent task requiring an explanation. "
        "Do not reveal the answer or treat the prior developing result as failure."
    ),
    "retrieve": (
        "Begin with unaided recall and a new transfer task, without reminders or answers. "
        "Only after the initial attempt, explain or reteach any gap with a different example. "
        "End with a fresh independent application, without hints. "
        "A due review does not mean the learner forgot the skill."
    ),
}


def review_card(learner_id, row):
    """Stable per evidence revision; retry/reopen never creates a duplicate."""
    action = row["action"]
    identity = "review-" + str(uuid5(NAMESPACE_URL, json.dumps(
        [learner_id, row["skill_id"], row["evidence_id"], action], default=str,
    )))
    label = "Reteach" if action == "reteach" else "Remember and apply"
    title = row["title"]
    return {
        "item_id": identity,
        "title": title,
        "action": action,
        "request": {
            "topic": (label + " • " + title)[:500],
            "track": row["track"],
            "level": (row["level"] or "")[:100],
            "targets": [row["skill_id"]],
            "materials": "",
            "learning_need": STRATEGIES[action],
            "action": "plan",
        },
    }


async def scheduled_reviews(conn, learner_id):
    rows = await conn.fetch(QUEUE_SQL, learner_id, [t.value for t in Track], REVIEW_QUEUE_LIMIT)
    return [review_card(learner_id, row) for row in rows]
