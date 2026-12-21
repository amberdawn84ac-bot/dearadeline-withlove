from app.protocols.content_filter import should_return_document


def test_child_cannot_see_cointelpro():
    """10-year-old should not see COINTELPRO documents."""
    document = {
        "source_title": "FBI COINTELPRO Operations",
        "source_type": "DECLASSIFIED_GOV",
        "chunk": "FBI Director authorized COINTELPRO to disrupt civil rights organizations...",
    }

    assert not should_return_document(document, student_age=10)


def test_teen_can_see_cointelpro():
    """16-year-old should see COINTELPRO documents (Justice track context)."""
    document = {
        "source_title": "FBI COINTELPRO Operations",
        "source_type": "DECLASSIFIED_GOV",
        "chunk": "FBI Director authorized COINTELPRO to disrupt civil rights organizations...",
    }

    assert should_return_document(document, student_age=16)


def test_adult_can_see_all_documents():
    """18+ year-old can see all documents including sensitive ones."""
    sensitive_docs = [
        {
            "source_title": "CIA Assassination Plots",
            "chunk": "CIA operations included assassination attempts...",
        },
        {
            "source_title": "Torture Memoranda",
            "chunk": "Authorization of enhanced interrogation...",
        },
        {
            "source_title": "NSA Surveillance Programs",
            "chunk": "Warrantless mass surveillance without oversight...",
        },
    ]

    for doc in sensitive_docs:
        assert should_return_document(doc, student_age=18)


def test_unknown_age_restricts_sensitive_material_only():
    for age in (None, -1, "18", False, 999, 17.5):
        assert not should_return_document({"chunk": "surveillance"}, age)
        assert should_return_document({"source_title": "Fractions"}, age)
    for phrase in ("war crimes", "war_crimes", "war-crimes"):
        assert not should_return_document({"snippet": phrase})
        assert should_return_document({"snippet": phrase}, 14)


def test_operations_boundary():
    for doc in ({"source_title": "CIA operations"},
                {"witness_citation": {"archive_name": "CIA_FOIA"}, "chunk": "Covert action"}):
        assert not should_return_document(doc, 17)
        assert should_return_document(doc, 18)
