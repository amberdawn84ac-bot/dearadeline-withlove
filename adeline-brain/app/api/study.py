"""Private study groups. Session identity and active household links govern every operation."""
import asyncio
import json
import secrets
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.classrooms import CLASSROOM_VERSION, plan_key
from app.api.middleware import get_current_user_id
from app.config import get_db_conn
from app.curriculum.teaching_hold import require_unreviewed_teaching_open as require_teaching_open
from app.services.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/brain/study")
quick = ["I have a question", "Can you explain that?", "Let's compare ideas", "I agree",
         "I see it differently", "What evidence did you find?", "Great idea!", "I'm ready"]
_schema = """
CREATE TABLE IF NOT EXISTS study_rooms(
 id text PRIMARY KEY, host text REFERENCES "User"(id) ON DELETE CASCADE,
 guardian text REFERENCES "User"(id) ON DELETE CASCADE, item text, title text, track text,
 doc jsonb, approved boolean DEFAULT false, code text UNIQUE, expires timestamptz, UNIQUE(host,item));
CREATE TABLE IF NOT EXISTS study_members(
 room text REFERENCES study_rooms ON DELETE CASCADE, learner text REFERENCES "User"(id) ON DELETE CASCADE,
 guardian text REFERENCES "User"(id) ON DELETE CASCADE, alias text, item text,
 active boolean DEFAULT false, PRIMARY KEY(room,learner));
CREATE TABLE IF NOT EXISTS study_posts(
 id text PRIMARY KEY, room text, learner text, body text, shared boolean, posted timestamptz DEFAULT now(),
 FOREIGN KEY(room,learner) REFERENCES study_members ON DELETE CASCADE);
ALTER TABLE study_rooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_posts ENABLE ROW LEVEL SECURITY;
"""
_ready = False
_lock = asyncio.Lock()


@asynccontextmanager
async def session():
    global _ready
    conn = await get_db_conn()
    try:
        async with _lock:
            if not _ready:
                async with conn.transaction():
                    await conn.execute("SELECT pg_advisory_xact_lock(91030533)")
                    await conn.execute(_schema)
                _ready = True
        async with conn.transaction():
            yield conn
    finally:
        await conn.close()


class Action(BaseModel):
    action: str
    room: str = ""
    item: str = Field("", max_length=250)
    value: str = Field("", max_length=350)
    member: str = ""


_LINKS = """
 FROM study_members m JOIN study_rooms r ON r.id=m.room
 JOIN "User" u ON u.id=m.learner AND u."parentId"=m.guardian AND u.role='STUDENT'
 JOIN "User" h ON h.id=r.host AND h."parentId"=r.guardian AND h.role='STUDENT'
 WHERE (m.learner=$1 OR m.guardian=$1)
"""


async def view(c, uid):
    rows = await c.fetch("""SELECT r.id,r.title,r.approved,m.item,m.active,m.alias,
        m.guardian=$1 AS parent,m.learner=r.host AS host,
        CASE WHEN m.guardian=$1 THEN u.name END AS child,
        CASE WHEN r.host=m.learner AND r.expires>now() THEN r.code END AS code""" + _LINKS, uid)
    result = []
    for row in rows:
        posts = []
        if row["active"] and row["approved"]:
            posts = await c.fetch("""SELECT p.id,p.body,p.shared,m.alias,m.guardian=$2 AS review
                FROM study_posts p JOIN study_members m USING(room,learner)
                JOIN "User" u ON u.id=m.learner AND u."parentId"=m.guardian
                WHERE p.room=$1 AND m.active AND (p.shared OR m.guardian=$2 OR m.learner=$2)
                ORDER BY posted DESC LIMIT 60""", row["id"], uid)
        result.append(dict(row, posts=[dict(p) for p in reversed(posts)]))
    return {"groups": result, "quick": quick}


@router.get("")
async def groups(uid: str = Depends(get_current_user_id)):
    async with session() as c:
        return await view(c, uid)


@router.post("")
async def update(a: Action, uid: str = Depends(get_current_user_id)):
    # Do not create, distribute, or open new access to retired lesson copies.
    # Existing history, parent moderation, and leaving a group remain available.
    if a.action in ("start", "join", "approve", "invite"):
        require_teaching_open()
    await enforce_rate_limit("study-" + ("join" if a.action == "join" else "write"), uid,
                             limit=8 if a.action == "join" else 30)
    async with session() as c:
        role = await c.fetchval('SELECT role FROM "User" WHERE id=$1', uid)
        parent = role == "PARENT"
        if role not in ("PARENT", "STUDENT"):
            raise HTTPException(403, "Account required.")
        if a.action in ("start", "join"):
            guardian = await c.fetchval("""SELECT p.id FROM "User" u JOIN "User" p ON p.id=u."parentId"
                WHERE u.id=$1 AND u.role='STUDENT' AND p.role='PARENT'""", uid)
            if not guardian:
                raise HTTPException(403, "Connect a parent account first.")
            if a.action == "start":
                source = await c.fetchrow("""SELECT title,track,"metadataJson" AS doc FROM "StudentExperience"
                    WHERE "studentId"=$1 AND "planItemId"=$2""", uid, plan_key(a.item))
                if not source or a.item.startswith("group-"):
                    raise HTTPException(400, "Open your own finished classroom first.")
                doc = json.loads(source["doc"])
                if doc.get("phase") != "ready" or doc.get("format_version") != CLASSROOM_VERSION:
                    raise HTTPException(400, "Wait for the lesson to finish building.")
                clean = {k: doc[k] for k in ("format_version","phase","blueprint","scenes","source_context",
                         "authoring_revision","rubric_contract","curriculum_targets") if k in doc}
                room = uuid4().hex
                clean["request"] = {"topic": source["title"], "track": source["track"], "targets": [],
                                    "materials": "", "level": "family", "action": "plan"}
                clean.update(responses={}, dialogue={}, canonical_slug="group-" + room)
                await c.execute('DELETE FROM study_rooms WHERE host=$1 AND item=$2 AND guardian<>$3', uid, a.item, guardian)
                created = await c.fetchval("""INSERT INTO study_rooms(id,host,guardian,item,title,track,doc)
                    VALUES($1,$2,$3,$4,$5,$6,$7::jsonb) ON CONFLICT(host,item) DO NOTHING RETURNING id""",
                    room, uid, guardian, a.item, source["title"], source["track"], json.dumps(clean))
                if created:
                    await c.execute("INSERT INTO study_members VALUES($1,$2,$3,'Host',$4,true)", room, uid, guardian, a.item)
            else:
                room = await c.fetchval("""UPDATE study_rooms SET code=NULL WHERE code=$1 AND approved
                    AND expires>now() AND host<>$2 RETURNING id""", a.value.strip().upper(), uid)
                if not room:
                    raise HTTPException(400, "Code expired or already used. Ask for a new code.")
                added = await c.fetchval("""INSERT INTO study_members VALUES($1,$2,$3,$4,$5,false)
                    ON CONFLICT DO NOTHING RETURNING room""", room, uid, guardian,
                    "Explorer " + secrets.token_hex(3).upper(), "group-" + uuid4().hex)
                if not added:
                    raise HTTPException(409, "Already joined or awaiting approval.")
        else:
            row = await c.fetchrow("""SELECT m.*,r.host,r.approved,r.title,r.track,r.doc""" + _LINKS +
                " AND r.id=$2 AND m.alias=$3 FOR UPDATE OF r,m", uid, a.room, a.member)
            if not row:
                raise HTTPException(403, "Group access unavailable.")
            host = row["host"] == row["learner"]
            if a.action == "leave":
                if host:
                    await c.execute("DELETE FROM study_rooms WHERE id=$1", a.room)
                else:
                    await c.execute("DELETE FROM study_members WHERE room=$1 AND learner=$2", a.room, row["learner"])
            elif parent and a.action == "approve":
                if host:
                    await c.execute("UPDATE study_rooms SET approved=true WHERE id=$1", a.room)
                elif row["approved"] and not row["active"]:
                    await c.execute("""INSERT INTO "StudentExperience"
                        (id,"studentId","planItemId","canonicalSlug",status,title,track,"metadataJson","updatedAt")
                        VALUES($1,$2,$3,$4,'ready',$5,$6,$7::jsonb,now())""", str(uuid4()), row["learner"],
                        plan_key(row["item"]), "group-"+a.room, row["title"], row["track"], row["doc"])
                    await c.execute("UPDATE study_members SET active=true WHERE room=$1 AND learner=$2",
                                    a.room, row["learner"])
            elif not row["approved"] or not row["active"]:
                raise HTTPException(403, "Parent approval required.")
            elif host and a.action == "invite":
                await c.execute("UPDATE study_rooms SET code=$2,expires=now()+interval '24 hours' WHERE id=$1",
                                a.room, secrets.token_hex(8).upper())
            elif not parent and a.action == "post" and a.value.strip():
                await c.execute("INSERT INTO study_posts(id,room,learner,body,shared) VALUES($1,$2,$3,$4,$5)",
                                uuid4().hex, a.room, uid, a.value.strip(), a.value.strip() in quick)
            elif parent and a.action in ("publish", "discard"):
                sql = "UPDATE study_posts SET shared=true" if a.action == "publish" else "DELETE FROM study_posts"
                await c.execute(sql + " WHERE room=$1 AND id=$2 AND learner=$3", a.room, a.value, row["learner"])
            else:
                raise HTTPException(403, "Action unavailable.")
        return await view(c, uid)
