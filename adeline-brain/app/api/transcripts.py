"""
Transcripts API — /transcripts/*

GET /transcripts/generate/{student_id}
    Exports historical journal activity, recorded standards, and references.
    This is an activity report, not a credit transcript.

GET /transcripts/{student_id}/official/download
    Exports the learner's sealed parent-approved course awards.
"""
import io
import logging
from datetime import date
from xml.sax.saxutils import escape, quoteattr

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.middleware import verify_student_access
from app.connections.curriculum_graph import curriculum_graph
from app.connections.journal_store import journal_store
from app.config import get_db_conn
from app.services.transcript_pdf import build_official_transcript_pdf

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/transcripts", tags=["transcripts"])

TRACK_LABELS: dict[str, str] = {
    "CREATION_SCIENCE":     "Track 1 — God's Creation & Science",
    "HEALTH_NATUROPATHY":   "Track 2 — Health & Naturopathy",
    "HOMESTEADING":         "Track 3 — Homesteading & Stewardship",
    "GOVERNMENT_ECONOMICS": "Track 4 — Government & Economics",
    "JUSTICE_CHANGEMAKING": "Track 5 — Justice & Change-making",
    "DISCIPLESHIP":         "Track 6 — Discipleship & Discernment",
    "TRUTH_HISTORY":        "Track 7 — Truth-Based History",
    "ENGLISH_LITERATURE":   "Track 8 — English Language & Literature",
    "APPLIED_MATHEMATICS":  "Track 9 — Applied Mathematics",
    "CREATIVE_ECONOMY":     "Track 10 — Creative Economy",
}


def _build_pdf(
    student_id: str,
    track_progress: dict[str, int],
    mastered_standards: list[dict],
    evidence_sources: list[dict],
) -> bytes:
    """
    Generate a historical activity PDF; no academic credit is inferred.
    Returns the PDF as bytes.
    """
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        HRFlowable,
        PageBreak,
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=1.1 * inch,
        rightMargin=1.1 * inch,
        topMargin=1.0 * inch,
        bottomMargin=1.0 * inch,
    )

    INK    = colors.HexColor("#2C2318")
    PARA   = colors.HexColor("#9A3F4A")  # Paradise
    ACCENT = colors.HexColor("#BD6809")  # Papaya

    title_style = ParagraphStyle(
        "Title", fontName="Times-Bold", fontSize=18, textColor=INK,
        spaceAfter=4, alignment=1,
    )
    sub_style = ParagraphStyle(
        "Sub", fontName="Times-Italic", fontSize=10, textColor=INK,
        spaceAfter=2, alignment=1,
    )
    section_style = ParagraphStyle(
        "Section", fontName="Times-Bold", fontSize=12, textColor=PARA,
        spaceBefore=14, spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "Body", fontName="Times-Roman", fontSize=10, textColor=INK,
        spaceAfter=4, leading=14,
    )
    small_style = ParagraphStyle(
        "Small", fontName="Times-Roman", fontSize=9, textColor=INK,
        spaceAfter=3, leading=12,
    )
    italic_style = ParagraphStyle(
        "Italic", fontName="Times-Italic", fontSize=9, textColor=INK,
        spaceAfter=3, leading=12,
    )

    story = []

    # ── OAS lookup: {track_id: [std_ids]} ────────────────────────────────────
    oas_by_track: dict[str, list[str]] = {}
    for s in mastered_standards:
        t_key = s.get("track", "")
        std_id = s.get("standard_id", s.get("std_id", ""))
        if t_key and std_id:
            oas_by_track.setdefault(t_key, []).append(std_id)

    # ── Cover header ──────────────────────────────────────────────────────────
    story.append(Paragraph("DEAR ADELINE", title_style))
    story.append(Paragraph("Classical Education Activity Record", sub_style))
    story.append(Paragraph("Truth-First · K-12 · Oklahoma", sub_style))
    story.append(Spacer(1, 0.15 * inch))
    story.append(HRFlowable(width="100%", thickness=1, color=PARA))
    story.append(Spacer(1, 0.1 * inch))

    story.append(Paragraph(f"Student ID:  {escape(student_id)}", body_style))
    story.append(Paragraph(f"Generated:   {date.today().strftime('%B %d, %Y')}", body_style))
    story.append(Spacer(1, 0.2 * inch))

    # ── 10-Track summary table ────────────────────────────────────────────────
    story.append(Paragraph("10-TRACK ACTIVITY SUMMARY", section_style))
    story.append(Paragraph(
        "Sealed journal activity records do not establish independent mastery, credit hours, or course awards. "
        "Use the approved-course transcript for recorded academic credit.",
        body_style,
    ))

    total_lessons = sum(track_progress.values())

    rows_data: list[list] = []
    rows_data.append([
        Paragraph("<b>Track</b>", body_style),
        Paragraph("<b>Journal Lessons Sealed</b>", body_style),
    ])

    grey_style = ParagraphStyle(
        "Grey", fontName="Times-Italic", fontSize=8,
        textColor=colors.HexColor("#999999"), leading=10,
    )

    for track_id, lesson_count in sorted(track_progress.items()):
        label = TRACK_LABELS.get(track_id, track_id)
        # Build track cell: bold name + greyed OAS primary code below
        oas_codes = oas_by_track.get(track_id, [])
        track_cell = [Paragraph(f"<b>{escape(label)}</b>", small_style)]
        if oas_codes:
            primary = oas_codes[0]
            track_cell.append(Paragraph(escape(str(primary)), grey_style))
        rows_data.append([
            track_cell,
            Paragraph(str(lesson_count), small_style),
        ])

    # Grand total row
    rows_data.append([
        Paragraph("<b>TOTAL</b>", body_style),
        Paragraph(f"<b>{total_lessons}</b>", body_style),
    ])

    col_widths = [4.3 * inch, 1.5 * inch]
    summary_table = Table(rows_data, colWidths=col_widths)
    summary_table.setStyle(TableStyle([
        ("FONTNAME",    (0, 0), (-1, 0),  "Times-Bold"),
        ("BACKGROUND",  (0, 0), (-1, 0),  colors.HexColor("#F0D9B0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#FDF8F0")]),
        ("BACKGROUND",  (0, -1), (-1, -1), colors.HexColor("#F0D9B0")),
        ("GRID",        (0, 0), (-1, -1), 0.5, colors.HexColor("#E3C07A")),
        ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",  (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 0.2 * inch))

    # ── OAS Standards mastered ────────────────────────────────────────────────
    if mastered_standards:
        story.append(Paragraph("OKLAHOMA ACADEMIC STANDARDS — RECORDED MASTERY", section_style))

        # Group by track
        by_track: dict[str, list[dict]] = {}
        for s in mastered_standards:
            t = s.get("track", "UNKNOWN")
            by_track.setdefault(t, []).append(s)

        for track_id, stds in sorted(by_track.items()):
            label = TRACK_LABELS.get(track_id, track_id)
            story.append(Paragraph(escape(str(label)), body_style))
            for std in stds:
                std_id = std.get("standard_id", std.get("std_id", ""))
                grade  = std.get("grade", "")
                text   = std.get("text", "")
                story.append(Paragraph(
                    f"&nbsp;&nbsp;&nbsp;{escape(str(std_id))} (Gr {escape(str(grade))}) — {escape(str(text))}",
                    italic_style,
                ))
            story.append(Spacer(1, 0.08 * inch))

    # ── Registrar's Seal ──────────────────────────────────────────────────────
    story.append(Spacer(1, 0.2 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=ACCENT))
    story.append(Spacer(1, 0.08 * inch))
    story.append(Paragraph(
        "RECORD SCOPE",
        ParagraphStyle(
            "Seal", fontName="Times-Bold", fontSize=10, textColor=ACCENT,
            spaceAfter=3,
        ),
    ))
    story.append(Paragraph(
        "This report preserves recorded activity, mastery records and references. "
        "It does not certify the source contents, academic credit, or external graduation eligibility.",
        italic_style,
    ))

    # ── Evidence Appendix ─────────────────────────────────────────────────────
    if evidence_sources:
        story.append(PageBreak())
        story.append(Paragraph("REFERENCES RECORDED IN THE JOURNAL", section_style))
        story.append(Paragraph(
            "These references are preserved from the journal. Their source type, contents, "
            "independent inspection and relevance are not certified by this export.",
            body_style,
        ))
        story.append(Spacer(1, 0.1 * inch))
        story.append(HRFlowable(width="100%", thickness=0.5, color=PARA))
        story.append(Spacer(1, 0.1 * inch))

        for i, src in enumerate(evidence_sources, start=1):
            title   = src.get("title", "Untitled Source")
            author  = src.get("author", "")
            year    = src.get("year", "")
            url     = src.get("url", "")
            track   = TRACK_LABELS.get(src.get("track", ""), src.get("track", ""))

            story.append(Paragraph(f"{i}. {escape(str(title))}", body_style))
            if author or year:
                cite = "    " + (f"{author}" if author else "")
                if year:
                    cite += f", {year}"
                story.append(Paragraph(escape(cite), italic_style))
            if track:
                story.append(Paragraph(f"    Track: {escape(str(track))}", small_style))
            if url:
                url = str(url)
                display = escape(url)
                if url.startswith(("http://", "https://")):
                    display = f'<link href={quoteattr(url)} color="blue">{display}</link>'
                story.append(Paragraph(f"    {display}", small_style))
            # OAS codes recorded for the track, not source-specific entailment.
            src_track = src.get("track", "")
            src_oas = oas_by_track.get(src_track, [])
            if src_oas:
                story.append(Paragraph(
                    "    Recorded track OAS codes: " + ",\u2009".join(escape(str(code)) for code in src_oas),
                    small_style,
                ))
            story.append(Spacer(1, 0.06 * inch))

    # ── Footer note ───────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.2 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E3C07A")))
    story.append(Spacer(1, 0.08 * inch))
    story.append(Paragraph(
        "Generated by Dear Adeline. Examine evidence and its limitations carefully "
        "(Deuteronomy 19:15). No credit was created by generating this report.",
        italic_style,
    ))

    doc.build(story)
    buf.seek(0)
    return buf.read()


@router.get("/generate/{student_id}")
async def generate_transcript(
    student_id: str,
    _user_id: str = Depends(verify_student_access),
):
    """
    Generate a historical journal activity report for a student.

    - Reads track progress from Postgres student_journal
    - Reads mastered OAS standards from Postgres
    - Reads stored primary sources from student_journal
    - Returns a streaming PDF download
    """
    logger.info(f"[/transcripts/generate] Generating transcript for {student_id}")

    try:
        # Parallel fetch
        import asyncio
        track_progress, evidence_sources, mastered_raw = await asyncio.gather(
            journal_store.get_track_progress(student_id),
            journal_store.get_all_sources(student_id),
            curriculum_graph.get_mastered_standards(student_id),
        )
    except Exception as e:
        logger.exception("[/transcripts/generate] Data fetch failed")
        raise HTTPException(status_code=500, detail="Activity report unavailable.") from e

    if not track_progress:
        raise HTTPException(
            status_code=404,
            detail=f"No sealed lessons found for student '{student_id}'.",
        )

    # Enrich mastered standards with standard_id key for the PDF builder
    mastered = [
        {**r, "standard_id": r.get("std_id", "")}
        for r in mastered_raw
    ]

    try:
        pdf_bytes = _build_pdf(
            student_id=student_id,
            track_progress=track_progress,
            mastered_standards=mastered,
            evidence_sources=evidence_sources,
        )
    except Exception as e:
        logger.exception("[/transcripts/generate] PDF build failed")
        raise HTTPException(status_code=500, detail="Activity report export failed.") from e

    logger.info(
        f"[/transcripts/generate] PDF ready — "
        f"{len(track_progress)} tracks, {len(mastered)} standards, "
        f"{len(evidence_sources)} sources, {len(pdf_bytes):,} bytes"
    )

    filename = f"adeline-transcript-{student_id}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                 "Cache-Control": "private, no-store"},
    )


@router.get("/{student_id}/official/download")
async def download_official_transcript(
    student_id: str,
    _user_id: str = Depends(verify_student_access),
):
    """Export only sealed course awards owned by the authorized learner.

    The same three learner-owned records are required as the registrar's
    recorded-course projection. Legacy activity/transcript history remains
    available through its original read endpoints; neither export writes credit.
    """
    try:
        conn = await get_db_conn()
        try:
            student = await conn.fetchrow(
                'SELECT id,name,"gradeLevel" FROM "User" WHERE id=$1 AND role=\'STUDENT\'',
                student_id,
            )
            if student is None:
                raise HTTPException(status_code=404, detail="Student not found.")
            courses = await conn.fetch(
                """
                SELECT t."courseTitle",t."completedAt",t."creditHours",t."gradeLetter"::text AS "gradeLetter"
                FROM "CourseAward" a
                JOIN "CourseScope" s ON s.id=a."scopeId" AND s."studentId"=a."studentId"
                JOIN "TranscriptEntry" t ON t.id=a."transcriptId" AND t."studentId"=a."studentId"
                WHERE a."studentId"=$1 AND t."sealedAt" IS NOT NULL
                ORDER BY a."approvedAt",a."scopeId"
                """,
                student_id,
            )
        finally:
            await conn.close()

        pdf_bytes = build_official_transcript_pdf(
            student=dict(student),
            transcript_entries=[{**dict(course), "isApproved": True} for course in courses],
            school_name="Dear Adeline",
            school_address="",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("[/transcripts/official] Export failed")
        raise HTTPException(status_code=500, detail="Transcript export failed.") from exc

    return StreamingResponse(
        io.BytesIO(pdf_bytes), media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="adeline-official-transcript.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{student_id}/portfolio/download")
async def download_portfolio(
    student_id: str,
    _user_id: str = Depends(verify_student_access),
):
    """
    Generate a Mastery Portfolio PDF — accomplishments, not assignments.

    Pulls sealed projects and activities from the journal, then renders
    them through the portfolio_generator PDF builder.
    """
    from app.services.portfolio_generator import build_mastery_portfolio_pdf

    logger.info(f"[/transcripts/portfolio] Generating portfolio for {student_id}")

    try:
        # Get student info
        from app.config import get_db_conn
        conn = await get_db_conn()
        try:
            student_row = await conn.fetchrow(
                'SELECT name, id, "gradeLevel" FROM "User" WHERE id = $1',
                student_id,
            )
        finally:
            await conn.close()

        student = {
            "name": student_row["name"] if student_row else student_id,
            "id": student_id,
            "gradeLevel": student_row["gradeLevel"] if student_row else "",
        }

        # Get portfolio items from journal (sealed projects + activities)
        portfolio_items = []

        # Sealed projects — stored with lesson_id prefix "project-"
        journal_entries = await journal_store.get_recent(student_id, limit=100)
        for entry in journal_entries:
            lesson_id = entry.get("lesson_id", "")
            if lesson_id.startswith("project-"):
                portfolio_items.append({
                    "title": entry.get("topic", lesson_id.replace("project-", "").replace("-", " ").title()),
                    "category": TRACK_LABELS.get(entry.get("track", ""), entry.get("track", "")),
                    "description": entry.get("reflection", ""),
                    "dateCompleted": entry.get("sealed_at", ""),
                })

        # Activities from the activities table
        try:
            conn = await get_db_conn()
            try:
                activities = await conn.fetch(
                    """
                    SELECT course_title, activity_description, primary_track,
                           credit_hours, activity_date, sealed_at
                    FROM activities
                    WHERE student_id = $1
                    ORDER BY sealed_at DESC
                    """,
                    student_id,
                )
                for act in activities:
                    portfolio_items.append({
                        "title": act["course_title"],
                        "category": TRACK_LABELS.get(act["primary_track"], act["primary_track"]),
                        "description": act["activity_description"],
                        "dateCompleted": str(act["activity_date"] or act["sealed_at"] or ""),
                        "impact": f"{act['credit_hours']} credit hours earned",
                    })
            finally:
                await conn.close()
        except Exception as e:
            logger.warning(f"[/transcripts/portfolio] Activities fetch failed (non-fatal): {e}")

        # Reading completions
        try:
            conn = await get_db_conn()
            try:
                readings = await conn.fetch(
                    """
                    SELECT rs."studentReflection", rs.completed_at, rs."minutesRead",
                           b.title, b.author, b.track
                    FROM "ReadingSession" rs
                    JOIN "Book" b ON rs."bookId" = b.id
                    WHERE rs."studentId" = $1 AND rs.status = 'finished'
                    ORDER BY rs.completed_at DESC
                    """,
                    student_id,
                )
                for r in readings:
                    hours = round((r["minutesRead"] or 0) / 60, 1)
                    portfolio_items.append({
                        "title": f"Read: {r['title']} by {r['author']}",
                        "category": TRACK_LABELS.get(r["track"] or "", r["track"] or "Literature"),
                        "description": r["studentReflection"] or "",
                        "dateCompleted": str(r["completed_at"] or ""),
                        "impact": f"{hours} hours of reading" if hours else "",
                    })
            finally:
                await conn.close()
        except Exception as e:
            logger.warning(f"[/transcripts/portfolio] Readings fetch failed (non-fatal): {e}")

    except Exception as e:
        logger.exception("[/transcripts/portfolio] Data fetch failed")
        raise HTTPException(status_code=500, detail=str(e))

    try:
        pdf_bytes = build_mastery_portfolio_pdf(student, portfolio_items)
    except Exception as e:
        logger.exception("[/transcripts/portfolio] PDF build failed")
        raise HTTPException(status_code=500, detail=f"Portfolio PDF generation failed: {e}")

    logger.info(
        f"[/transcripts/portfolio] PDF ready — {len(portfolio_items)} items, {len(pdf_bytes):,} bytes"
    )

    filename = f"adeline-portfolio-{student_id}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

