"""Server-owned instructional context for every new targeted classroom.

This is a teaching decision aid, not a mastery writer or a complete curriculum map.
Only reviewed graph edges and ledger-backed current skill states enter the packet.
"""
from app.services.learning_loop import known_skills

READINESS_REVISION = "instructional-readiness-v1"
MAX_DEPTH = 16
MAX_FOUNDATIONS = 12

# Guidance, not an assignment of standards or a promise that every lesson needs a lab.
TRACK_STRATEGIES = {
    "CREATION_SCIENCE": "Make a causal mechanism visible; change one variable, compare evidence and explain limits.",
    "HEALTH_NATUROPATHY": "Distinguish observations, mechanisms and evidence quality; use safe, age-appropriate scenarios, not personal treatment.",
    "HOMESTEADING": "Use a real procedure, spatial layout, measurements, safety decisions and an observable product.",
    "GOVERNMENT_ECONOMICS": "Use a budget, flow diagram, decision trade-off or primary document; compare incentives and consequences.",
    "JUSTICE_CHANGEMAKING": "Compare sourced claims and perspectives; examine a concrete decision and its evidence, not slogans.",
    "DISCIPLESHIP": "Use supplied original-language context and textual structure; distinguish text, translation and interpretation.",
    "TRUTH_HISTORY": "Use a cited timeline, primary-source comparison or cause-and-consequence map; separate evidence and inference.",
    "ENGLISH_LITERATURE": "Annotate a supplied passage or map an argument; have the learner interpret, justify and create original work.",
    "APPLIED_MATHEMATICS": "Use a concrete-to-visual-to-symbolic worked example, vary a quantity and test transfer independently.",
    "CREATIVE_ECONOMY": "Sketch, prototype or compare options with real constraints; justify decisions and review the finished product.",
}

# OAS relations use standard codes, not the database's separate UUID. Limit the
# traversal by unique (root, id, depth) tuples rather than enumerating every graph path.
# Unreviewed standard relations and pending concept edges are not prerequisites.
GRAPH_SQL = """
WITH RECURSIVE edges AS (
    SELECT "conceptId" AS dest,"prerequisiteId" AS src
    FROM "CurriculumConceptPrerequisite"
    WHERE "reviewStatus" IN ('INTERNAL_CURATED','VERIFIED')
    UNION
    SELECT "toStandardId","fromStandardId" FROM "OASStandardRelation"
    WHERE "reviewStatus"='VERIFIED' AND "relationType"='PREREQUISITE_FOR'
), walk(root,id,depth) AS (
    SELECT seed.id,seed.id,0 FROM unnest($1::text[]) AS seed(id)
    UNION
    SELECT w.root,e.src,w.depth+1 FROM walk w JOIN edges e ON e.dest=w.id
    WHERE w.depth<$3
), nodes AS (
    SELECT id,max(depth) AS depth,bool_or(id=root AND depth>0) AS cycle
    FROM walk GROUP BY id
)
SELECT n.id, COALESCE(c.title,o.description) AS title, n.depth,n.cycle,
    CASE WHEN ev.result=s.status AND s.status IN ('developing','demonstrated','secure')
         THEN s.status ELSE 'unknown' END AS status,
    COALESCE(ev.result=s.status AND s.status IN ('demonstrated','secure')
        AND s."lastDemonstratedAt"<now()-interval '14 days',false) AS due,
    (n.depth=$3 AND EXISTS(SELECT 1 FROM edges WHERE dest=n.id)) AS depth_limited
FROM nodes n
LEFT JOIN "CurriculumConcept" c ON c.id=n.id
LEFT JOIN "OASStandard" o ON o.code=n.id
LEFT JOIN "StudentSkillState" s ON s."studentId"=$2 AND s."skillId"=n.id
LEFT JOIN "EvidenceAttempt" a ON a.id=s."lastEvidenceId" AND a."studentId"=$2
LEFT JOIN "EvidenceEvaluation" ev ON ev."attemptId"=a.id AND ev."skillId"=n.id
ORDER BY n.depth DESC,n.id
"""


def teaching_action(status, due=False, *, foundation=False):
    if status == "developing":
        return "reinforce" if foundation else "reteach"
    if status in ("demonstrated", "secure"):
        return "retrieve" if foundation or due else "transfer"
    return "diagnose_then_teach"


def make_readiness_packet(targets, rows):
    """Pure projection; no learner identity, raw work, evaluator prose or award."""
    targets = list(dict.fromkeys(targets))
    by_id = {r["id"]: r for r in rows}
    def item(row, foundation=False):
        return {
            "id": row["id"],
            "title": row["title"],
            "status": row["status"],
            "action": teaching_action(row["status"], row["due"], foundation=foundation),
        }
    resolved = [item(by_id[key]) for key in targets
                if key in by_id and by_id[key]["title"]]
    foundations = [item(r, True) for r in rows if r["id"] not in targets and r["title"]]
    # Keep deepest-first order rather than promoting an advanced weak skill over
    # its underlying missing foundation. Unknown is not a diagnosis of failure.
    return {
        "revision": READINESS_REVISION,
        "scope": "targeted" if resolved else "unmapped",
        "targets": resolved,
        "foundations": foundations[:MAX_FOUNDATIONS],
        "unresolved_targets": [key for key in targets if key not in {r["id"] for r in resolved}],
        "additional_foundations": max(0, len(foundations)-MAX_FOUNDATIONS),
        "graph_incomplete": any(
            r["depth_limited"] or not r["title"] or r["cycle"]
            for r in rows
        ),
    }


async def instructional_readiness(conn, learner_id, identities):
    identities = list(dict.fromkeys(identities))
    if not identities:
        return make_readiness_packet([], [])
    rows = await conn.fetch(GRAPH_SQL, identities, learner_id, MAX_DEPTH)
    return make_readiness_packet(identities, rows)


async def lesson_context(conn, learner_id, identities, track):
    """Exact curriculum content plus its learner-specific readiness snapshot."""
    targets = await known_skills(conn, identities)
    packet = await instructional_readiness(conn, learner_id, identities)
    return targets, {**packet, "track_strategy": TRACK_STRATEGIES[track]}


def unmapped_context(track):
    return {**make_readiness_packet([], []), "track_strategy": TRACK_STRATEGIES[track]}
