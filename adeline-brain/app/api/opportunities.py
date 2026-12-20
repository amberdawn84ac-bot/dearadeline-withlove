"""Age-aware opportunity discovery for homeschool learners.

Searches the public web at request time, keeps only reputable/official sources,
and returns clearly labelled directory fallbacks when live search is unavailable.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import re
import time
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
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
    "CLUBS": ("club", "camp"),
    "ACADEMIC": ("spelling", "bee", "academic", "history day", "debate"),
    "SCIENCE_MATH": ("science", "math", "stem", "robot", "engineering"),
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
_REDIS_PREFIX = "opportunities:v2:"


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
    return "ACADEMIC"


def _trusted(url: str) -> bool:
    try:
        parsed = urlparse(url)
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
        places.insert(0, ("LOCAL", location))
    topic = SEARCHES.get(focus, "youth contests programs scholarships")
    results: list[dict] = []
    seen: set[str] = set()
    with DDGS(timeout=4) as search:
        for scope, place in places:
            query = f'"{place}" student grade {grade} {year} {topic}'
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
