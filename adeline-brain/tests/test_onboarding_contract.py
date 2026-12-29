"""Onboarding validation is an external request boundary, not an internal 500."""
from datetime import datetime
import pytest
from pydantic import ValidationError

from app.api.onboarding import OnboardingRequest, SettingsUpdateRequest
from app.api.parent import AddStudentRequest

@pytest.fixture
def onboarding():
    return {
        "name": " Test learner ", "gradeLevel": "8", "interests": ["science"],
        "learningStyle": "EXPEDITION", "state": "Oklahoma",
        "targetGraduationYear": datetime.now().year + 4, "coppaConsent": True,
        "parentName": "Synthetic parent", "parentEmail": "parent@example.invalid",
    }


def test_onboarding_valid_fields_preserve_contract(onboarding):
    result = OnboardingRequest.model_validate(onboarding)
    assert result.name == "Test learner"
    assert result.gradeLevel == "8"
    assert result.coppaConsent is True


@pytest.mark.parametrize("patch", [
    {"name": ""}, {"gradeLevel": "99"}, {"state": "Not a state"},
    {"learningStyle": "UNKNOWN"}, {"interests": []}, {"interests": [" "]},
    {"targetGraduationYear": 1900}, {"coppaConsent": False},
])
def test_onboarding_rejects_invalid_required_fields(onboarding, patch):
    with pytest.raises(ValidationError):
        OnboardingRequest.model_validate({**onboarding, **patch})


def test_settings_allow_omitted_fields_and_preserve_kindergarten():
    assert SettingsUpdateRequest().model_dump(exclude_unset=True) == {}
    assert SettingsUpdateRequest(mathLevel=0, pacingMultiplier=1.25).mathLevel == 0
    assert SettingsUpdateRequest(gradeLevel="K", state=None).gradeLevel == "K"


@pytest.mark.parametrize("patch", [
    {"gradeLevel": []}, {"learningStyle": 5}, {"state": {}},
    {"targetGraduationYear": "not-a-year"}, {"interests": 1}, {"interests": [" "]},
    {"mathLevel": True}, {"historyLevel": 13}, {"scienceLevel": -1},
    {"pacingMultiplier": True}, {"pacingMultiplier": "slow"}, {"pacingMultiplier": 1.3},
])
def test_settings_malformed_values_are_validation_errors(patch):
    with pytest.raises(ValidationError):
        SettingsUpdateRequest.model_validate(patch)


def test_parent_student_interest_limit():
    fields = {"name": "Synthetic learner", "username": "fixture_learner",
              "pin": "6042", "privacy_consent": True}
    assert len(AddStudentRequest(**fields, interests=["topic"] * 20).interests) == 20
    with pytest.raises(ValidationError):
        AddStudentRequest(**fields, interests=["topic"] * 21)
