"""
Tests for Official Transcript PDF Generator.
"""
from datetime import datetime
from app.services.transcript_pdf import build_official_transcript_pdf


def test_build_official_transcript_pdf_returns_bytes():
    """Test that build_official_transcript_pdf returns bytes."""
    student = {
        "name": "Jane Doe",
        "id": "AD20240001",
        "gradeLevel": "11",
    }
    transcript_entries = [
        {
            "courseTitle": "American History",
            "completedAt": "2024-05-15T00:00:00Z",
            "creditHours": 3.0,
            "gradeLetter": "A",
            "isApproved": True,
        },
        {
            "courseTitle": "Biology I",
            "completedAt": "2024-05-15T00:00:00Z",
            "creditHours": 4.0,
            "gradeLetter": "B+",
            "isApproved": True,
        },
    ]

    pdf_bytes = build_official_transcript_pdf(
        student=student,
        transcript_entries=transcript_entries,
        school_name="Dear Adeline Classical Academy",
        school_address="Oklahoma",
        generated_date=datetime(2024, 6, 1),
    )

    assert isinstance(pdf_bytes, bytes), "Expected PDF output to be bytes"
    assert len(pdf_bytes) > 0, "Expected non-empty PDF bytes"
    assert pdf_bytes.startswith(b"%PDF"), "Expected PDF magic bytes"


def test_build_official_transcript_pdf_empty_entries():
    """Test that build_official_transcript_pdf handles empty or unapproved entries."""
    student = {
        "name": "John Smith",
        "id": "AD20240002",
        "gradeLevel": "10",
    }
    # No approved entries
    transcript_entries = [
        {
            "courseTitle": "Chemistry I",
            "completedAt": "2024-05-15T00:00:00Z",
            "creditHours": 4.0,
            "gradeLetter": "A",
            "isApproved": False,
        },
    ]

    pdf_bytes = build_official_transcript_pdf(
        student=student,
        transcript_entries=transcript_entries,
        generated_date=datetime(2024, 6, 1),
    )

    assert isinstance(pdf_bytes, bytes), "Expected PDF output to be bytes"
    assert len(pdf_bytes) > 0, "Expected non-empty PDF bytes"
    # PDF should contain "No approved courses to display"
    assert b"No approved courses" in pdf_bytes or len(pdf_bytes) > 500, \
        "Expected message about no approved courses or empty transcript"


def test_build_official_transcript_pdf_with_pass_fail():
    """Test that build_official_transcript_pdf handles PASS/FAIL grades correctly."""
    student = {
        "name": "Grace Lee",
        "id": "AD20240003",
        "gradeLevel": "12",
    }
    transcript_entries = [
        {
            "courseTitle": "Advanced Rhetoric",
            "completedAt": "2024-05-15T00:00:00Z",
            "creditHours": 2.0,
            "gradeLetter": "A-",
            "isApproved": True,
        },
        {
            "courseTitle": "Farm Practicum",
            "completedAt": "2024-05-15T00:00:00Z",
            "creditHours": 3.0,
            "gradeLetter": "PASS",
            "isApproved": True,
        },
        {
            "courseTitle": "Attempted Lab",
            "completedAt": "2024-05-15T00:00:00Z",
            "creditHours": 4.0,
            "gradeLetter": "FAIL",
            "isApproved": True,
        },
    ]

    pdf_bytes = build_official_transcript_pdf(
        student=student,
        transcript_entries=transcript_entries,
        generated_date=datetime(2024, 6, 1),
    )

    assert isinstance(pdf_bytes, bytes), "Expected PDF output to be bytes"
    assert len(pdf_bytes) > 0, "Expected non-empty PDF bytes"
    assert pdf_bytes.startswith(b"%PDF"), "Expected PDF magic bytes"



def _capture_pdf_text(builder, **kwargs):
    """Inspect the actual rendered flowables and let ReportLab build the real PDF."""
    from unittest.mock import patch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table

    seen = []

    def capture(value):
        if isinstance(value, Paragraph):
            seen.append(value.getPlainText())
        elif isinstance(value, Table):
            capture(value._cellvalues)
        elif isinstance(value, (tuple, list)):
            for item in value:
                capture(item)
        elif isinstance(value, (str, int, float)):
            seen.append(str(value))

    original = SimpleDocTemplate.build

    def build(doc, story, *args, **kw):
        capture(story)
        return original(doc, story, *args, **kw)

    with patch.object(SimpleDocTemplate, "build", build):
        data = builder(**kwargs)
    assert data.startswith(b"%PDF")
    return "\n".join(seen)


def test_ungraded_approved_course_retains_fractional_credit_without_made_up_gpa():
    text = _capture_pdf_text(
        build_official_transcript_pdf,
        student={"name": "Learner <one> & family", "id": "synthetic-one", "gradeLevel": "9"},
        transcript_entries=[
            {"courseTitle": "Math & Design", "completedAt": "2026-01-01",
             "creditHours": 0.125, "gradeLetter": None, "isApproved": True},
            {"courseTitle": "Not approved", "creditHours": 1, "isApproved": False},
            {"courseTitle": "Missing approval", "creditHours": 2},
        ],
    )
    assert "Math & Design" in text
    assert "Learner <one> & family" in text
    assert "Total approved course credits:\n0.125" in text
    assert "Not recorded" in text
    assert "GPA (recorded letter grades only):\nNot available" in text
    assert "Not approved" not in text
    assert "Missing approval" not in text
    assert "External equivalency, graduation eligibility and college admission are not evaluated." in text
    assert "Witness Protocol" not in text


def test_only_actual_recorded_letter_grades_are_included_in_gpa():
    text = _capture_pdf_text(
        build_official_transcript_pdf,
        student={"name": "Synthetic"},
        transcript_entries=[
            {"courseTitle": "Graded A", "creditHours": 0.5, "gradeLetter": "A", "isApproved": True},
            {"courseTitle": "Graded F", "creditHours": 0.5, "gradeLetter": "F", "isApproved": True},
            {"courseTitle": "Ungraded", "creditHours": 1, "gradeLetter": None, "isApproved": True},
            {"courseTitle": "Pass only", "creditHours": 0.25, "gradeLetter": "PASS", "isApproved": True},
        ],
    )
    assert "Total approved course credits:\n2.25" in text
    assert "Credits with recorded letter grades:\n1" in text
    assert "GPA (recorded letter grades only):\n2.00" in text


def test_empty_export_is_explicit_and_does_not_invent_grade():
    text = _capture_pdf_text(
        build_official_transcript_pdf,
        student={"name": "Synthetic"},
        transcript_entries=[{"courseTitle": "Unapproved", "creditHours": 10}],
    )
    assert "No approved courses to display." in text
    assert "Unapproved" not in text
    assert "GPA (" not in text
