import json

import pytest

from app.api import classrooms as api
from app.curriculum.classroom import Blueprint, TARGET_BINDING_REVISION
from app.curriculum.classroom_quality import independently_bound_ids, validate_review_target_bindings
from app.services.classroom_assessment import review_target_ids
from tests.test_classroom_authoring_contract import context, valid_plan


TARGETS = [{"id":"depth", "title":"Compare sample depths"}, {"id":"unbound", "title":"Interpret tides"}]


def bound_plan():
    plan = valid_plan()
    check = next(s for s in plan["scenes"] if s["purpose"] in {"independent_check","apply"} and s["type"]=="pbl")
    check["review_targets"] = ["depth"]
    return plan


def test_new_targeted_plan_requires_bound_independent_open_check():
    ctx = {**context(), "skill_binding_contract":TARGET_BINDING_REVISION, "curriculum_targets":TARGETS}
    plan = bound_plan()
    result = api.validate_draft(Blueprint, json.dumps(plan), ctx)
    assert independently_bound_ids(result)=={"depth"}
    check = next(s for s in plan["scenes"] if s["purpose"] in {"independent_check","apply"} and s["type"]=="pbl")
    for ids in ([], ["invented"], ["depth","depth"]):
        check["review_targets"] = ids
        with pytest.raises(ValueError):
            validate_review_target_bindings(Blueprint.model_validate(plan), TARGETS)
    check.update(review_targets=["depth"],type="quiz",portfolio_title=None)
    with pytest.raises(ValueError, match="open project"):
        validate_review_target_bindings(Blueprint.model_validate(plan),TARGETS)


def test_provider_schema_restricts_exact_ids_and_independent_check_type():
    ctx = {**context(), "skill_binding_contract":TARGET_BINDING_REVISION, "curriculum_targets":TARGETS}
    spec = api.authoring_contract(Blueprint,ctx)
    ref = spec["properties"]["scenes"]["properties"]["independent_check"]["$ref"]
    properties = spec["$defs"][ref.split("/")[-1]]["properties"]
    assert properties["type"]["enum"]==["quiz","pbl"]
    assert properties["review_targets"]["items"]["enum"]==["depth","unbound"]
    assert properties["review_targets"]["maxItems"]==2


def test_assessment_uses_scene_allowlist_and_keeps_historical_work_readable():
    plan = bound_plan()
    check = next(s["id"] for s in plan["scenes"] if s["purpose"] in {"independent_check","apply"} and s["type"]=="pbl")
    other = next(s["id"] for s in plan["scenes"] if s["id"]!=check)
    doc = {"blueprint":plan,"request":{"targets":["depth","unbound"]},
           "skill_binding_contract":TARGET_BINDING_REVISION}
    assert review_target_ids(doc,check)==["depth"]
    assert review_target_ids(doc,other)==[]
    assert review_target_ids(doc,"missing")==[]
    doc.pop("skill_binding_contract")
    assert review_target_ids(doc,other)==["depth","unbound"]
