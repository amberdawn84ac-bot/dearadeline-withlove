"""Read-only portfolio export from the same learner-owned academic records as the UI.

The export retains historical sources and explicitly distinguishes records from
mastery/credit. Attachments remain in the authenticated app: never export their
private storage keys or short-lived signed URLs.
"""
import json

from app.api.activities import read_activity_rows
from app.api.journal import project_portfolio_rows, read_portfolio_rows
from app.curriculum.classroom import CLASSROOM_VERSION


def _mapping(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return {}
    return value if isinstance(value, dict) else {}


def _activity_fingerprint(title, track, description, completed, sealed, units):
    """Only collapse an exact legacy/canonical duplicate, not distinct activities."""
    day = completed.isoformat()[:10] if hasattr(completed, "isoformat") else str(completed or "")[:10]
    sealed_at = sealed.isoformat() if hasattr(sealed, "isoformat") else str(sealed or "")
    return str(title or ""), str(track or ""), description or "", day, sealed_at, float(units or 0)


async def collect_portfolio_records(conn, student_id: str) -> list[dict]:
    # No UI pagination limit: this export includes all records, not recent cards.
    journal = await project_portfolio_rows(
        await read_portfolio_rows(conn, student_id), resolve_private_refs=False,
    )
    items = []
    journal_items = {}
    for entry in journal:
        title = entry.title
        if title == entry.lesson_id and title.startswith("project-"):
            title = title.removeprefix("project-").replace("-", " ").title()
        item = {
            "title": title,
            "category": entry.track,
            "description": entry.reflection,
            "artifactDescription": entry.artifact_description,
            "dateCompleted": entry.recorded_at or entry.sealed_at,
            "status": "Saved work for review; credit is separate" if entry.evidence_only else
                      "Journal record; credit is separate",
            "attachmentCount": len(entry.artifact_refs),
        }
        items.append(item)
        journal_items[entry.lesson_id] = item

    # The Saved classroom work panel includes other saved responses beyond
    # portfolio-title notes. Preserve them too, keeping the same ownership
    # and version filters. Enrich an already-projected note by attempt ID.
    classroom_rows = await conn.fetch(
        """SELECT e.id, e.content, e."createdAt", x."planItemId", x.title, x.track,
                  a.status, a.review
           FROM "EvidenceAttempt" e
           JOIN "StudentExperience" x
             ON x.id=e."lessonId" AND x."studentId"=e."studentId"
           LEFT JOIN "ClassroomAssessment" a
             ON a."attemptId"=e.id AND a."studentId"=e."studentId"
           WHERE e."studentId"=$1 AND e."canonicalRevision"=$2
             AND x."planItemId" IS NOT NULL
           ORDER BY e."createdAt" DESC, e.id DESC""",
        student_id, CLASSROOM_VERSION,
    )
    for row in classroom_rows:
        if not row["planItemId"].startswith(f"{CLASSROOM_VERSION}:"):
            continue
        content = _mapping(row["content"])
        if not content.get("scene_id"):
            continue
        review = _mapping(row["review"])
        item = journal_items.pop(str(row["id"]), None)
        if item is None:
            item = {
                "title": content.get("portfolio_title") or row["title"] or "Saved classroom work",
                "category": row["track"] or "",
                "description": content.get("text"),
                "dateCompleted": row["createdAt"],
            }
            items.append(item)
        item["status"] = {
            "reviewed": "Review recorded; credit is separate",
            "unmapped": "Saved; no target linked",
        }.get(row["status"], "Saved work for review; credit is separate")
        item["reviewMessage"] = review.get("message")
        item["nextSteps"] = [
            value["next_step"] for value in (review.get("findings") or [])
            if isinstance(value, dict) and value.get("next_step")
        ]

    activities = await read_activity_rows(conn, student_id)
    canonical_fingerprints = set()
    for act in activities:
        units = act["creditHours"]
        if not act["evidence_saved"]:
            canonical_fingerprints.add(_activity_fingerprint(
                act["courseTitle"], act["track"], act["activityDescription"],
                act["completedAt"], act["sealedAt"], units,
            ))
        is_recorded = not act["evidence_saved"] and act["sealedAt"] is not None
        item = {
            "title": act["courseTitle"] or "Activity",
            "category": act["track"],
            "description": act["activityDescription"],
            "dateCompleted": act["completedAt"] or act["sealedAt"],
            "status": (
                "Saved activity for review; credit is separate" if act["evidence_saved"]
                else "Historical sealed activity record" if is_recorded
                else "Historical unsealed activity record; not a credit award"
            ),
            "attachmentCount": len(act["evidenceUrls"] or []),
        }
        if is_recorded:
            item["impact"] = f"Recorded historical credit amount: {units or 0}"
        items.append(item)

    # Early deployments could have a separate legacy activities relation.
    # Do not create it, migrate it, or swallow errors on actual existing rows.
    if await conn.fetchval("SELECT to_regclass('public.activities') IS NOT NULL"):
        legacy = await conn.fetch(
            """SELECT course_title, activity_description, primary_track,
                      credit_hours, activity_date, sealed_at
               FROM public.activities WHERE student_id=$1
               ORDER BY sealed_at DESC""", student_id,
        )
        for act in legacy:
            fingerprint = _activity_fingerprint(
                act["course_title"], act["primary_track"], act["activity_description"],
                act["activity_date"] or act["sealed_at"], act["sealed_at"], act["credit_hours"],
            )
            if fingerprint in canonical_fingerprints:
                continue
            archived = {
                "title": act["course_title"] or "Archived activity",
                "category": act["primary_track"],
                "description": act["activity_description"],
                "dateCompleted": act["activity_date"] or act["sealed_at"],
                "status": "Legacy activity history; not a new credit award",
            }
            if act["sealed_at"] is not None:
                archived["impact"] = f"Recorded legacy credit amount: {act['credit_hours'] or 0}"
            items.append(archived)

    # Reading completion is a reported event, not evidence of mastery by itself.
    readings = await conn.fetch(
        '''SELECT rs."studentReflection", rs."completedAt", rs."minutesRead",
                  b.title, b.author, b.track
           FROM "ReadingSession" rs JOIN "Book" b ON rs."bookId"=b.id
           WHERE rs."studentId"=$1 AND rs.status='finished'
           ORDER BY rs."completedAt" DESC, rs.id''', student_id,
    )
    for reading in readings:
        items.append({
            "title": f"Read: {reading['title']} by {reading['author']}",
            "category": reading["track"] or "Literature",
            "description": reading["studentReflection"],
            "dateCompleted": reading["completedAt"],
            "status": "Reading completion recorded; credit is separate",
            "impact": f"Recorded reading time: {reading['minutesRead']} minutes"
                      if reading["minutesRead"] else "",
        })
    return items
