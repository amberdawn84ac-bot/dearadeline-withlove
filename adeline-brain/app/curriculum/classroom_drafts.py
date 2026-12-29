"""Private editor state: revision checks and draft slots, without persistence."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, ConfigDict, StrictFloat, StrictInt, StrictStr


# Drafts are private, ungraded editor state. They are deliberately omitted
# from public_state, parent previews, model context, evidence and transcripts.
DraftChannel = Literal["work", "question"]


class DraftActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Literal["prediction", "observation"]
    prediction: str = Field(max_length=1500)
    inputs: dict[str, StrictFloat | StrictInt | StrictStr] = Field(default_factory=dict, max_length=6)
    trials: list[dict[str, StrictFloat | StrictInt | StrictStr]] = Field(default_factory=list, max_length=12)


class ClassroomDraftValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission_key: str = Field(min_length=8, max_length=200)
    base_submission_key: str | None = Field(default=None, max_length=200)
    text: str = Field(max_length=8000)
    activity: DraftActivity | None = None


class ClassroomDraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene_id: str = Field(min_length=1, max_length=200)
    channel: DraftChannel
    revision: int = Field(ge=0)
    value: ClassroomDraftValue | None


def draft_slot(doc, scene_id, channel):
    return doc.get("private_drafts", {}).get(scene_id, {}).get(channel) or {"revision": 0, "value": None}


def put_draft_slot(doc, scene_id, channel, slot):
    doc.setdefault("private_drafts", {}).setdefault(scene_id, {})[channel] = slot


def check_draft_submission(doc, scene_id, channel, key, text, activity, revision):
    slot = draft_slot(doc, scene_id, channel)
    value = slot["value"]
    if revision is not None and (
        revision != slot["revision"] or not value or value["submission_key"] != key
    ):
        raise HTTPException(409, "Your draft changed on another device. Reopen the saved classroom before submitting.")
    # Legacy work writes cannot erase a different device's saved draft.
    # Standalone conversation hints may coexist with a typed question draft.
    if channel == "work" and value and value["submission_key"] != key:
        raise HTTPException(409, "A different draft is saved for this page. Reopen it before submitting.")
    if value and value["submission_key"] == key and (
        value["text"] != text or value.get("activity") != activity
    ):
        raise HTTPException(409, "This draft key identifies different content.")


def clear_submitted_draft(doc, scene_id, channel, key):
    slot = draft_slot(doc, scene_id, channel)
    if slot["value"] and slot["value"]["submission_key"] == key:
        put_draft_slot(doc, scene_id, channel, {"revision": slot["revision"] + 1, "value": None})


