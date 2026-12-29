"""The extracted contracts remain API-compatible and independently exercisable."""
import pytest
from fastapi import HTTPException

from app.api import classrooms, learning_plan
from app.curriculum import classroom_authoring_contract as authoring
from app.curriculum import classroom_drafts as drafts
from app.schemas import learning_plan as schemas


def test_existing_api_imports_are_compatible():
    assert classrooms.authoring_contract is authoring.authoring_contract
    assert classrooms.validate_draft is authoring.validate_draft
    assert classrooms.ClassroomDraftBody is drafts.ClassroomDraftBody
    assert learning_plan.LearningPlanResponse is schemas.LearningPlanResponse
    assert learning_plan.FamilyInvestigationQueueRequest is schemas.FamilyInvestigationQueueRequest
    assert set(schemas.FamilyInvestigationQueueRequest.model_json_schema()["required"]) == {
        "household_id", "canonical_topic", "track"
    }


def test_draft_slots_enforce_channel_and_payload_revision():
    doc = {}
    key = "submission-one"
    work = {"submission_key": key, "text": "learner's own observation", "activity": None}
    drafts.put_draft_slot(doc, "scene-one", "work", {"revision": 2, "value": work})
    drafts.check_draft_submission(doc, "scene-one", "work", key, work["text"], None, 2)
    assert drafts.draft_slot(doc, "scene-one", "question") == {"revision": 0, "value": None}
    with pytest.raises(HTTPException) as stale:
        drafts.check_draft_submission(doc, "scene-one", "work", key, work["text"], None, 1)
    assert stale.value.status_code == 409
    with pytest.raises(HTTPException) as different:
        drafts.check_draft_submission(doc, "scene-one", "work", key, "different evidence", None, 2)
    assert different.value.status_code == 409
    drafts.clear_submitted_draft(doc, "scene-one", "work", "wrong-key")
    assert drafts.draft_slot(doc, "scene-one", "work")["value"] == work
    drafts.clear_submitted_draft(doc, "scene-one", "work", key)
    assert drafts.draft_slot(doc, "scene-one", "work") == {"revision": 3, "value": None}
