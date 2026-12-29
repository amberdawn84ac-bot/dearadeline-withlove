"""Find possible curriculum connections without claiming standards alignment.

Topic-map edges and text-search hits are planning suggestions. Only actual
learner tasks and reviewable evidence can establish alignment or achievement.
"""
import re

from pydantic import BaseModel, Field


class CurriculumCandidate(BaseModel):
    id: str = Field(max_length=200)
    title: str = Field(max_length=240)
    track: str
    level: str = Field(max_length=100)
    kind: str


def query_words(*texts):
    words = re.findall(r"[a-z]{3,}", " ".join(texts).lower())
    return " | ".join(dict.fromkeys(words[:55]))


CANDIDATE_SQL = """
WITH catalog AS MATERIALIZED (
    SELECT id, left(title,240) AS title, track::text AS track,
        left(COALESCE("gradeBand",''),100) AS level, 'concept' AS kind,
        to_tsvector('english',title||' '||COALESCE(description,'')) AS doc
        FROM "CurriculumConcept"
    UNION ALL
    SELECT code, left(description,240), track,
        CASE WHEN grade=0 THEN 'K' ELSE grade::text END, 'standard',
        to_tsvector('english',description)
        FROM "OASStandard"
), requests AS (
    SELECT ordinal::int-1 AS node_index, to_tsquery('english',raw) AS terms
    FROM unnest($1::text[]) WITH ORDINALITY AS q(raw,ordinal)
    WHERE raw<>''
)
SELECT r.node_index, c.id,c.title,c.track,c.level,c.kind
FROM requests r CROSS JOIN LATERAL (
    SELECT c.id,c.title,c.track,c.level,c.kind,ts_rank(c.doc,r.terms) AS relevance FROM catalog c
    WHERE c.doc @@ r.terms
    ORDER BY relevance DESC,(c.track=$2) DESC,c.id,c.kind
    LIMIT 5
) c
ORDER BY r.node_index,c.relevance DESC,(c.track=$2) DESC,c.id,c.kind
"""


async def candidates_for_outline(conn, nodes, starting_track):
    """One bounded catalog query; candidate records are from the DB, never the model."""
    queries = [query_words(n.title, n.question, n.understanding) for n in nodes]
    if not any(queries):
        return [[] for _ in nodes]
    rows = await conn.fetch(CANDIDATE_SQL, queries, starting_track or "")
    grouped = [[] for _ in nodes]
    for row in rows:
        index = row["node_index"]
        if 0 <= index < len(nodes):
            candidate = CurriculumCandidate(**{k: row[k] for k in ("id", "title", "track", "level", "kind")})
            if candidate.id not in {c.id for c in grouped[index]}:
                grouped[index].append(candidate)
    return grouped
