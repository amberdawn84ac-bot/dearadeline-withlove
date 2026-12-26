"""
Reading Session API — /api/reading-session endpoints for Bookshelf v1
Manages reading sessions: start books, update progress, mark complete, view shelf.

Endpoints:
  POST /api/reading-session               — Start a new reading session
  PATCH /api/reading-session/{id}        — Update session progress/status
  GET /api/reading-session                — Get student's bookshelf (grouped by status)

All endpoints require Authorization header with student_id or X-User-Id header.
"""
import json
import logging
import uuid
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field

from app.api.middleware import get_current_user_id


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/reading-session", tags=["reading-session"])

# The live table can predate the columns this module reads. Prisma recorded
# 20260404 as applied without adding them. Add the missing ones once per process
# so a book can be started even if migrate deploy did not reach this release.
_COLUMNS_READY = False
_COLUMN_STATEMENTS = (
    'ALTER TABLE "ReadingSession" ADD COLUMN IF NOT EXISTS "studentReflection" TEXT',
    'ALTER TABLE "ReadingSession" ADD COLUMN IF NOT EXISTS "minutesRead" INTEGER NOT NULL DEFAULT 0',
    'ALTER TABLE "ReadingSession" ADD COLUMN IF NOT EXISTS "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP',
    'ALTER TABLE "ReadingSession" ADD COLUMN IF NOT EXISTS "progressRevision" INTEGER NOT NULL DEFAULT 0',
    'ALTER TABLE "ReadingSession" ADD COLUMN IF NOT EXISTS "readingSeconds" INTEGER NOT NULL DEFAULT 0',
    '''ALTER TABLE "ReadingSession" ADD COLUMN IF NOT EXISTS "bookmarks" JSONB NOT NULL DEFAULT '[]'::jsonb''',
)


# ── Request / Response Models ───────────────────────────────────────────────────

class SessionCreateRequest(BaseModel):
    """Request to start a new reading session."""
    book_id: str = Field(..., description="UUID of the book")
    status: str = Field(default="reading", description="Status: 'reading', 'finished', or 'wishlist'")
    expected_student_id: Optional[str] = None


class Bookmark(BaseModel):
    cfi: str = Field(min_length=1, max_length=2048)
    chapter: str = Field(max_length=2048)


class ReadingCheckpoint(BaseModel):
    revision: int = Field(ge=0)
    current_location: Optional[str] = Field(default=None, max_length=2048)
    reading_seconds: int = Field(ge=0, le=2_000_000_000)
    bookmarks: List[Bookmark] = Field(default_factory=list, max_length=100)
    expected_student_id: str


class SessionResponse(BaseModel):
    """Response from POST (create) and PATCH (update)."""
    id: str
    student_id: str
    book_id: str
    status: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    pages_read: int = 0
    total_pages: Optional[int] = None
    current_location: Optional[str] = None
    student_reflection: Optional[str] = None
    reading_minutes: int = 0
    reading_seconds: int = 0
    progress_revision: int = 0
    bookmarks: List[Bookmark] = Field(default_factory=list)


class BookInShelf(BaseModel):
    """Book metadata included in shelf response."""
    id: str
    title: str
    author: str
    lexile_level: Optional[int] = None
    grade_band: Optional[str] = None
    track: Optional[str] = None
    cover_url: Optional[str] = None


class SessionDetailResponse(BaseModel):
    """Session with embedded book details for shelf view."""
    id: str
    book_id: str
    book: BookInShelf
    status: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    pages_read: int = 0
    total_pages: Optional[int] = None
    current_location: Optional[str] = None
    student_reflection: Optional[str] = None
    reading_minutes: int = 0
    reading_seconds: int = 0
    progress_revision: int = 0
    bookmarks: List[Bookmark] = Field(default_factory=list)


class ShelfResponse(BaseModel):
    """Grouped reading sessions by status."""
    reading: List[SessionDetailResponse] = []
    finished: List[SessionDetailResponse] = []
    wishlist: List[SessionDetailResponse] = []


# ── Helpers ─────────────────────────────────────────────────────────────────────

from contextlib import asynccontextmanager  # noqa: E402

@asynccontextmanager
async def _get_conn():
    """Get an asyncpg connection for reading session queries."""
    from app.config import get_db_conn
    conn = await get_db_conn()
    try:
        yield conn
    finally:
        await conn.close()


async def _ensure_reading_session_columns(conn) -> None:
    """Make the bookshelf table match the columns this API reads and writes."""
    global _COLUMNS_READY
    if _COLUMNS_READY:
        return
    for statement in _COLUMN_STATEMENTS:
        await conn.execute(statement)
    _COLUMNS_READY = True


def _checkpoint_fields(row):
    bookmarks = row.get("bookmarks") or []
    if isinstance(bookmarks, str):
        bookmarks = json.loads(bookmarks)
    return dict(
        reading_seconds=max(row.get("readingSeconds") or 0, (row.get("minutesRead") or 0) * 60),
        progress_revision=row.get("progressRevision") or 0,
        bookmarks=bookmarks,
    )


# Exact allowlist matching learningVault.ts; no client-supplied metadata or URLs.
_CURATED_BOOKS = {
    "just-so-stories": ("Just So Stories", "Rudyard Kipling"),
    "childrens-gardening": ("The Children's Book of Gardening", "Mrs. Alfred Sidgwick and Mrs. Paynter"),
    "plants-and-their-children": ("Plants and Their Children", "Frances Theodora Parsons"),
    "book-of-herbs": ("The Book of Herbs", "Rosalind Northcote"),
    "manual-of-gardening": ("Manual of Gardening", "L. H. Bailey"),
    "childs-history-world": ("A Child's History of the World", "V. M. Hillyer"),
}


async def _resolve_book(conn, book_id, student_id):
    if book_id not in _CURATED_BOOKS:
        return await conn.fetchrow('SELECT id FROM "Book" WHERE id = $1', book_id)
    title, author = _CURATED_BOOKS[book_id]
    # Reuse the student's existing imported edition if present. Otherwise prefer
    # the stable catalog ID; concurrent first opens cannot create duplicates.
    existing = await conn.fetchrow(
        '''SELECT b.id FROM "Book" b
           LEFT JOIN "ReadingSession" rs ON rs."bookId" = b.id AND rs."studentId" = $3
           WHERE lower(b.title) = lower($1) AND lower(b.author) = lower($2)
           ORDER BY (rs.id IS NOT NULL) DESC, (b.id = $4) DESC, b.id LIMIT 1''',
        title, author, student_id, book_id,
    )
    if existing:
        return existing
    await conn.execute(
        '''INSERT INTO "Book" (id, title, author, track, "updatedAt")
           VALUES ($1, $2, $3, 'ENGLISH_LITERATURE', NOW()) ON CONFLICT (id) DO NOTHING''',
        book_id, title, author,
    )
    return await conn.fetchrow('SELECT id FROM "Book" WHERE id = $1', book_id)


# ── POST /api/reading-session ────────────────────────────────────────────────────

@router.post("", status_code=201, response_model=SessionResponse)
async def create_reading_session(
    payload: SessionCreateRequest,
    student_id: str = Depends(get_current_user_id),
) -> SessionResponse:
    """
    Start a new reading session for a book.

    Request Body:
    - book_id: UUID of the book to start reading
    - status: 'reading', 'finished', or 'wishlist' (default: 'reading')

    Returns:
    - 201 Created with new session details
    - 409 Conflict if session already exists (with existing session_id in detail)

    Errors:
    - 401: Missing/invalid Authorization
    - 404: Book not found
    - 500: Database error
    """

    if payload.expected_student_id is not None and payload.expected_student_id != student_id:
        raise HTTPException(status_code=403, detail="Active reading account changed")

    # Validate status
    valid_statuses = {"reading", "finished", "wishlist"}
    if payload.status not in valid_statuses:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of {valid_statuses}",
        )

    session_id = str(uuid.uuid4())

    async with _get_conn() as conn:
        await _ensure_reading_session_columns(conn)
        # Check if book exists
        book_row = await _resolve_book(conn, payload.book_id, student_id)
        if not book_row:
            logger.warning(f"[ReadingSession] Book not found: {payload.book_id}")
            raise HTTPException(
                status_code=404,
                detail=f"Book not found: {payload.book_id}",
            )

        book_id = book_row['id']
        # Try to insert new session with ON CONFLICT DO NOTHING
        result = await conn.fetchrow(
            """
            INSERT INTO "ReadingSession" (
                id, "studentId", "bookId", status, "startedAt", "updatedAt"
            ) VALUES ($1, $2, $3, $4, NOW(), NOW())
            ON CONFLICT ("studentId", "bookId") DO NOTHING
            RETURNING id, "studentId", "bookId", status, "startedAt",
                      "completedAt", "pagesRead", "totalPages",
                      "currentLocation", "studentReflection", "minutesRead", "readingSeconds", "progressRevision", "bookmarks"
            """,
            session_id, student_id, book_id, payload.status,
        )

        # If no rows returned, session already exists — fetch it
        if not result:
            existing = await conn.fetchrow(
                """
                SELECT id, "studentId", "bookId", status, "startedAt",
                       "completedAt", "pagesRead", "totalPages",
                       "currentLocation", "studentReflection", "minutesRead", "readingSeconds", "progressRevision", "bookmarks"
                FROM "ReadingSession"
                WHERE "studentId" = $1 AND "bookId" = $2
                """,
                student_id, book_id,
            )

            if existing:
                logger.info(
                    f"[ReadingSession] Session already exists: "
                    f"student={student_id}, book={payload.book_id}, session={existing['id']}"
                )
                # Starting a book is idempotent. A duplicate tap or a restored
                # browser session must resume instead of trapping the reader on
                # an HTTP 409. Moving wishlist → reading is also safe here.
                if existing["status"] == "wishlist" and payload.status == "reading":
                    result = await conn.fetchrow(
                        '''
                        UPDATE "ReadingSession" SET status = 'reading', "updatedAt" = NOW()
                        WHERE id = $1
                        RETURNING id, "studentId", "bookId", status, "startedAt",
                                  "completedAt", "pagesRead", "totalPages",
                                  "currentLocation", "studentReflection", "minutesRead", "readingSeconds", "progressRevision", "bookmarks"
                        ''',
                        existing["id"],
                    )
                else:
                    result = existing
            else:
                # Should not happen, but handle gracefully
                logger.error(
                    "[ReadingSession] Unexpected state: "
                    "insert returned no rows but select also returned no rows"
                )
                raise HTTPException(status_code=500, detail="Database error")

    logger.info(
        f"[ReadingSession] Created session: "
        f"id={session_id}, student={student_id}, book={payload.book_id}, status={payload.status}"
    )

    return SessionResponse(
        id=result["id"],
        student_id=result["studentId"],
        book_id=result["bookId"],
        status=result["status"],
        started_at=result["startedAt"].isoformat() if result["startedAt"] else None,
        completed_at=result["completedAt"].isoformat() if result["completedAt"] else None,
        pages_read=result["pagesRead"] or 0,
        total_pages=result["totalPages"],
        current_location=result["currentLocation"],
        student_reflection=result["studentReflection"],
        reading_minutes=result["minutesRead"] or 0,
        **_checkpoint_fields(result),
    )


# ── PATCH /api/reading-session/{id} ──────────────────────────────────────────────

class SessionUpdateRequest(BaseModel):
    """Request to update a reading session (all fields optional)."""
    status: Optional[str] = None
    current_location: Optional[str] = None
    pages_read: Optional[int] = None
    reading_minutes: Optional[int] = Field(default=None, ge=0, le=33_000_000)
    student_reflection: Optional[str] = None
    total_pages: Optional[int] = None


@router.patch("/{session_id}", response_model=SessionResponse)
async def update_reading_session(
    session_id: str,
    payload: SessionUpdateRequest,
    student_id: str = Depends(get_current_user_id),
) -> SessionResponse:
    """
    Update a reading session's progress or mark it complete.

    URL Parameters:
    - session_id: UUID of the session to update

    Request Body (all optional):
    - status: New status ('reading', 'finished', 'wishlist')
    - current_location: EPUB CFI or page reference
    - pages_read: Pages read so far
    - total_pages: Total pages in book (can be set on first update)
    - reading_minutes: Cumulative reading time
    - student_reflection: Student's note/rating

    Returns:
    - 200 OK with updated session
    - Auto-sets completed_at when status='finished' (if not already set)

    Errors:
    - 401: Missing/invalid Authorization
    - 403: Session doesn't belong to this student
    - 404: Session not found
    - 422: Invalid status value
    - 500: Database error
    """

    # Validate status if provided
    if payload.status is not None:
        valid_statuses = {"reading", "finished", "wishlist"}
        if payload.status not in valid_statuses:
            raise HTTPException(
                status_code=422,
                detail=f"status must be one of {valid_statuses}",
            )


    async with _get_conn() as conn:
        await _ensure_reading_session_columns(conn)
        # Verify session exists and belongs to student (security check)
        existing = await conn.fetchrow(
            """
            SELECT "studentId", status, "completedAt", "progressRevision"
            FROM "ReadingSession"
            WHERE id = $1
            """,
            session_id,
        )

        if not existing:
            logger.warning(f"[ReadingSession] Session not found: {session_id}")
            raise HTTPException(
                status_code=404,
                detail=f"Reading session not found: {session_id}",
            )

        if existing["studentId"] != student_id:
            logger.warning(
                f"[ReadingSession] Unauthorized update attempt: "
                f"session={session_id}, requester={student_id}, owner={existing['studentId']}"
            )
            raise HTTPException(
                status_code=403,
                detail="This reading session does not belong to you",
            )

        legacy_progress = payload.current_location is not None or payload.reading_minutes is not None
        if legacy_progress and existing.get("progressRevision", 0) > 0:
            raise HTTPException(status_code=409, detail="Reopen the reader to continue saving progress")

        # Bind only supplied fields, with contiguous parameter positions.
        # Prisma stores these IDs as text and timestamps are generated in Postgres.
        update_cols = ['"updatedAt" = NOW()']
        params = []
        for field, column in (
            ("status", "status"), ("current_location", "currentLocation"),
            ("pages_read", "pagesRead"), ("reading_minutes", "minutesRead"),
            ("student_reflection", "studentReflection"), ("total_pages", "totalPages"),
        ):
            value = getattr(payload, field)
            if value is not None:
                params.append(value)
                if field == "reading_minutes":
                    update_cols.append(f'"minutesRead" = GREATEST("minutesRead", ${len(params)})')
                    update_cols.append(f'"readingSeconds" = GREATEST("readingSeconds", ${len(params)} * 60)')
                else:
                    update_cols.append(f'"{column}" = ${len(params)}')

        if payload.status == "finished" and not existing["completedAt"]:
            update_cols.append('"completedAt" = NOW()')

        params.extend((session_id, student_id))
        update_clause = ", ".join(update_cols)
        revision_guard = 'AND "progressRevision" = 0' if legacy_progress else ''
        query = f"""
            UPDATE "ReadingSession"
            SET {update_clause}
            WHERE id = ${len(params) - 1} AND "studentId" = ${len(params)} {revision_guard}
            RETURNING id, "studentId", "bookId", status, "startedAt",
                      "completedAt", "pagesRead", "totalPages",
                      "currentLocation", "studentReflection", "minutesRead", "readingSeconds", "progressRevision", "bookmarks"
        """

        result = await conn.fetchrow(query, *params)

        if not result:
            if legacy_progress:
                raise HTTPException(status_code=409, detail="Reopen the reader to continue saving progress")
            logger.error(
                f"[ReadingSession] Update returned no rows: "
                f"session={session_id}, student={student_id}"
            )
            raise HTTPException(status_code=500, detail="Failed to update session")

        # ── Award reading credit if finished with reflection ─────────
        if (
            (payload.status == "finished" or payload.student_reflection is not None)
            and result["status"] == "finished"
            and result["studentReflection"]
            and result["studentReflection"].strip()
        ):
            try:
                from app.services.reading_credit import award_reading_credit
                book_row = await conn.fetchrow(
                    '''SELECT title, track, COALESCE(to_jsonb(b)->>'lexile_level', to_jsonb(b)->>'lexileLevel')::int AS lexile_level FROM "Book" b WHERE id = $1''',
                    result["bookId"],
                )
                if book_row:
                    student_row = await conn.fetchrow(
                        'SELECT "gradeLevel" FROM "User" WHERE id = $1',
                        student_id,
                    )
                    grade_level = int(student_row["gradeLevel"]) if student_row and student_row["gradeLevel"] else 8

                    evidence_result = await award_reading_credit(
                        session_id=session_id,
                        student_id=student_id,
                        book_id=str(result["bookId"]),
                        book_title=book_row["title"],
                        book_track=book_row["track"] or "ELECTIVES",
                        book_lexile=book_row["lexile_level"] or 0,
                        reading_minutes=result["minutesRead"] or 0,
                        student_reflection=result["studentReflection"],
                        grade_level=grade_level,
                        completed_at=result["completedAt"],
                    )
                    logger.info(
                        "[ReadingSession] Reading evidence recorded: %s",
                        evidence_result,
                    )
            except Exception as e:
                logger.error(f"[ReadingSession] Reading evidence recording failed: {e}")

    logger.info(
        f"[ReadingSession] Updated session: "
        f"id={session_id}, student={student_id}, "
        f"status={result['status']}, pages={result['pagesRead']}"
    )

    return SessionResponse(
        id=result["id"],
        student_id=result["studentId"],
        book_id=result["bookId"],
        status=result["status"],
        started_at=result["startedAt"].isoformat() if result["startedAt"] else None,
        completed_at=result["completedAt"].isoformat() if result["completedAt"] else None,
        pages_read=result["pagesRead"] or 0,
        total_pages=result["totalPages"],
        current_location=result["currentLocation"],
        student_reflection=result["studentReflection"],
        reading_minutes=result["minutesRead"] or 0,
        **_checkpoint_fields(result),
    )


@router.patch("/{session_id}/progress", response_model=SessionResponse)
async def save_reading_checkpoint(
    session_id: str,
    payload: ReadingCheckpoint,
    student_id: str = Depends(get_current_user_id),
) -> SessionResponse:
    """Atomic, owner-scoped checkpoint; never changes shelf status or awards credit."""
    if payload.expected_student_id != student_id:
        raise HTTPException(status_code=403, detail="Active reading account changed")
    bookmarks = [bookmark.model_dump() for bookmark in payload.bookmarks]
    if len({bookmark["cfi"] for bookmark in bookmarks}) != len(bookmarks):
        raise HTTPException(status_code=422, detail="Duplicate bookmark")
    async with _get_conn() as conn:
        await _ensure_reading_session_columns(conn)
        async with conn.transaction():
            row = await conn.fetchrow(
                'SELECT * FROM "ReadingSession" WHERE id = $1 FOR UPDATE', session_id,
            )
            if not row:
                raise HTTPException(status_code=404, detail="Reading session not found")
            if row["studentId"] != student_id:
                raise HTTPException(status_code=403, detail="This reading session does not belong to you")
            saved = _checkpoint_fields(row)
            seconds = max(saved["reading_seconds"], payload.reading_seconds)
            location = payload.current_location if payload.current_location is not None else row["currentLocation"]
            same = (
                location == row["currentLocation"]
                and seconds == saved["reading_seconds"]
                and bookmarks == saved["bookmarks"]
            )
            if payload.revision != saved["progress_revision"] and not same:
                raise HTTPException(status_code=409, detail="Reading progress changed on another device. Reopen the book to resume.")
            if not same or saved["progress_revision"] == 0:
                row = await conn.fetchrow(
                    '''UPDATE "ReadingSession"
                       SET "currentLocation" = $1, "readingSeconds" = $2,
                           "minutesRead" = $2 / 60, "bookmarks" = $3::jsonb,
                           "progressRevision" = "progressRevision" + 1, "updatedAt" = NOW()
                       WHERE id = $4 AND "studentId" = $5 RETURNING *''',
                    location, seconds, json.dumps(bookmarks), session_id, student_id,
                )
    return SessionResponse(
        id=row["id"], student_id=row["studentId"], book_id=row["bookId"],
        status=row["status"], started_at=row["startedAt"].isoformat() if row["startedAt"] else None,
        completed_at=row["completedAt"].isoformat() if row["completedAt"] else None,
        pages_read=row["pagesRead"] or 0, total_pages=row["totalPages"],
        current_location=row["currentLocation"], student_reflection=row["studentReflection"],
        reading_minutes=row["minutesRead"] or 0, **_checkpoint_fields(row),
    )


# ── GET /api/reading-session ─────────────────────────────────────────────────────

@router.get("", response_model=ShelfResponse)
async def get_reading_shelf(
    status: Optional[str] = Query(None, description="Filter by status: 'reading', 'finished', 'wishlist', or None for all"),
    student_id: str = Depends(get_current_user_id),
) -> ShelfResponse:
    """
    Get student's bookshelf: all reading sessions grouped by status.

    Query Parameters:
    - status: Optional filter ('reading', 'finished', 'wishlist', or None for all)

    Returns:
    - ShelfResponse with reading/finished/wishlist arrays
    - Each session includes book details (title, author, lexile, track, cover)

    Errors:
    - 401: Missing/invalid Authorization
    - 500: Database error
    """

    if status is not None:
        valid_statuses = {"reading", "finished", "wishlist"}
        if status not in valid_statuses:
            raise HTTPException(
                status_code=422,
                detail=f"status must be one of {valid_statuses}",
            )

    try:
        async with _get_conn() as conn:
            await _ensure_reading_session_columns(conn)
            # Query all sessions for this student (optionally filtered by status)
            if status:
                rows = await conn.fetch(
                    """
                    SELECT
                        rs.id, rs."studentId", rs."bookId", rs.status,
                        rs."startedAt", rs."completedAt", rs."pagesRead", rs."totalPages",
                        rs."currentLocation", rs."studentReflection", rs."minutesRead", rs."readingSeconds", rs."progressRevision", rs."bookmarks",
                        b.id as book_id, b.title, b.author,
                        COALESCE(to_jsonb(b)->>'lexile_level', to_jsonb(b)->>'lexileLevel')::int AS "lexileLevel",
                        COALESCE(to_jsonb(b)->>'grade_band', to_jsonb(b)->>'gradeBand') AS grade_band, b.track,
                        COALESCE(to_jsonb(b)->>'coverUrl', to_jsonb(b)->>'coverImageUrl') AS "coverUrl"
                    FROM "ReadingSession" rs
                    JOIN "Book" b ON rs."bookId" = b.id
                    WHERE rs."studentId" = $1 AND rs.status = $2
                    ORDER BY rs."startedAt" DESC
                    """,
                    student_id, status,
                )
            else:
                rows = await conn.fetch(
                    """
                    SELECT
                        rs.id, rs."studentId", rs."bookId", rs.status,
                        rs."startedAt", rs."completedAt", rs."pagesRead", rs."totalPages",
                        rs."currentLocation", rs."studentReflection", rs."minutesRead", rs."readingSeconds", rs."progressRevision", rs."bookmarks",
                        b.id as book_id, b.title, b.author,
                        COALESCE(to_jsonb(b)->>'lexile_level', to_jsonb(b)->>'lexileLevel')::int AS "lexileLevel",
                        COALESCE(to_jsonb(b)->>'grade_band', to_jsonb(b)->>'gradeBand') AS grade_band, b.track,
                        COALESCE(to_jsonb(b)->>'coverUrl', to_jsonb(b)->>'coverImageUrl') AS "coverUrl"
                    FROM "ReadingSession" rs
                    JOIN "Book" b ON rs."bookId" = b.id
                    WHERE rs."studentId" = $1
                    ORDER BY rs."startedAt" DESC
                    """,
                    student_id,
                )

        # Group by status
        reading_sessions = []
        finished_sessions = []
        wishlist_sessions = []

        for row in rows:
            session = SessionDetailResponse(
                id=row["id"],
                book_id=row["bookId"],
                status=row["status"],
                book=BookInShelf(
                    id=row["book_id"],
                    title=row["title"],
                    author=row["author"],
                    lexile_level=row.get("lexileLevel"),
                    grade_band=row.get("grade_band"),
                    track=row.get("track"),
                    cover_url=row.get("coverUrl"),
                ),
                started_at=row["startedAt"].isoformat() if row["startedAt"] else None,
                completed_at=row["completedAt"].isoformat() if row["completedAt"] else None,
                pages_read=row["pagesRead"] or 0,
                total_pages=row["totalPages"],
                current_location=row["currentLocation"],
                student_reflection=row["studentReflection"],
                reading_minutes=row["minutesRead"] or 0,
                **_checkpoint_fields(row),
            )

            if row["status"] == "reading":
                reading_sessions.append(session)
            elif row["status"] == "finished":
                finished_sessions.append(session)
            elif row["status"] == "wishlist":
                wishlist_sessions.append(session)

        logger.info(
            f"[ReadingSession/Shelf] Retrieved shelf for student={student_id}: "
            f"reading={len(reading_sessions)}, finished={len(finished_sessions)}, "
            f"wishlist={len(wishlist_sessions)}"
        )

        return ShelfResponse(
            reading=reading_sessions,
            finished=finished_sessions,
            wishlist=wishlist_sessions,
        )
    
    except Exception as e:
        logger.error(f"[ReadingSession/Shelf] Failed to fetch shelf for student={student_id}: {e}")
        raise HTTPException(status_code=503, detail="Reading shelf is temporarily unavailable") from e
