"""
Sefaria API Integration Service

Fetches biblical text (Everett Fox translation preferred) and commentary from Sefaria.org.
Provides lazy caching to Hippocampus for similarity search capability.

API Documentation: https://github.com/Sefaria/Sefaria-Project/wiki/API-Documentation
"""
import httpx
import html
import logging
import re
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)

# Sefaria API configuration
SEFARIA_API_BASE = "https://www.sefaria.org/api"
EVERETT_FOX_VERSION = "The Five Books of Moses, by Everett Fox. New York, Schocken Books, 1995"
EVERETT_FOX_PROPHETS = "The Early Prophets, by Everett Fox. New York, Schocken Books, 2014"

# HTTP client timeout
API_TIMEOUT = 12.0


def _version_text(value) -> str:
    """Do not present an incomplete range as a complete published version."""
    if isinstance(value, list):
        if not value or any(not _version_text(item) for item in value):
            return ""
    elif not isinstance(value, str):
        return ""
    return extract_text(value)


def _is_fox_title(title: str) -> bool:
    return "everett fox" in re.sub(r"\s+", " ", title.replace("_", " ")).casefold()


def _version_language(version: dict) -> str:
    return str(version.get("languageFamilyName") or version.get("actualLanguage")
               or version.get("language") or "").lower()


async def fetch_biblical_text(ref: str, version: str = EVERETT_FOX_VERSION) -> Optional[Dict]:
    """
    Fetch the Hebrew source and preferred published English as separate editions.

    The Sefaria v3 texts API returns a list of version objects, not the v1
    he/text fields. Ask for Hebrew in every request, keep the actual title of
    each returned edition, and never fill a missing segment from another
    translation while attributing the full result to Fox.
    """
    normalized_ref = normalize_reference(ref)
    url = f"{SEFARIA_API_BASE}/v3/texts/{normalized_ref}"
    book = normalized_ref.split(".")[0]
    torah = {"Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy"}
    prophets = {"Joshua", "Judges", "I_Samuel", "II_Samuel", "I_Kings", "II_Kings"}
    if version != EVERETT_FOX_VERSION:
        editions = [version, EVERETT_FOX_PROPHETS if book in prophets else EVERETT_FOX_VERSION, None]
    elif book in torah:
        editions = [EVERETT_FOX_VERSION, None]
    elif book in prophets:
        editions = [EVERETT_FOX_PROPHETS, None]
    else:
        # Most of the Tanakh has no published Fox translation.
        editions = [None]
    hebrew = english = hebrew_title = english_title = ""
    resolved_ref = ref
    async with httpx.AsyncClient(timeout=API_TIMEOUT) as client:
        for edition in dict.fromkeys(editions):
            params = [
                ("version", "hebrew"),
                ("version", f"english|{edition.replace('_', ' ')}" if edition else "english"),
                ("fill_in_missing_segments", "0"),
                ("return_format", "text_only"),
            ]
            try:
                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                if not isinstance(payload, dict) or payload.get("error"):
                    continue
                candidates = payload.get("versions")
                if not isinstance(candidates, list):
                    continue
                candidate_ref = payload.get("ref")
                if isinstance(candidate_ref, str) and candidate_ref:
                    # Do not mix different passages across fallback requests.
                    if (hebrew or english) and normalize_reference(candidate_ref) != normalize_reference(resolved_ref):
                        continue
                    resolved_ref = candidate_ref
                for item in candidates:
                    if not isinstance(item, dict):
                        continue
                    language = _version_language(item)
                    text = _version_text(item.get("text"))
                    title = item.get("versionTitle")
                    if not text or not isinstance(title, str) or not title.strip():
                        continue
                    if language in {"he", "hebrew"} and not hebrew:
                        hebrew, hebrew_title = text, title
                    elif language in {"en", "english"}:
                        if edition and title.replace("_", " ") != edition.replace("_", " "):
                            # An ordinary fallback cannot masquerade as the
                            # specifically requested version.
                            continue
                        if not english or (_is_fox_title(title) and not _is_fox_title(english_title)):
                            english, english_title = text, title
                if hebrew and english:
                    break
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                logger.warning("[Sefaria] Edition retrieval failed for %s: %s", normalized_ref, exc)

    if not hebrew and not english:
        logger.warning("[Sefaria] No usable text for %s", normalized_ref)
        return None
    return {
        "ref": resolved_ref,
        "hebrew": hebrew,
        "hebrew_version_title": hebrew_title,
        "english": english,
        "version_title": english_title,
        "url": f"https://www.sefaria.org/{normalize_reference(resolved_ref)}",
        "is_fox": bool(english and _is_fox_title(english_title)),
    }


async def fetch_commentary(ref: str, commentators: Optional[List[str]] = None) -> List[Dict]:
    """
    Fetch rabbinic commentary for a biblical reference.
    
    Args:
        ref: Biblical reference
        commentators: Optional list of specific commentators (e.g., ["Rashi", "Ibn Ezra"])
    
    Returns:
        List of commentary objects with text and attribution
    """
    normalized_ref = normalize_reference(ref)
    url = f"{SEFARIA_API_BASE}/links/{normalized_ref}"
    
    async with httpx.AsyncClient(timeout=API_TIMEOUT) as client:
        try:
            resp = await client.get(url)
            
            if resp.status_code != 200:
                logger.error(f"[Sefaria] Failed to fetch commentary for {normalized_ref}: HTTP {resp.status_code}")
                return []
            
            data = resp.json()
            
            # Filter for commentary links
            commentary = []
            for link in data:
                if link.get("category") == "Commentary":
                    commentator = link.get("collectiveTitle", "")
                    
                    # Filter by commentators if specified
                    if commentators and commentator not in commentators:
                        continue
                    
                    commentary.append({
                        "ref": link.get("sourceRef"),
                        "text": link.get("text", ""),
                        "commentator": commentator,
                    })
            
            logger.info(f"[Sefaria] Found {len(commentary)} commentary entries for {normalized_ref}")
            return commentary
            
        except Exception as e:
            logger.error(f"[Sefaria] Exception fetching commentary for {ref}: {e}")
            return []


async def cache_to_hippocampus(ref: str, text_data: Dict, track: str) -> Optional[str]:
    """
    Lazy seed Sefaria text to Hippocampus for future similarity searches.
    Uses hippocampus.upsert_document() so the pgvector type is handled correctly.
    """
    from app.connections.pgvector_client import hippocampus
    from app.services.embeddings import embed_text

    try:
        # Build chunk with Hebrew + English
        chunk = f"{text_data['ref']}\n\n"
        if text_data['hebrew']:
            chunk += f"Hebrew: {text_data['hebrew']}\n\n"
        chunk += f"English: {text_data['english']}"

        # Same model and circuit as live research.
        embedding = await embed_text(chunk)

        # Upsert via the hippocampus client (handles pgvector type correctly)
        doc_id = await hippocampus.upsert_document(
            source_title=f"{text_data['ref']} ({text_data['version_title']})",
            track=track,
            chunk=chunk,
            embedding=embedding,
            source_url=text_data['url'],
            source_type="SEFARIA_TEXT",
            citation_author="Everett Fox (Translator)" if text_data['is_fox'] else "Sefaria",
            citation_year=1995 if text_data['is_fox'] else None,
            citation_archive_name="Sefaria / Schocken Books" if text_data['is_fox'] else "Sefaria.org",
        )

        logger.info(f"[Sefaria] Cached {ref} to Hippocampus: {doc_id}")
        return doc_id

    except Exception as e:
        logger.error(f"[Sefaria] Failed to cache {ref} to Hippocampus: {e}")
        return None


def normalize_reference(ref: str) -> str:
    """
    Normalize biblical reference for Sefaria API.
    
    Examples:
        "Isaiah 43:1" → "Isaiah.43.1"
        "Yeshayahu 43:1" → "Isaiah.43.1"
        "Genesis 1" → "Genesis.1"
    """
    # Map Hebrew names to English
    name_map = {
        "Yeshayahu": "Isaiah",
        "Yirmiyahu": "Jeremiah",
        "Yechezkel": "Ezekiel",
        "Bereshit": "Genesis",
        "Shemot": "Exodus",
        "Vayikra": "Leviticus",
        "Vayiqra": "Leviticus",
        "Va-yiqra": "Leviticus",
        "Bamidbar": "Numbers",
        "Devarim": "Deuteronomy",
        "Yehoshua": "Joshua",
        "Shoftim": "Judges",
        "Shmuel": "Samuel",
        "Melachim": "Kings",
        "Tehillim": "Psalms",
        "Psalm": "Psalms",
        "Mishlei": "Proverbs",
    }
    
    for hebrew, english in name_map.items():
        ref = re.sub(r"^(?:(I{1,2}|[12])[ .]+)?" + re.escape(hebrew) + r"(?=[ .])",
                     lambda match: ((match.group(1) + " ") if match.group(1) else "") + english,
                     ref.strip(), flags=re.IGNORECASE)
    
    # Normalize numbered books to the provider's Roman numeral form.
    ref = re.sub(r"^([12])(?=[ .])", lambda m: "I" if m.group(1) == "1" else "II", ref)
    # Keep multiword titles intact before the numeric address (Sefaria's
    # conventional URI format is I_Samuel.3.1 or Song_of_Songs.1.1).
    address = re.fullmatch(r"(.+?)[ .]+(\d+(?:[.:]\d+)?(?:[-–]\d+(?:[.:]\d+)?)?)", ref.strip())
    if address:
        book, numbers = address.groups()
        return re.sub(r"[ .]+", "_", book) + "." + numbers.replace(":", ".").replace("–", "-")
    ref = re.sub(r"[\s:]+", ".", ref.strip())
    
    return ref


def extract_text(data) -> str:
    """
    Extract text from Sefaria response (handles string, flat list, or nested list).

    Sefaria returns:
    - A string for single verses
    - A flat list of strings for verse ranges (["verse1", "verse2"])
    - A nested list for chapter-level refs ([["v1", "v2"], ["v3"]])
    """
    if isinstance(data, list):
        parts = []
        for item in data:
            if isinstance(item, list):
                parts.extend(str(v) for v in item if v)
            elif item:
                parts.append(str(item))
        raw = " ".join(parts)
    else:
        raw = str(data) if data else ""
    # Sefaria text frequently includes presentation markup such as poetry
    # indents, <small>, and <br>. The app renders plain text, so normalize it at
    # the adapter boundary instead of leaking tags into every lesson consumer.
    raw = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    raw = re.sub(r"<[^>]+>", "", raw)
    return "\n".join(part.strip() for part in html.unescape(raw).splitlines() if part.strip())


def detect_biblical_reference(topic: str) -> Optional[str]:
    """
    Detect if topic contains a biblical reference.
    
    Args:
        topic: Lesson topic string
    
    Returns:
        Normalized reference or None
        
    Examples:
        "Tell me about Genesis 1:1" → "Genesis.1.1"
        "Isaiah 43:1 - Fear not" → "Isaiah.43.1"
        "Yeshayahu 43" → "Isaiah.43"
    """
    # Pattern: "Book Chapter:Verse" or "Book Chapter"
    # Supports both English and Hebrew book names
    pattern = r'(Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Samuel|Kings|Isaiah|Jeremiah|Ezekiel|Psalms|Proverbs|Yeshayahu|Yirmiyahu|Yechezkel|Bereshit|Shemot|Vayikra|Vayiqra|Va-yiqra|Bamidbar|Devarim|Yehoshua|Shoftim|Shmuel|Melachim|Tehillim|Mishlei)\s+(\d+)(?::(\d+(?:-\d+)?))?'
    
    match = re.search(pattern, topic, re.IGNORECASE)
    if match:
        book, chapter, verse = match.groups()
        ref = f"{book} {chapter}"
        if verse:
            ref += f":{verse}"
        return normalize_reference(ref)
    
    return None


def format_sefaria_content(sefaria_data: Dict, grade_level: str = "8") -> str:
    """
    Format Sefaria text in Adeline's voice for Discipleship.
    
    Args:
        sefaria_data: Result from fetch_biblical_text()
        grade_level: Student grade level for appropriate formatting
    
    Returns:
        Formatted content string ready for NARRATIVE block
    """
    hebrew = sefaria_data['hebrew']
    english = sefaria_data['english']
    ref = sefaria_data['ref']
    
    content = f"**{ref}**\n\n"
    
    if hebrew:
        content += f"*Hebrew:* {hebrew}\n\n"
    
    content += f"{english}\n\n"
    
    if sefaria_data['is_fox']:
        content += "*This is Everett Fox's translation — it preserves the rhythm and feel of the Hebrew original. "
        content += "Fox keeps Hebrew names (YHWH, Ya'akov, Yisrael) and the poetic structure intact.*\n\n"
    
    return content
