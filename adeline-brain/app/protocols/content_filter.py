"""Content filtering protocol for age-appropriate document access."""
import re
from typing import Dict, Optional

# Sensitive keywords mapped to minimum age gate
# Students below this age will not see documents containing these keywords
SENSITIVE_KEYWORDS = {
    # Justice track (power capture, surveillance, human rights violations)
    "cointelpro": 14,  # FBI surveillance of civil rights groups → ages 14+
    "assassination": 15,  # Political/state assassination plots → ages 15+
    "torture": 15,  # Enhanced interrogation / torture → ages 15+
    "surveillance": 13,  # Government surveillance (lower threshold for awareness) → ages 13+

    # Health track (sensitive medical content)
    "abortion": 14,  # Reproductive health decisions → ages 14+
    "euthanasia": 15,  # End-of-life decisions → ages 15+
    "substance_abuse": 13,  # Drug/alcohol addiction → ages 13+

    # Other sensitive topics
    "sexual_abuse": 15,  # Child exploitation, sexual assault → ages 15+
    "genocide": 14,  # Mass atrocities → ages 14+
    "war_crimes": 14,  # International humanitarian law violations → ages 14+
}


def should_return_document(
    document: Dict,
    student_age: Optional[int] = None,
) -> bool:
    """Apply topic thresholds even when a learner has no usable age."""
    age = student_age if type(student_age) is int and 0 <= student_age <= 120 else 0
    text = " ".join(str(document.get(k) or "") for k in
                    ("source_title", "title", "chunk", "snippet")).casefold()
    normalized = re.sub(r"[\W_]+", " ", text)
    citation = document.get("witness_citation") or {}
    archive = document.get("citation_archive_name") or citation.get("archive_name")
    if age < 18 and (archive == "CIA_FOIA" or re.search(r"\bcia\b|central intelligence agency", normalized)):
        if re.search(r"\b(operations?|covert|assassinat\w*|torture|interrogation\w*|rendition\w*)\b", normalized):
            return False
    return all(age >= minimum or keyword.replace("_", " ") not in normalized
               for keyword, minimum in SENSITIVE_KEYWORDS.items())
