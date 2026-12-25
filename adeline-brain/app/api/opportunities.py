"""Age-aware opportunity discovery for homeschool learners.

Searches the public web at request time, keeps only reputable/official sources,
and returns clearly labelled directory fallbacks when live search is unavailable.
"""
from __future__ import annotations

import asyncio
import logging
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
import hashlib
import re
import time
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.middleware import get_current_user_id, require_role
from app.connections.postgres import get_db_session
from app.schemas.api_models import UserRole

router = APIRouter(prefix="/brain/api/opportunities", tags=["opportunities"])

Scope = Literal["LOCAL", "STATE", "NATIONAL"]

TRUSTED_HOSTS = (
    "spellingbee.com", "societyforscience.org", "maa.org", "artandwriting.org",
    "youngarts.org", "studentcam.org", "nasa.gov", "challenge.gov", "usda.gov",
    "grants.gov", "studentaid.gov", "scholarships.com", "bigfuture.collegeboard.org", "poets.org", "loc.gov",
    "cherokee.org", "firstinspires.org", "juniorachievement.org",
    "4-h.org", "ffa.org", "tsaweb.org", "skillsusa.org", "congress.gov",
)

SEARCHES = {
    "AGRICULTURE": "4-H livestock youth programs",
    "GRANTS": "youth grants",
    "LEADERSHIP": "youth leadership student government debate",
    "TRAINING": "youth certification workshop training",
    "INTERNSHIP": "teen internship apprenticeship mentorship",
    "SERVICE": "youth volunteer community service",
    "BUSINESS": "youth entrepreneurship business pitch competition",
    "PERFORMANCE": "student auditions theater dance music",
    "CLUBS": "youth clubs summer camps",
    "ACADEMIC": "spelling bee academic history competition",
    "SCIENCE_MATH": "science math robotics STEM competition",
    "ART_DESIGN": "art photography design contest",
    "WRITING_POETRY": "writing poetry essay contest",
    "SCHOLARSHIP": "scholarships homeschool students",
    "PAID_WORK": "teen paid work commissions"
}

CATEGORY_TERMS = {
    "PAID_WORK": ("commission", "paid", "contract", "freelance", "gig"),
    "GRANTS": ("grant", "sponsorship"),
    "SCHOLARSHIP": ("scholarship", "tuition"),
    "INTERNSHIP": ("internship", "apprenticeship", "mentorship"),
    "AGRICULTURE": ("4-h", "livestock", "horse", "poultry", "agriculture", "ffa"),
    "LEADERSHIP": ("leadership", "debate", "civics"),
    "TRAINING": ("certification", "workshop", "training"),
    "SERVICE": ("volunteer", "community service"),
    "BUSINESS": ("entrepreneurship", "business"),
    "PERFORMANCE": ("audition", "theater", "dance", "music"),
    "CLUBS": ("club", "camp", "youth program"),
    "ACADEMIC": ("spelling bee", "quiz bowl", "academic", "history day", "debate"),
    "SCIENCE_MATH": ("science", "math", "stem", "robot", "robotics", "engineering"),
    "ART_DESIGN": ("art", "design", "poster", "photography", "film"),
    "WRITING_POETRY": ("writing", "poem", "poetry", "essay", "author"),
}

FALLBACKS = [
    ("Scripps National Spelling Bee", "ACADEMIC", "https://spellingbee.com/", "Find an enrolled local bee and current eligibility rules."),
    ("Society for Science competitions", "SCIENCE_MATH", "https://www.societyforscience.org/competitions/", "Explore current science competitions and age requirements."),
    ("Scholastic Art & Writing Awards", "ART_DESIGN", "https://www.artandwriting.org/", "Check regional art and writing categories and deadlines."),
    ("Scholastic Writing Awards", "WRITING_POETRY", "https://www.artandwriting.org/awards/how-to-enter/", "Check current regional writing categories, rules, and deadlines."),
    ("YoungArts", "ART_DESIGN", "https://youngarts.org/apply/", "Review current national arts disciplines and age eligibility."),
    ("Poets.org opportunities", "WRITING_POETRY", "https://poets.org/", "Explore current poetry programs and submission opportunities."),
    ("BigFuture scholarship search", "SCHOLARSHIP", "https://bigfuture.collegeboard.org/scholarship-search", "Search current scholarships and verify every eligibility requirement."),
    ("4-H", "AGRICULTURE", "https://4-h.org/", "Find local agricultural projects through your extension office."),
    ("FFA", "LEADERSHIP", "https://www.ffa.org/", "Check chapter membership and leadership opportunities."),
    ("FIRST", "CLUBS", "https://www.firstinspires.org/", "Look for robotics teams and events."),
    ("Junior Achievement", "BUSINESS", "https://www.juniorachievement.org/", "Explore youth entrepreneurship programs."),
]

_cache: dict[str, tuple[float, list[dict]]] = {}
_CACHE_SECONDS = 6 * 60 * 60
_REDIS_TTL_SECONDS = 24 * 60 * 60
_REDIS_PREFIX = "opportunities:v3:"


class Opportunity(BaseModel):
    id: str
    title: str
    url: str
    source: str
    scope: Scope
    category: str
    location: str
    grades: str
    description: str
    deadline: Optional[str] = None
    verification_status: Literal["LIVE_SOURCE", "DIRECTORY"]
    parent_review_required: bool = False


def _grade_number(value: Optional[str]) -> int:
    match = re.search(r"\d+", value or "")
    return int(match.group()) if match else 8


def _category(title: str, snippet: str) -> str:
    haystack = f"{title} {snippet}".lower()
    for category, terms in CATEGORY_TERMS.items():
        if any(re.search(r"\b" + re.escape(term) + r"s?\b", haystack) for term in terms):
            return category
    return "ACADEMIC" if re.search(r"\b(contest|competition|challenge|quiz bowl)s?\b", haystack) else ""


def _relevant(title, snippet, focus="", local=""):
    words = f"{title} {snippet}".lower()
    if local:
        area = local.split(",")[0].lower().strip()
        if not area or not re.search(r"\b" + re.escape(area) + r"\b", words):
            return False
    if not re.search(r"\b(contest|competition|challenge|scholarship|grant|sponsorship|internship|"
                     r"apprenticeship|mentorship|audition|camp|club|workshop|certification|"
                     r"livestock show|science fair|spelling bee|quiz bowl|job|fellowship|"
                     r"volunteer opportunit(?:y|ies)|leadership program|training program|"
                     r"4-h program|youth program|youth council)s?\b", words):
        return False
    if not re.search(r"\b(student|youth|teen|child|kid|junior|school|homeschool|grade|"
                     r"4-h|ffa|ages?|k-12|spelling bee)s?\b", words):
        return False
    if re.search(r"\b(winners announced|applications? (?:are )?closed|deadline passed)\b", words):
        return False
    category = _category(title, snippet)
    if not focus or focus == category:
        return bool(category)
    return any(re.search(r"\b" + re.escape(t) + r"s?\b", words)
               for t in CATEGORY_TERMS.get(focus, ()))


def _local_directory(place, focus):
    if place.split(",")[0].strip().lower() not in {"74048", "nowata", "nowata county", "nowata ok"}:
        return []
    if focus not in ("", "AGRICULTURE", "CLUBS"):
        return []
    return [dict(id="osu-nowata-4h", title="Nowata County 4-H · OSU Extension",
                 url="https://extension.okstate.edu/county/nowata", source="extension.okstate.edu",
                 scope="LOCAL", category=focus or "AGRICULTURE", location="Nowata County",
                 grades="Check with the county office", verification_status="DIRECTORY",
                 description="Ask the county office about 4-H clubs, projects and enrollment. This directory does not confirm openings.")]


def _trusted(url: str) -> bool:
    if "\\" in url or any(c.isspace() for c in url):
        return False
    try:
        parsed = urlparse(url)
        if parsed.port not in (443, None):
            return False
        if parsed.scheme != "https" or parsed.username is not None:
            return False
        host = parsed.hostname or ""
    except ValueError:
        return False
    return host.endswith((".gov", ".edu")) or any(host == item or host.endswith(f".{item}") for item in TRUSTED_HOSTS)


def _deadline(text_value: str) -> Optional[str]:
    match = re.search(
        r"(?:deadline|due|closes?|apply by)[:\s-]*([A-Z][a-z]+\s+\d{1,2}(?:,\s*\d{4})?|\d{1,2}/\d{1,2}/\d{2,4})",
        text_value,
        re.IGNORECASE,
    )
    return match.group(1) if match else None


def _expired(value: Optional[str]) -> bool:
    if not value:
        return False
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(value, fmt).date() < datetime.now(timezone.utc).date()
        except ValueError:
            continue
    return False


def _live_search(location: str, state: str, grade: int, focus: str = "") -> list[dict]:
    from duckduckgo_search import DDGS

    year = time.gmtime().tm_year
    places: list[tuple[Scope, str]] = [

        ("STATE", state),
        ("NATIONAL", "national"),
    ]
    if location.casefold() != state.casefold():
        places.insert(0, ("LOCAL", "Nowata, Oklahoma" if location == "74048" else location))
    topic = SEARCHES.get(focus, "youth contests programs scholarships")
    results: list[dict] = []
    seen: set[str] = set()
    with DDGS(timeout=4) as search:
        for scope, place in places:
            query = f'"{place.split(",")[0]}" {year} {topic} youth apply'
            try:
                hits = list(search.text(query, max_results=12))
            except Exception:
                continue
            for item in hits:
                url = item.get("href") or item.get("url") or ""
                title_value = (item.get("title") or "Opportunity").strip()
                snippet = (item.get("body") or item.get("snippet") or "").strip()
                if not url or url in seen or not _trusted(url):
                    continue
                if not _relevant(title_value, snippet, focus, place if scope == "LOCAL" else ""):
                    continue
                category = _category(title_value, snippet)
                if grade < 9 and "PAID_WORK" in (category, focus):
                    continue
                deadline = _deadline(f"{title_value} {snippet}")
                if _expired(deadline):
                    continue
                seen.add(url)
                host = urlparse(url).hostname or "Official source"
                results.append({
                    "id": hashlib.sha1(f"{category}|{url}".encode()).hexdigest()[:16],
                    "title": title_value,
                    "url": url,
                    "source": host.removeprefix("www."),
                    "scope": scope,
                    "category": focus or category,
                    "location": place,
                    "grades": "Eligibility unverified",
                    "description": snippet[:360] or "Open the official source for current details.",
                    "deadline": deadline,
                    "verification_status": "LIVE_SOURCE",
                    "parent_review_required": category in {"SCHOLARSHIP", "PAID_WORK"} or focus in {"SCHOLARSHIP", "PAID_WORK"},
                })
    return results


def _fallbacks(state: str, grade: int) -> list[dict]:
    items = []
    for title_value, category, url, description in FALLBACKS:
        if category == "PAID_WORK" and grade < 9:
            continue
        items.append({
            "id": hashlib.sha1(f"{category}|{url}".encode()).hexdigest()[:16],
            "title": title_value,
            "url": url,
            "source": urlparse(url).hostname.removeprefix("www."),
            "scope": "NATIONAL",
            "category": category,
            "location": "United States",
            "grades": "Eligibility unverified",
            "description": description,
            "deadline": None,
            "verification_status": "DIRECTORY",
            "parent_review_required": category in {"SCHOLARSHIP", "PAID_WORK"},
        })
    return items


def _cache_key(location: str, state: str, grade: int) -> str:
    return f"{location}|{state}|{grade}".lower()


async def _redis_get(cache_key: str) -> list[dict] | None:
    try:
        import json
        from app.connections.redis_client import redis_client
        raw = await redis_client.get(f"{_REDIS_PREFIX}{cache_key}")
        if not raw:
            return None
        payload = json.loads(raw)
        return payload if isinstance(payload, list) else None
    except Exception:
        return None


async def _redis_set(cache_key: str, items: list[dict]) -> None:
    if not items:
        return
    try:
        import json
        from app.connections.redis_client import redis_client
        await redis_client.set(f"{_REDIS_PREFIX}{cache_key}", json.dumps(items), ex=_REDIS_TTL_SECONDS)
    except Exception:
        return


async def refresh_opportunity_index() -> int:
    """Weekly scrape so Opportunities is not empty when live search flakes on page load."""
    targets: list[tuple[str, str, int]] = [
        ("Nowata County, Oklahoma", "Oklahoma", 8),
        ("Oklahoma", "Oklahoma", 8),
        ("United States", "Oklahoma", 8),
    ]
    seen: set[str] = {_cache_key(location, state, grade) for location, state, grade in targets}
    stored = 0
    try:
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            rows = await conn.fetch('SELECT DISTINCT state, "gradeLevel" FROM "User" WHERE state IS NOT NULL')
        finally:
            await conn.close()
        for row in rows:
            state = str(row["state"] or "Oklahoma").strip() or "Oklahoma"
            grade = _grade_number(row["gradeLevel"])
            for location in (state, f"{state} homeschool"):
                key = _cache_key(location, state, grade)
                if key in seen:
                    continue
                seen.add(key)
                targets.append((location, state, grade))
    except Exception:
        pass

    for location, state, grade in targets:
        key = _cache_key(location, state, grade)
        try:
            items = await asyncio.wait_for(
                asyncio.to_thread(_live_search, location, state, grade),
                timeout=25,
            )
        except Exception:
            items = []
        if items:
            _cache[key] = (time.time(), items)
            await _redis_set(key, items)
            stored += len(items)
    return stored


@router.get("", response_model=dict, dependencies=[Depends(require_role(UserRole.STUDENT, UserRole.PARENT, UserRole.ADMIN))])
async def get_opportunities(
    location: Optional[str] = Query(default=None, max_length=100),
    category: Optional[str] = Query(default=None, max_length=40),
    scope: Optional[Scope] = Query(default=None),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db_session),
):
    profile = await db.execute(
        text('SELECT "gradeLevel", state FROM "User" WHERE id = :id'),
        {"id": user_id},
    )
    row = profile.mappings().first() or {}
    grade = _grade_number(row.get("gradeLevel"))
    state = (row.get("state") or "Oklahoma").strip()
    search_location = (location or state).strip()
    focus = category or ""
    cache_key = _cache_key(search_location, state, grade) + (f"|{focus}" if focus else "")
    cached = _cache.get(cache_key)
    if (focus and focus not in SEARCHES) or (focus == "PAID_WORK" and grade < 9):
        opportunities = []
    elif cached and time.time() - cached[0] < _CACHE_SECONDS:
        opportunities = cached[1]
    else:
        redis_hits = await _redis_get(cache_key)
        if redis_hits:
            opportunities = redis_hits
            _cache[cache_key] = (time.time(), opportunities)
        else:
            try:
                opportunities = await asyncio.wait_for(
                    asyncio.to_thread(_live_search, search_location, state, grade, focus),
                    timeout=18,
                )
            except Exception:
                opportunities = []
            if opportunities:
                await _redis_set(cache_key, opportunities)
                _cache[cache_key] = (time.time(), opportunities)

    opportunities = [item for item in opportunities if not _expired(item.get("deadline"))]
    if not opportunities:
        opportunities = _fallbacks(state, grade)
    local_links = _local_directory(search_location, focus)
    opportunities = local_links + [item for item in opportunities if not any(
        link["url"] == item["url"] for link in local_links)]
    if category:
        opportunities = [item for item in opportunities if item["category"] == category]
    if scope:
        opportunities = [item for item in opportunities if item["scope"] == scope]
    return {
        "opportunities": [Opportunity(**item).model_dump() for item in opportunities],
        "total": len(opportunities),
        "profile": {"grade": grade, "state": state, "location": search_location},
        "safety_note": "A parent should review eligibility, fees, travel, contracts, and any request for personal information before applying.",
    }


# Only the API service accesses these tables. Ownership is checked on every request.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS opportunity_plans (
    owner_id text NOT NULL REFERENCES "User"(id) ON DELETE CASCADE,
    link text NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    data jsonb NOT NULL,
    PRIMARY KEY (owner_id, link)
);
ALTER TABLE opportunity_plans ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS opportunity_plan_drafts (
    actor_id text NOT NULL REFERENCES "User"(id) ON DELETE CASCADE,
    owner_id text NOT NULL REFERENCES "User"(id) ON DELETE CASCADE,
    link text NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    base_revision integer NOT NULL CHECK (base_revision > 0),
    data jsonb,
    PRIMARY KEY (actor_id, owner_id, link)
);
ALTER TABLE opportunity_plan_drafts ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS opportunity_digest (
    bucket text PRIMARY KEY,
    checked timestamptz NOT NULL DEFAULT now(),
    hits jsonb NOT NULL
);
ALTER TABLE opportunity_digest ENABLE ROW LEVEL SECURITY;
"""
_ready = False
_schema_lock = asyncio.Lock()


async def _setup(conn):
    global _ready
    if _ready:
        return
    async with _schema_lock:
        if not _ready:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(81934322)")
                await conn.execute(_SCHEMA)
            _ready = True


@asynccontextmanager
async def _connection():
    from app.config import get_db_conn
    conn = await get_db_conn()
    try:
        await _setup(conn)
        yield conn
    finally:
        await conn.close()


def _topics(profile):
    interests = profile["interests"] or []
    words = " ".join(interests) if isinstance(interests, list) else str(interests)
    words = words.lower()
    aliases = {
        "AGRICULTURE": ("farm", "equestrian", "rodeo", "vet", "chicken", "animal"),
        "SCIENCE_MATH": ("tech", "computer", "coding", "programming"),
        "LEADERSHIP": ("politics", "government", "president", "law"),
        "ART_DESIGN": ("drawing", "painting", "illustration"),
        "CLUBS": ("fishing", "sports", "cheer"),
    }
    found = [k for k, terms in CATEGORY_TERMS.items()
             if any(re.search(r"\b" + re.escape(t), words) for t in (*terms, *aliases.get(k, ())))]
    grade = _grade_number(profile["gradeLevel"])
    return [k for k in found if grade >= 9 or k != "PAID_WORK"][:3] or [""]


def _buckets(profile):
    state = (profile["state"] or "Oklahoma").strip()
    grade = _grade_number(profile["gradeLevel"])
    return {f"{state.lower()}|{grade}|{topic}": (state, grade, topic) for topic in _topics(profile)}


async def daily_scout():
    """One search per shared state, grade and topic. Never send student names or raw interests."""
    async with _connection() as conn:
        rows = await conn.fetch("""SELECT state, "gradeLevel", interests
            FROM "User" WHERE role='STUDENT'""")
        targets = {key: args for row in rows for key, args in _buckets(row).items()}
        await conn.execute("DELETE FROM opportunity_digest WHERE checked < now() - interval '7 days'")
    count = 0
    for key, (state, grade, topic) in targets.items():
        try:
            async with _connection() as conn:
                recent = await conn.fetchval("""SELECT 1 FROM opportunity_digest
                    WHERE bucket=$1 AND checked > now() - interval '20 hours'""", key)
            if recent:
                continue
            hits = await asyncio.wait_for(asyncio.to_thread(_live_search, state, state, grade, topic), 22)
            if hits:
                async with _connection() as conn:
                    await conn.execute("""INSERT INTO opportunity_digest(bucket,hits) VALUES($1,$2::jsonb)
                        ON CONFLICT(bucket) DO UPDATE SET hits=excluded.hits, checked=now()""",
                                       key, json.dumps(hits[:12]))
                count += len(hits[:12])
        except Exception:
            logging.getLogger(__name__).exception("Opportunity digest search failed")
        await asyncio.sleep(1)
    logging.getLogger(__name__).info("Daily scout stored %d leads across %d searches", count, len(targets))
    return count


class Plan(BaseModel):
    owner: str
    item: Opportunity
    revision: int = Field(default=0, ge=0)
    draft_revision: int | None = Field(default=None, ge=0)
    stage: Literal["Saved", "Preparing", "Parent review", "Applied", "Awarded", "Completed"] = "Saved"
    due: date | None = None
    min_age: int | None = Field(default=None, ge=0, le=100)
    age: int | None = Field(default=None, ge=0, le=100)
    min_grade: int | None = Field(default=None, ge=0, le=16)
    max_grade: int | None = Field(default=None, ge=0, le=16)
    requirements: list[str] = Field(default_factory=list, max_length=20)
    done: list[str] = Field(default_factory=list, max_length=20)
    rules: str = Field(default="", max_length=800)
    decision: Literal["Unchecked", "Eligible", "Ineligible"] = "Unchecked"
    project: bool = False
    evidence: str = Field(default="", max_length=1700)
    venue: str = Field(default="", max_length=200)
    action: Literal["save", "remove", "assess", "import"] = "save"


def _validate_plan(plan):
    if (not _trusted(plan.item.url) or len(plan.item.url) > 1800
            or len(plan.model_dump_json()) > 20000 or plan.item.category not in SEARCHES):
        raise HTTPException(422, "Choose a supported listing and shorten long notes.")
    if plan.min_grade is not None and plan.max_grade is not None and plan.min_grade > plan.max_grade:
        raise HTTPException(422, "Check the grade range.")
    if plan.action != "remove" and plan.decision != "Unchecked" and not plan.rules.strip():
        raise HTTPException(422, "Record the organizer’s rules before confirming eligibility.")


async def _profiles(conn, uid):
    return await conn.fetch("""SELECT id, name, state, "gradeLevel", interests,
        ("parentId"=$1 AND id<>$1) AS managed FROM "User"
        WHERE role='STUDENT' AND (id=$1 OR ("parentId"=$1 AND EXISTS
        (SELECT 1 FROM "User" WHERE id=$1 AND role='PARENT'))) ORDER BY name""", uid)


@router.get("/board")
async def board(response: Response, user_id: str = Depends(get_current_user_id), expected_account: str | None = None):
    if expected_account is not None and expected_account != user_id:
        raise HTTPException(403, "Your active account changed. Reopen the dashboard.")
    response.headers["Cache-Control"] = "private, no-store"
    async with _connection() as conn:
        profiles = await _profiles(conn, user_id)
        cards = await conn.fetch("""SELECT owner_id, data, revision FROM opportunity_plans
            WHERE owner_id=ANY($1::text[]) AND COALESCE(data->>'removed','false') <> 'true'""",
                                 [p["id"] for p in profiles])
        drafts = await conn.fetch("""SELECT owner_id, link, revision, base_revision, data
            FROM opportunity_plan_drafts WHERE actor_id=$1 AND owner_id=ANY($2::text[])""",
                                  user_id, [p["id"] for p in profiles])
        digests = await conn.fetch("""SELECT bucket, checked, hits FROM opportunity_digest
            WHERE bucket=ANY($1::text[]) AND checked > now() - interval '48 hours' ORDER BY checked DESC""",
                                   list({k for p in profiles for k in _buckets(p)}))
    result = []
    for p in profiles:
        keys = _buckets(p)
        leads = {}
        for digest in digests:
            if digest["bucket"] in keys:
                for item in json.loads(digest["hits"]):
                    if (_relevant(item["title"], item["description"], item["category"])
                            and not _expired(item.get("deadline"))):
                        leads.setdefault(item["url"], dict(item, checked=digest["checked"]))
        result.append(dict(owner=p["id"], name=p["name"], grade=_grade_number(p["gradeLevel"]),
                           managed=bool(p["managed"]), leads=list(leads.values()),
                           plans=[dict(json.loads(c["data"]), revision=c["revision"])
                                  for c in cards if c["owner_id"] == p["id"]],
                           drafts=[_draft_record(d) for d in drafts if d["owner_id"] == p["id"]]))
    return result


class DraftFields(BaseModel):
    """Private editable form, not an application or an academic submission."""

    stage: Literal["Saved", "Preparing", "Parent review", "Applied", "Awarded", "Completed"]
    due: str | None = Field(default=None, max_length=20)
    age: int | None = Field(default=None, ge=-100000, le=100000)
    min_age: int | None = Field(default=None, ge=-100000, le=100000)
    min_grade: int | None = Field(default=None, ge=-100000, le=100000)
    max_grade: int | None = Field(default=None, ge=-100000, le=100000)
    rules: str = Field(default="", max_length=800)
    decision: Literal["Unchecked", "Eligible", "Ineligible"] = "Unchecked"
    venue: str = Field(default="", max_length=200)
    skills: str = Field(default="", max_length=6000)
    done: list[str] = Field(default_factory=list, max_length=100)
    project: bool = False
    evidence: str = Field(default="", max_length=1700)


class DraftWrite(BaseModel):
    owner: str = Field(max_length=250)
    link: str = Field(max_length=1800)
    revision: int = Field(ge=0)
    base_revision: int = Field(gt=0)
    fields: DraftFields | None = None


def _draft_record(row):
    data = json.loads(row["data"]) if row["data"] is not None else {}
    return dict(link=row["link"], revision=row["revision"], base_revision=row["base_revision"],
                fields=data.get("fields"), item=data.get("item"))


async def _get_draft(conn, actor, owner, link):
    return await conn.fetchrow("""SELECT link, revision, base_revision, data
        FROM opportunity_plan_drafts WHERE actor_id=$1 AND owner_id=$2 AND link=$3 FOR UPDATE""",
                               actor, owner, link)


async def _clear_draft(conn, actor, owner, link, row):
    if row and row["data"] is not None:
        row = await conn.fetchrow("""UPDATE opportunity_plan_drafts SET data=NULL,revision=revision+1
            WHERE actor_id=$1 AND owner_id=$2 AND link=$3
            RETURNING link,revision,base_revision,data""", actor, owner, link)
    return _draft_record(row) if row else None


@router.post("/board/draft")
async def save_draft(draft: DraftWrite, response: Response, user_id: str = Depends(get_current_user_id),
                     expected_account: str | None = None):
    if expected_account is not None and expected_account != user_id:
        raise HTTPException(403, "Your active account changed. Reopen the dashboard.")
    response.headers["Cache-Control"] = "private, no-store"
    if not _trusted(draft.link) or len(draft.model_dump_json()) > 30000:
        raise HTTPException(422, "Shorten the draft and use a supported listing.")
    async with _connection() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", draft.owner)
            profile = next((p for p in await _profiles(conn, user_id) if p["id"] == draft.owner), None)
            if not profile:
                raise HTTPException(403, "Student access required.")
            old = await _get_draft(conn, user_id, draft.owner, draft.link)
            plan = await conn.fetchrow("""SELECT revision,data FROM opportunity_plans
                WHERE owner_id=$1 AND link=$2 FOR UPDATE""", draft.owner, draft.link)
            if not plan or draft.base_revision > plan["revision"]:
                raise HTTPException(409, "The original application is not available. Keep your notes and refresh.")
            record = json.loads(plan["data"])
            previous = _draft_record(old) if old else None
            payload = None
            if draft.fields is not None:
                fields = draft.fields.model_dump(mode="json")
                if profile["managed"]:
                    fields["evidence"] = ""
                else:
                    fields["decision"] = "Unchecked"
                if record.get("assessment", {}).get("sealed"):
                    fields["evidence"] = ""
                item = record.get("item") or (previous or {}).get("item")
                if not item:
                    raise HTTPException(409, "This listing was removed before its draft was saved. Keep your notes.")
                payload = {"fields": fields, "item": item}
            current = old["revision"] if old else 0
            if current != draft.revision:
                # A reply can be lost after a commit. Replaying precisely that one
                # write is safe; anything different must be reviewed by the actor.
                if (old and current == draft.revision + 1 and old["base_revision"] == draft.base_revision
                        and (json.loads(old["data"]) if old["data"] is not None else None) == payload):
                    return _draft_record(old)
                raise HTTPException(409, "A newer draft exists on another device. Refresh and review both versions.")
            if old and old["base_revision"] != draft.base_revision and draft.base_revision != plan["revision"]:
                raise HTTPException(409, "Reload the current application before changing the draft base.")
            row = await conn.fetchrow("""INSERT INTO opportunity_plan_drafts(actor_id,owner_id,link,base_revision,data)
                VALUES($1,$2,$3,$4,$5::jsonb) ON CONFLICT(actor_id,owner_id,link) DO UPDATE
                SET data=excluded.data,base_revision=excluded.base_revision,revision=opportunity_plan_drafts.revision+1
                RETURNING link,revision,base_revision,data""",
                user_id, draft.owner, draft.link, draft.base_revision, json.dumps(payload) if payload is not None else None)
            return _draft_record(row)


_REVIEW = ("rules", "min_age", "min_grade", "max_grade", "due", "age", "requirements", "venue")


def _review(plan, old, managed):
    data = plan.model_dump(mode="json", exclude={"action", "revision", "draft_revision"})
    changed = any(old.get(k) != data[k] for k in _REVIEW)
    if managed and plan.decision != "Unchecked":
        data["reviewed"] = datetime.now(timezone.utc).date().isoformat()
    elif not managed and not changed:
        data["decision"] = old.get("decision", "Unchecked")
        data["reviewed"] = old.get("reviewed")
    else:
        data["decision"] = "Unchecked"
    for key in ("assessment", "assessed_text"):
        if key in old:
            data[key] = old[key]
    data["started"] = old.get("started") or datetime.now(timezone.utc).date().isoformat()
    if old.get("assessment", {}).get("sealed"):
        data["evidence"] = old["evidence"]
        data["project"] = True
    return data


@router.post("/board")
async def save_plan(plan: Plan, user_id: str = Depends(get_current_user_id), expected_account: str | None = None):
    if expected_account is not None and expected_account != user_id:
        raise HTTPException(403, "Your active account changed. Reopen the dashboard.")
    _validate_plan(plan)
    url = plan.item.url
    async with _connection() as conn:
        async with conn.transaction():
            profile = next((p for p in await _profiles(conn, user_id) if p["id"] == plan.owner), None)
            if not profile:
                raise HTTPException(403, "Student access required.")
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", plan.owner)
            row = await conn.fetchrow("""SELECT revision,data FROM opportunity_plans
                WHERE owner_id=$1 AND link=$2 FOR UPDATE""", plan.owner, url)
            own_draft = None
            if plan.draft_revision is not None:
                own_draft = await _get_draft(conn, user_id, plan.owner, url)
                if (own_draft["revision"] if own_draft else 0) != plan.draft_revision:
                    raise HTTPException(409, "Your draft changed on another device. Refresh and review it.")
                if own_draft and own_draft["data"] is not None and plan.action != "remove":
                    if row and own_draft["base_revision"] != row["revision"] and not json.loads(row["data"]).get("removed"):
                        raise HTTPException(409, "Review the updated application before saving your draft.")
            old = json.loads(row["data"]) if row else {}
            removed = bool(old.get("removed"))
            if plan.action == "import":
                # A legacy browser save is a learner-owned listing and stage,
                # not a replacement for newer account data or parent approval.
                if profile["managed"] or plan.revision != 0:
                    raise HTTPException(403, "Only the learner can import their old browser saves.")
                if row:
                    existing = json.loads(row["data"])
                    if existing.get("stage") == plan.stage and existing.get("item") == plan.item.model_dump(mode="json"):
                        return {"saved": True, "imported": False, "plan": dict(existing, revision=row["revision"])}
                    raise HTTPException(409, "The account already has a different version of this listing. Keep both until you review them.")
                plan = Plan(owner=plan.owner, item=plan.item, stage=plan.stage)
            # Keep a minimal tombstone and monotonic revisions across
            # deletion/recreation so a stale device cannot overwrite a new card.
            expected = 0 if removed and plan.action == "save" else (row["revision"] if row else 0)
            if expected != plan.revision or (removed and plan.action != "save"):
                raise HTTPException(409, "This application changed on another device. Refresh and try again.")
            if removed:
                old = {}
            if old.get("pending") and time.time() - float(old["pending"]) < 600:
                raise HTTPException(409, "Assessment in progress. Refresh before editing.")
            if plan.action == "remove":
                if row:
                    await conn.execute("""UPDATE opportunity_plans SET data=$3::jsonb,revision=revision+1
                        WHERE owner_id=$1 AND link=$2""", plan.owner, url,
                        json.dumps({"removed": True, "item": old.get("item")}))
                cleared = await _clear_draft(conn, user_id, plan.owner, url, own_draft)
                return {"removed": True, "draft": cleared}
            if plan.item.category == "PAID_WORK" and _grade_number(profile["gradeLevel"]) < 9:
                raise HTTPException(422, "Paid work is available from grade 9.")
            data = _review(plan, old, profile["managed"])
            if profile["managed"]:
                # Parents may plan and review but cannot author learner evidence.
                data["evidence"] = old.get("evidence", "")
                if data["evidence"] or old.get("assessment"):
                    data["project"] = True
            if data["decision"] == "Eligible":
                grade = _grade_number(profile["gradeLevel"])
                if ((plan.min_grade is not None and grade < plan.min_grade)
                        or (plan.max_grade is not None and grade > plan.max_grade)
                        or (plan.min_age is not None and (plan.age is None or plan.age < plan.min_age))):
                    raise HTTPException(422, "The entered age or grade does not meet the recorded rules.")
            if row and not removed:
                data["item"] = old["item"]
            if plan.action == "assess":
                if profile["managed"] or not plan.project or len(plan.evidence.strip()) < 40:
                    raise HTTPException(422, "The student must describe completed project work.")
                if old.get("assessment") and (old["assessment"]["sealed"] or old.get("assessed_text") == plan.evidence.strip()):
                    raise HTTPException(409, "Work already submitted. Check your learning record.")
                data["pending"] = time.time()
            rev = await conn.fetchval("""INSERT INTO opportunity_plans(owner_id,link,data) VALUES($1,$2,$3::jsonb)
                ON CONFLICT(owner_id,link) DO UPDATE SET data=excluded.data,revision=opportunity_plans.revision+1
                RETURNING revision""", plan.owner, url, json.dumps(data))
            cleared = await _clear_draft(conn, user_id, plan.owner, url, own_draft)
    if plan.action == "assess":
        from app.api.activities import ActivityReportRequest, report_activity
        try:
            report = await report_activity(ActivityReportRequest(
                student_id=user_id, grade_level=str(profile["gradeLevel"] or "8"),
                description=plan.evidence.strip()), student_id=user_id)
            data["assessment"] = report.model_dump(mode="json")
            data["assessed_text"] = plan.evidence.strip()
        finally:
            data.pop("pending", None)
            async with _connection() as conn:
                await conn.execute("""UPDATE opportunity_plans SET data=$3::jsonb,revision=revision+1
                    WHERE owner_id=$1 AND link=$2 AND revision=$4""", plan.owner, url, json.dumps(data), rev)
        rev += 1
    return {"saved": True, "plan": dict(data, revision=rev), "draft": cleared}


@router.get("/route")
async def drive(origin: str = Query(pattern=r"^[0-9]{5}$"),
                destination: str = Query(pattern=r"^[0-9]{5}$"),
                user_id: str = Depends(get_current_user_id)):
    """Return an approximate road route between US ZIP centers on explicit request."""
    import httpx
    from app.services.rate_limit import enforce_rate_limit
    await enforce_rate_limit("scout-drive", user_id, limit=6)
    if origin == destination:
        raise HTTPException(422, "Same ZIP. Use directions for the street-level route.")
    try:
        async with httpx.AsyncClient(timeout=7) as client:
            async def center(code):
                result = await client.get(f"https://api.zippopotam.us/us/{code}")
                place = result.raise_for_status().json()["places"][0]
                return f"{float(place['longitude'])},{float(place['latitude'])}"
            start, end = await asyncio.gather(center(origin), center(destination))
            result = await client.get(f"https://router.project-osrm.org/route/v1/driving/{start};{end}?overview=false")
            route = result.raise_for_status().json()["routes"][0]
            return {"miles": round(route["distance"] / 1609.344, 1), "minutes": round(route["duration"] / 60)}
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(503, "No route returned. Check the ZIPs or open directions.") from None
