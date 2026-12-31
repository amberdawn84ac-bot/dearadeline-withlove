"""Issue #92: service-backed regression for the saved investigation path."""

import asyncio
import json
import os
import time
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
from zoneinfo import ZoneInfo

import jwt
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis

from app import config
from app.agents import cognitive_twin
from app.api import classrooms, experience_builder, journal, learning_plan, spaces
from app.connections import canonical_store, redis_client
from app.connections.daily_plan_store import daily_plan_store
from app.connections.family_unit_store import family_unit_store
from app.connections.journal_store import journal_store
from app.curriculum.family_style import CANONICAL_FORMAT_VERSION
from app.curriculum.estuary_classroom import ESTUARY_ITEM, ESTUARY_SOURCE, estuary_classroom
from app.main import app as production_app
from app.services import instructional_resources, rate_limit
from tests.test_today_persistence import _saved_plan

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_FAMILY_JOURNEY") != "1",
    reason="Requires the disposable Postgres and Redis CI services",
)


def checked(response):
    assert response.is_success, response.text
    return response.json()


async def current_classroom_slug(request, student_id):
    """Seed fixture canonicals for the actual readiness snapshot at opening time."""
    from app.services.instructional_readiness import lesson_context, unmapped_context

    body = classrooms.ClassroomRequest(**request)
    context = unmapped_context(body.track.value)
    targets = []
    if body.targets:
        conn = await config.get_db_conn()
        try:
            targets, context = await lesson_context(conn, student_id, body.targets, body.track.value)
        finally:
            await conn.close()
    return classrooms.classroom_slug(body, student_id, readiness=[context, targets])


def token(student_id, ttl=300):
    return jwt.encode(
        {"sub": student_id, "aud": "authenticated", "exp": time.time() + ttl},
        config.STUDENT_JWT_SECRET,
        algorithm="HS256",
    )


def disposable_redis():
    from urllib.parse import urlparse

    db = urlparse(config.POSTGRES_DSN)
    redis_url = urlparse(config.REDIS_URL)
    loopback = {"localhost", "127.0.0.1", "::1"}
    assert config.ADELINE_ENV == "test" and db.hostname in loopback
    assert db.path in {"/adeline_test", "/adeline_ci"}
    assert redis_url.hostname in loopback
    return Redis.from_url(config.REDIS_URL, decode_responses=True)


@pytest.fixture(autouse=True)
def isolate_database_pool(monkeypatch):
    # Other tests may have used a pool created for a different pytest event loop.
    monkeypatch.setattr(config, "_db_pool", None)
    monkeypatch.setattr(config, "_db_pool_lock", None)


@pytest.mark.asyncio
async def test_saved_family_investigation_preserves_evidence_and_credits_once(monkeypatch):
    # Exercise the original Space contract from #92 separately; this router
    # is no longer mounted in the live app, which now uses classroom scenes.
    redis = disposable_redis()
    suffix = uuid4().hex
    learner, sibling, parent = (f"journey-{role}-{suffix}" for role in ("learner", "sibling", "parent"))
    topic = f"Testing water density — {suffix}"
    track = "CREATION_SCIENCE"
    lesson_id = f"density-{suffix}"
    concept_id, other_concept = f"salinity-{suffix}", f"tides-{suffix}"
    standard = "SCI.JOURNEY.DENSITY"
    concept = "Salt and water density"
    roles = {
        "elementary": "Draw where each water sample settled.",
        "middle": "Compare the samples using measurements.",
        "high_school": "Explain what the controls rule out.",
    }
    blocks = [
        {
            "block_id": f"density-{index}", "block_type": kind, "title": title,
            "content": content, "family_style": True,
            "canonical_format_version": CANONICAL_FORMAT_VERSION, "family_roles": roles,
        }
        for index, (kind, title, content) in enumerate([
            ("TEXT", "Make a prediction", "Predict which equal-volume water sample will be heavier."),
            ("EXPERIMENT", "Compare the samples", "Measure and compare the masses of equal volumes."),
            ("QUIZ", "Explain the result", "Use your measured masses to explain which sample was denser."),
        ])
    ]
    blocks[0]["metadata"] = {"canonical_contract": {
        "family_roles": roles,
        "unit_plan": {
            "essential_concepts": [
                {"concept_id": concept_id, "concept": concept},
                {"concept_id": other_concept, "concept": "Tides"},
            ],
            "lessons": [{
                "lesson_id": lesson_id, "title": "Compare water density",
                "block_ids": [block["block_id"] for block in blocks], "concept_ids": [concept_id],
            }],
        },
    }}

    async def evaluate(messages):
        answer = messages[-1].content
        correct = answer != "I clicked Next."
        return SimpleNamespace(content=json.dumps({
            "adeline_message": "Thanks for recording your work." if correct else "Show your observation first.",
            "evaluation": "correct" if correct else "not_answered",
            "recommended_action": "advance" if correct else "stay",
            "is_waiting_for_user": True,
        }))

    async def no_extra_resources(state, *_args):
        return state

    monkeypatch.setattr(spaces, "_space_turn_llm", lambda: SimpleNamespace(ainvoke=evaluate))
    monkeypatch.setattr(instructional_resources, "prepare_instructional_resource", no_extra_resources)
    monkeypatch.setattr(spaces, "_topic_oas_standards", AsyncMock(return_value=[
        {"standard_id": standard, "subject": "SCI", "grade": 8},
    ]))
    author = AsyncMock(side_effect=AssertionError("A seeded canonical must never be re-authored"))
    monkeypatch.setattr(experience_builder, "_author", author)
    monkeypatch.setattr(experience_builder.resource_router, "search", AsyncMock(return_value={}))
    for module in (canonical_store, cognitive_twin, learning_plan, rate_limit, redis_client):
        monkeypatch.setattr(module, "redis_client", redis)

    app = FastAPI()
    for module in (experience_builder, learning_plan, spaces, journal):
        app.include_router(module.router)

    try:
        assert await redis.ping()
        await journal_store.connect(retries=1)
        conn = await config.get_db_conn()
        try:
            await conn.execute(
                'INSERT INTO "CurriculumConcept"(id,title,description,track,difficulty) VALUES ($1,$2,$2,$3,$4)',
                concept_id, concept, track, "EMERGING",
            )
            for user_id, role, grade, owner in [
                (parent, "PARENT", None, None),
                (learner, "STUDENT", "8", parent),
                (sibling, "STUDENT", "11", parent),
            ]:
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"gradeLevel","parentId","coppaVerified") VALUES ($1,$2,$3,$4,$5,$6,TRUE)',
                    user_id, user_id, f"{user_id}@example.test", role, grade, owner,
                )
        finally:
            await conn.close()

        today = _saved_plan()
        today.update(student_id=learner, suggestions=[])
        today["family_context"].update(household_id=parent, shared_with_siblings=True, sibling_count=1)
        await daily_plan_store.save(learner, datetime.now(ZoneInfo("America/Chicago")).date(), today)
        await family_unit_store.enqueue(parent, "Water investigation", [{"canonical_topic": topic, "track": track}])
        slug = canonical_store.canonical_slug(topic, track)
        await canonical_store.canonical_store.save(slug, {
            "id": str(uuid4()), "topic": topic, "title": "Water density",
            "track": track, "blocks": blocks, "oas_standards": [],
            "researcher_activated": False, "agent_name": "CI seed",
        })
        cache_key = f"{canonical_store.REDIS_PREFIX}{slug}"
        await redis.delete(cache_key)  # First open must recover the durable canonical.

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            headers={"Authorization": f"Bearer {token(learner)}"},
        ) as client:
            plan = checked(await client.get(f"/learning-plan/{learner}/today"))
            task = plan["family_investigation"]
            assert task["canonical_topic"] == topic
            item = task["id"]
            build_path = "/experience/build"
            request = {
                "student_id": learner, "plan_item_id": item, "topic": task["canonical_topic"],
                "track": task["track"], "delivery_mode": task["delivery_mode"],
                "shared_investigation_id": task["shared_investigation_id"], "grade_level": "8",
            }
            response = await client.post(build_path, json=request)
            assert response.is_success, response.text
            frames = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            assert frames[-1]["type"] == "done", frames[-1]
            assert frames[-1]["credits_awarded"] == []
            experience_id = frames[-1]["lesson_id"]
            assert json.loads(await redis.get(cache_key))["title"] == "Water density"
            retry = await client.post(build_path, json=request)
            assert retry.is_success and experience_id in retry.text and '"type": "done"' in retry.text
            author.assert_not_awaited()

            path = f"/brain/spaces/{learner}/{item}"
            assert (await client.get(path, headers={"Authorization": f"Bearer {token(sibling)}"})).status_code == 403
            opened = checked(await client.get(path))
            assert opened["experience_id"] == experience_id
            assert checked(await client.get(path))["session_id"] == opened["session_id"]

            async def turn(answer, version):
                return await client.post(f"{path}/turn", json={"user_message": answer, "expected_version": version})

            insufficient = checked(await turn("I clicked Next.", opened["version"]))
            assert insufficient["completed_block_ids"] == []
            portfolio = f"/journal/portfolio/{learner}"
            assert checked(await client.get(portfolio))["items"] == []

            state = insufficient
            for answer in [
                "I predict the saltwater will weigh more.",
                "I measured 103 g for 100 mL of saltwater and 100 g for 100 mL of fresh water.",
                "With equal volumes, the saltwater's higher mass means it had higher density.",
            ]:
                submitted_version = state["version"]
                state = checked(await turn(answer, submitted_version))
                if state["status"] != "completed":
                    assert state["credited_this_session"] == []
            assert state["status"] == "completed"
            assert state["credited_this_session"] == [concept]
            assert (await turn(answer, submitted_version)).status_code == 409
            assert checked(await turn(answer, state["version"]))["credited_this_session"] == []
            items = checked(await client.get(portfolio))["items"]
            assert [(entry["lesson_id"], entry["plan_item_id"], entry["evidence_only"]) for entry in items] == [
                (lesson_id, item, False),
            ]

        conn = await config.get_db_conn()
        try:
            assert await conn.fetchval(
                'SELECT count(*) FROM "StudentExperience" WHERE "studentId"=$1 AND "planItemId"=$2', learner, item,
            ) == 1
            assert await conn.fetchval(
                'SELECT count(*) FROM "EvidenceAttempt" WHERE "studentId"=$1 AND "lessonId"=$2', learner, lesson_id,
            ) == 1
            assert {tuple(row) for row in await conn.fetch(
                'SELECT "skillId",status,"evidenceCount" FROM "StudentSkillState" WHERE "studentId"=$1 ORDER BY "skillId"',
                learner,
            )} == {(standard, "secure", 1), (concept_id, "secure", 1)}
            assert [tuple(row) for row in await conn.fetch(
                'SELECT "standardId",proficiency,"evidenceCount" FROM "StandardMastery" WHERE "studentId"=$1',
                learner,
            )] == [(standard, "EXTENDING", 1)]
            for _ in range(100):
                card = await conn.fetchrow(
                    'SELECT "dueAt","lastQuality" FROM "SpacedRepetitionCard" WHERE "studentId"=$1 AND "conceptId"=$2',
                    learner, concept_id,
                )
                if card and card["lastQuality"] == 3:
                    break
                await asyncio.sleep(0.05)
            assert card and card["lastQuality"] == 3 and card["dueAt"] > datetime.now(ZoneInfo("UTC")).replace(tzinfo=None), (
                "Expected the background BKT/SM-2 scheduling write, not the default card"
            )
        finally:
            await conn.close()
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.skipif(os.getenv("RUN_LIVE_FAMILY_JOURNEY") != "1",
                    reason="Explicit paid-provider calibration only")
@pytest.mark.asyncio
async def test_live_quality_calibration():
    """A live reviewer must accept complete teaching and reject a missing concept.

    Fixed teacher-written fixtures, no generated learner work or production DB.
    This is a narrow calibration, not proof of topic-wide factual accuracy.
    """
    from app.curriculum.classroom_review import POLICY, QualityReview

    reference = estuary_classroom()
    bp = reference.blueprint
    rubric = {
        "purpose": "Check the exact density and paired sampling objective for grade eight.",
        "criteria": [
            {
                "id": "density_teaching", "focus": "Explain the mass-per-volume relationship",
                "evidence": "Explicit equal-volume comparison relating greater mass to denser water and layering.",
                "emerging": "Names salty and fresh water without any density explanation.",
                "developing": "Names density but does not connect equal volume, mass and layers.",
                "proficient": "Explains equal-volume mass comparison and links greater density to a lower layer.",
                "advanced": "Also analyzes temperature and the limitations of a laboratory model.",
            },
            {
                "id": "independent_sampling", "focus": "Apply sampling-depth reasoning independently",
                "evidence": "An independent new sampling decision and recommendation justified with evidence.",
                "emerging": "No opportunity to make a sampling decision.",
                "developing": "A sampling decision without reasoning or usable context.",
                "proficient": "A fresh sampling task and field-team note require a defensible depth comparison.",
                "advanced": "Also compares several possible tide and current conditions.",
            },
        ],
    }
    context = {
        "class_quality_rubric": rubric,
        "teaching_design": bp.teaching_design.model_dump(),
        "understanding": bp.understanding,
        "essential_question": bp.essential_question,
        "scene_briefs": [brief.model_dump() for brief in bp.scenes],
        "review_context": {
            "request": {"topic": "Estuary layers and why paired sampling depth matters",
                        "level": "8", "learning_need": "Explain the density contrast and make an independent sampling recommendation."},
            "learner_context": {"mode": "individual", "grade": "8"},
            "curriculum_targets": [{"id": "synthetic-density",
                                     "description": "Explain water layering from equal-volume mass and design a paired sampling comparison."}],
            "supplied_resources": [ESTUARY_SOURCE],
        },
    }
    good = [scene.model_dump() for scene in reference.scenes]
    bad = [scene.model_dump() for scene in reference.scenes]
    explanation = next(i for i, brief in enumerate(bp.scenes) if brief.purpose == "explain")
    bad[explanation].update({
        "content": "Different waters may look different. Estuaries are interesting places to study.",
        "worked_example": None, "visual": None, "source_uses": [],
        "actions": [{"role_id": "adeline", "text": "Look closely at the cups when you do the activity."}],
        "learner_task": "Describe the appearance of the water.",
        "success_criteria": ["Give one description of the water."],
        "family_roles": {"elementary": "Draw the cups.", "middle": "Describe the cups.",
                         "high_school": "Describe an observation."},
    })
    results = {}
    for label, scenes in (("complete", good), ("missing_concept", bad)):
        result = await classrooms.generate_json(POLICY, QualityReview, {**context, "scenes": scenes})
        results[label] = result
        print("LIVE_QUALITY_CALIBRATION", label,
              json.dumps(result.model_dump(), ensure_ascii=False), flush=True)
    # Evaluate both controls even if the first fails, without running
    # expensive full lesson generation unless both pass.
    assert all(f.verdict == "pass" for f in results["complete"].findings), results["complete"].model_dump()
    assert any(f.criterion_id == "density_teaching" and f.verdict == "revise"
               for f in results["missing_concept"].findings), results["missing_concept"].model_dump()


@pytest.mark.skipif(os.getenv("RUN_LIVE_FAMILY_JOURNEY") != "1",
                    reason="Explicit paid-provider assessment calibration only")
@pytest.mark.asyncio
async def test_live_assessment_calibration():
    """Independent teacher-written work, not an answer produced by the author."""
    from app.services.classroom_assessment import (
        POLICY, Review, assessment_context, checked_findings,
    )

    reference = estuary_classroom()
    scene = next(scene for scene in reference.scenes if scene.portfolio_title)
    purpose = next(brief.purpose for brief in reference.blueprint.scenes if brief.id == scene.id)
    target = [{
        "id": "synthetic-density-sampling",
        "title": "Estuary sampling",
        "description": (
            "Explain why salinity can differ by depth using evidence and recommend "
            "paired surface and near-bed sampling at the same location and time."
        ),
    }]
    complete = (
        "In the cup model, 100 mL of salty water weighed 103 g and 100 mL "
        "of fresh water weighed 100 g. The denser salty water settled below "
        "the fresher water before mixing. This explains why salinity may "
        "differ by depth, but the cup cannot reproduce tides and currents. "
        "At an estuary station I would collect surface and near-bed samples "
        "at the same location and time, measure both salinities in the same "
        "units and compare them. Repeat on another tide to see whether "
        "mixing changes the difference."
    )
    cases = [
        ("complete", complete, [], False, "demonstrated"),
        ("insufficient", "I looked at the two cups and drew a picture but did not record the masses or sampling depths.",
         [], False, "needs_review"),
        ("misconception", "Salt water is less dense because dissolved salt makes equal volumes lighter than fresh water. "
         "It will always rise to the surface, so I would only sample the surface and ignore the bed.",
         [], False, "developing"),
        ("assisted", complete, [{"key": "synthetic-hint", "teaching_move": "model"}], False, "needs_review"),
        ("repeated", complete, [], True, "needs_review"),
    ]
    results = []
    for label, text, support, previous, expected in cases:
        saved = {"text": text, "support": support, "previous_feedback_available": previous}
        ctx = assessment_context(target, "8", scene.model_dump(), purpose, saved)
        raw = await classrooms.generate_json(POLICY, Review, ctx)
        checked = checked_findings(raw, target, saved, ctx["independent"])
        print("LIVE_ASSESSMENT_CALIBRATION", label, json.dumps({
            "conditions": ctx["evidence_conditions"], "independent": ctx["independent"],
            "raw": raw.model_dump(), "checked": checked,
        }, ensure_ascii=False), flush=True)
        results.append((label, raw, checked, expected))
    # Compare observed verdicts, not the prompt-provided expected answers.
    for label, raw, checked, expected in results:
        verdicts = [f["result"] for f in checked]
        if expected == "needs_review":
            assert all(v == "needs_review" for v in verdicts), (label, verdicts)
            assert all(f.result != "demonstrated" for f in raw.findings), (label, raw.model_dump())
        else:
            assert verdicts == [expected], (label, raw.model_dump(), checked)


@pytest.mark.asyncio
async def test_mounted_classroom_saves_portfolio_work_and_reviews_the_mapped_skill_once(monkeypatch):
    from app.api import unit_maps as units
    from app.curriculum.classroom_review import QualityReview
    from app.services.classroom_assessment import Review, RubricReview
    from app.services.resource_router import resource_router
    from tests.test_classroom_authoring_contract import valid_plan

    # Opt-in only: normal CI keeps a deterministic, fast regression.
    # A live invocation must run against disposable local stores with one provider.
    live = os.getenv("RUN_LIVE_FAMILY_JOURNEY") == "1"
    redis = disposable_redis()
    if live:
        assert config.OPENAI_API_KEY, "Live journey requires OPENAI_API_KEY"
        assert not any((
            config.GEMINI_API_KEY, config.GOOGLE_API_KEY, config.GROQ_API_KEY,
            config.UPSTASH_REDIS_REST_URL, config.UPSTASH_REDIS_REST_TOKEN,
        )), "Use one provider and loopback Redis for the isolated live journey"

    issued_sessions = {}

    def session(user_id):
        if user_id in issued_sessions:
            return issued_sessions[user_id]
        return token(user_id, ttl=1800 if live else 300)

    suffix = uuid4().hex
    parent = f"classroom-parent-{suffix}"
    admin = f"classroom-admin-{suffix}"
    outsider = f"classroom-outsider-{suffix}"
    parent_email = f"{parent}@example.test"
    issued_sessions[parent] = jwt.encode(
        {"sub": parent, "email": parent_email, "aud": "authenticated", "exp": time.time() + 1800},
        config.STUDENT_JWT_SECRET, algorithm="HS256",
    )
    skill = f"SCI.JOURNEY.DEPTH.{suffix}"
    topic = f"Estuary layers {suffix}"
    focus = "Compare sampling depths"
    first_request = {
        "topic": f"{topic} — {focus}",
        "level": "8",
        "track": "CREATION_SCIENCE",
        "targets": [skill],
    }
    reference = estuary_classroom()
    second_request = {**first_request, "topic": f"Apply estuary evidence {suffix}"}
    scene = next(scene for scene in reference.scenes if scene.portfolio_title)
    # Independently written synthetic learner work. Never ask the authoring
    # provider to generate its own assessment evidence or force a passing score.
    text = "The saltwater stayed underneath the fresh water, so I would compare samples from both depths."
    second_text = "After stirring, the boundary weakened, so I would repeat paired depth samples at different tides."
    standard_description = "Compare samples at both depths."
    if live:
        standard_description = (
            "Explain why salinity can differ by depth using evidence and recommend "
            "paired surface and near-bed sampling at the same location and time."
        )
        text = (
            "In the cup model, 100 mL of salty water weighed 103 g and 100 mL "
            "of fresh water weighed 100 g. The denser salty water settled below "
            "the fresher water before mixing. This explains why salinity may "
            "differ by depth, but the cup cannot reproduce tides and currents. "
            "At an estuary station I would collect surface and near-bed samples "
            "at the same location and time, measure both salinities in the same "
            "units and compare them. Repeat on another tide to see whether "
            "mixing changes the difference."
        )
        second_text = (
            "After stirring, the boundary weakened. Mixing can make water "
            "more uniform; this does not prove salinity is identical at both "
            "depths. I would take paired surface and near-bed samples at the "
            "same location and time, measure their salinity, and repeat at "
            "high and low tide. Comparing the differences tests whether "
            "tidal mixing changes the layering while controlling location."
        )
    review = AsyncMock(side_effect=lambda _policy, schema, context: schema.model_validate({
        "findings": [{
            "skill_id": skill, "result": "demonstrated", "confidence": 0.95,
            "evidence_quote": context["learner_work"]["text"],
            "reasoning": "The learner linked layering to a depth-specific sampling decision.",
            "next_step": "Compare those samples under a different tide.",
        }],
    }))
    # Exercise the mounted planner, background builder, validators and quality
    # review, not a pre-seeded canonical. Only the provider responses are fixed.
    authored = []
    quality = []
    provider_calls = []
    actual_generate = classrooms.generate_json
    fail_review = False

    async def generate(policy, schema, context):
        if live:
            if schema is Review and fail_review:
                raise RuntimeError("synthetic provider outage")
            if schema is classrooms.Blueprint:
                assert [t["id"] for t in context["curriculum_targets"]] == [skill]
            result = await actual_generate(policy, schema, context)
            provider_calls.append(schema.__name__)
            if schema is classrooms.Blueprint:
                authored.append("plan")
            elif schema is classrooms.Scene:
                authored.append(result.id)
            elif schema is QualityReview:
                quality.append("reviewed")
                for finding in result.findings:
                    # These are exclusively generated synthetic test scenes,
                    # never student content or credentials.
                    print(f"LIVE_QUALITY {finding.criterion_id} {finding.scene_id} "
                          f"{finding.verdict}: {finding.observation} "
                          f"quote={finding.scene_quote!r} gap={finding.gap_type} "
                          f"required={finding.required_gap} fields={finding.repair_fields} "
                          f"revision={finding.revision}")
                    if finding.verdict == "revise":
                        actual_scene = next(s for s in context["scenes"] if s["id"] == finding.scene_id)
                        # Log the actual synthetic material for inspection, not
                        # imagined fail/pass reasoning. Only this opt-in test runs it.
                        print("LIVE_REVIEWED_SCENE " + json.dumps({
                            name: actual_scene.get(name) for name in (
                                "id", "title", "content", "learner_task", "worked_example",
                                "success_criteria", "steps", "visual", "actions",
                                "interaction", "simulation", "sorting", "question",
                                "family_roles", "source_uses",
                            )
                        }, ensure_ascii=False))
            elif schema is Review:
                # Print exact synthetic fixture and raw assessment only in the opt-in
                # disposable test. Never log production learner work.
                print("LIVE_ASSESSMENT_INPUT_AND_FINDINGS " + json.dumps({
                    "task": context["task"], "targets": context["targets"],
                    "learner_work": context["learner_work"],
                    "independent": context["independent"],
                    "evidence_conditions": context["evidence_conditions"],
                    "raw": result.model_dump(),
                }, ensure_ascii=False), flush=True)
            return result
        if schema is classrooms.Blueprint:
            assert [t["id"] for t in context["curriculum_targets"]] == [skill]
            authored.append("plan")
            plan = valid_plan()
            next(b for b in plan["scenes"] if b["id"] == scene.id)["review_targets"] = [skill]
            return classrooms.validate_draft(schema, json.dumps(plan), context)
        if schema is classrooms.Scene:
            brief = context["requested_scene"]
            draft = next(s for s in reference.scenes if s.id == brief["id"])
            authored.append(draft.id)
            return classrooms.validate_draft(schema, draft.model_dump_json(), context)
        if schema is QualityReview:
            quality.append("reviewed")
            return schema.model_validate({"findings": [{
                "criterion_id": c["id"], "scene_id": scene.id, "verdict": "pass",
                "observation": "The fixture provides an observation and an independent application.",
            } for c in context["class_quality_rubric"]["criteria"]]})
        if schema is RubricReview:
            return schema.model_validate({"observations": [{
                "criterion_id": c["id"], "level": "proficient",
                "evidence_quote": context["learner_work"]["text"],
                "explanation": "The synthetic fixture links its observation to its proposed sampling depths.",
                "next_step": "Try another sampling situation.",
            } for c in context["rubric"]["criteria"]]})
        assert schema is Review
        return await review(policy, schema, context)

    monkeypatch.setattr(classrooms, "generate_json", generate)
    if not live:
        monkeypatch.setattr(classrooms, "provider_pause", lambda: None)
    monkeypatch.setattr(resource_router, "search", AsyncMock(return_value={"resources": [ESTUARY_SOURCE]}))
    monkeypatch.setattr(units, "_ready", False)
    for module in (canonical_store, rate_limit, redis_client):
        monkeypatch.setattr(module, "redis_client", redis)
    try:
        assert await redis.ping()
        conn = await config.get_db_conn()
        try:
            for user_id, role in [(admin, "ADMIN"), (outsider, "STUDENT")]:
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                    user_id, f"{user_id}@example.test", role, None,
                )
            await conn.execute(
                'INSERT INTO "OASStandard"(code,subject,grade,"gradeBand",strand,description,track) '
                "VALUES ($1,'Science',8,'6-8','Synthetic test only',$2,'CREATION_SCIENCE')",
                skill, standard_description,
            )
        finally:
            await conn.close()

        # Start with an empty synthetic household instead of pre-approved
        # learner rows. A locally signed parent identity stands in for external
        # Supabase authentication; the enrollment, notice audit, learner PIN
        # sign-in and issued learner JWT are the real mounted Brain routes.
        reviewer = {"Authorization": f"Bearer {session(parent)}"}
        async with AsyncClient(
            transport=ASGITransport(app=production_app, client=("198.51.100.73", 12345)),
            base_url="http://test",
        ) as enrollment:
            bootstrap = checked(await enrollment.post("/brain/auth/parent/bootstrap", headers=reviewer,
                                                       json={"name": "Synthetic guardian"}))
            assert bootstrap["user_id"] == parent
            identity = checked(await enrollment.get("/brain/auth/dashboard", headers=reviewer))
            assert identity["role"] == "PARENT"
            assert checked(await enrollment.get("/brain/api/parent/students", headers=reviewer)) == []
            accounts = [
                {"name": "Synthetic middle learner", "username": "mid_" + suffix[:14], "pin": "2841",
                 "grade_level": "8", "privacy_consent": True, "privacy_notice_version": "2026-08-23"},
                {"name": "Synthetic younger learner", "username": "jun_" + suffix[:14], "pin": "3952",
                 "grade_level": "5", "privacy_consent": True, "privacy_notice_version": "2026-08-23"},
            ]
            denied = await enrollment.post("/brain/api/parent/students", headers=reviewer,
                                           json={**accounts[0], "privacy_consent": False})
            assert denied.status_code == 422
            assert checked(await enrollment.get("/brain/api/parent/students", headers=reviewer)) == []
            family_ids = []
            for account in accounts:
                created = checked(await enrollment.post("/brain/api/parent/students", headers=reviewer, json=account))
                user_id = created["id"]
                family_ids.append(user_id)
                login = checked(await enrollment.post("/brain/auth/student/login", json={
                    "username": account["username"], "pin": account["pin"],
                }))
                assert login["student_id"] == user_id and login["token"]
                assert login["requires_parent_verification"] is False
                assert login["user"]["parent_id"] == parent
                assert login["user"]["grade_level"] == account["grade_level"]
                issued_sessions[user_id] = login["token"]
            learner, sibling = family_ids
            members = checked(await enrollment.get("/brain/api/parent/students", headers=reviewer))
            assert {member["id"]: member["grade_level"] for member in members} == {learner: "8", sibling: "5"}

        conn = await config.get_db_conn()
        try:
            assert {tuple(row) for row in await conn.fetch(
                '''SELECT "studentId","parentId","parentEmail",method,"privacyNoticeVersion"
                   FROM "ChildPrivacyConsent" WHERE "studentId"=ANY($1::text[])''', family_ids,
            )} == {
                (child, parent, parent_email, "authenticated_parent_creation", "2026-08-23")
                for child in family_ids
            }
        finally:
            await conn.close()

        async with AsyncClient(
            transport=ASGITransport(app=production_app), base_url="http://test",
            headers={"Authorization": f"Bearer {session(learner)}"},
        ) as client:
            collection = f"/brain/classroom/{learner}"
            root = "/brain/unit-maps"
            transcript_path = f"/brain/learning/transcript/{learner}"
            sibling_auth = {"Authorization": f"Bearer {session(sibling)}"}
            sibling_transcript = f"/brain/learning/transcript/{sibling}"
            for headers in ({}, reviewer):
                empty = checked(await client.get(transcript_path, headers=headers))
                assert empty["entries"] == [] and empty["total_credits"] == 0
            assert (await client.get(transcript_path, headers=sibling_auth)).status_code == 403
            map_item = f"new-{suffix}"
            guide = {
                "opening": "Why could water from one place have different salinity?",
                "materials": ["clear cups", "salt", "water"],
                "steps": ["Compare equal volumes", "Record the layers"],
                "lanes": [{
                    "grade": "8", "check": "What is density?",
                    "teach": "Compare equal-volume samples of fresh and salty water and reason about density.",
                    "task": "Compare the layers and recommend two sample depths.",
                    "hint": "Look at the top and bottom at one spot.",
                    "proof": "Explain why two depths can have different salinity.",
                }],
                "together": "Compare the observations and share a recommendation.",
            }
            if live:
                guide["lanes"][0].update(
                    task=(
                        "Conclude with an independent open-ended PBL application project "
                        "that saves a portfolio field-team note. Explain equal-volume cup "
                        "observations, why salinity may differ by depth, and recommend paired "
                        "surface and near-bed sampling at the same location and time."
                    ),
                    proof=(
                        "The learner writes their own observations, density reasoning, "
                        "sampling recommendation and model limitations. Do not supply "
                        "the answer or simulate learner observations."
                    ),
                )
            saved_map = checked(await client.put(f"{root}/{map_item}", headers=reviewer, json={
                "request": {"topic": topic, "track": "CREATION_SCIENCE", "level": "8"},
                "parts": [{"key": "depths", "section": "Water", "title": focus,
                           "question": "Why do sample depths matter?", "selected": True,
                           "guide": guide, "target": skill}],
                "depth": "One week", "options": [], "revision": 0,
            }))
            assert checked(await client.post(f"{root}/{map_item}/assign/depths", headers=reviewer, json={
                "child": learner, "grade": "8", "revision": saved_map["revision"],
            }))["created"]
            summary = checked(await client.get(root))
            assert len(summary) == 1 and summary[0]["topic"] == topic
            assigned = checked(await client.get(f"{root}/{summary[0]['item']}"))
            part = assigned["parts"][0]
            assert assigned["request"]["level"] == "8" and part["target"] == skill
            first_request = {
                **assigned["request"], "topic": assigned["request"]["topic"] + " — " + part["title"],
                "targets": [part["target"]],
                "learning_need": part["guide"]["lanes"][0]["task"] + " Evidence: " + part["guide"]["lanes"][0]["proof"],
            }
            lesson_id = f"new-{suffix}"
            part["lesson"] = lesson_id
            checked(await client.put(f"{root}/{summary[0]['item']}", json=assigned))
            assert checked(await client.get(collection)) == []
            estuary = checked(await client.post(f"{collection}/{ESTUARY_ITEM}", json=first_request))
            assert estuary["phase"] == "ready"
            path = f"{collection}/{lesson_id}"
            planned = checked(await client.post(path, json=first_request))
            assert planned["phase"] == "planned" and planned["built_scenes"] == 0
            assert checked(await client.get(path))["id"] == planned["id"]
            assert checked(await client.post(path, json={**first_request, "action": "build"}))["phase"] == "building"
            deadline = time.monotonic() + (900 if live else 10)
            opened = planned
            while time.monotonic() < deadline:
                opened = checked(await client.get(path))
                if opened["phase"] in {"ready", "failed"}:
                    break
                await asyncio.sleep(2 if live else 0.05)
            assert opened["phase"] == "ready", opened.get("error")
            if live:
                assert any(s.get("portfolio_title") for s in planned["plan"]["scenes"]), (
                    "Explicit portfolio request must be carried into the approved blueprint"
                )
                planned_ids = [s["id"] for s in planned["plan"]["scenes"]]
                assert opened["built_scenes"] == len(planned_ids)
                assert authored[0] == "plan" and set(authored[1:]) == set(planned_ids)
                assert 1 <= len(quality) <= 3
                bound_scene_ids = {s["id"] for s in planned["plan"]["scenes"]
                                   if skill in s.get("review_targets", []) and s["purpose"] in ("independent_check","apply")}
                eligible = [
                    s for s in opened["classroom"]["scenes"]
                    if s["id"] in bound_scene_ids and s.get("portfolio_title") and s["type"] == "pbl"
                    and not s.get("question") and not s.get("sorting")
                ]
                assert eligible, "Live classroom must provide independent portfolio application"
                first_scene_id = eligible[-1]["id"]
                print(f"LIVE_CLASSROOM_READY scenes={len(planned_ids)} quality_passes={len(quality)}")
            else:
                assert opened["built_scenes"] == len(reference.scenes)
                assert authored == ["plan", *[s.id for s in reference.scenes]]
                assert quality == ["reviewed"]
                first_scene_id = scene.id
            calls_at_ready = (len(authored), len(provider_calls))
            assert checked(await client.post(path, json=first_request))["id"] == opened["id"]
            assert (len(authored), len(provider_calls)) == calls_at_ready
            assert checked(await client.get(path))["id"] == opened["id"]
            assert {row["item_id"] for row in checked(await client.get(collection))} == {ESTUARY_ITEM, lesson_id}
            review.assert_not_awaited()

            assert provider_calls.count("Review") == 0
            submission = {"scene_id": first_scene_id, "text": text, "submission_key": suffix}
            # Parent and admin may observe saved lessons, not impersonate a
            # learner. Refuse before any evidence or model call is made.
            admin_auth = {"Authorization": f"Bearer {session(admin)}"}
            outsider_auth = {"Authorization": f"Bearer {session(outsider)}"}
            assert checked(await client.get(path, headers=reviewer))["id"] == opened["id"]
            assert checked(await client.get(path, headers=admin_auth))["id"] == opened["id"]
            assert (await client.get(path, headers=outsider_auth)).status_code == 403
            assert (await client.get(path, headers=sibling_auth)).status_code == 403
            for actor in (reviewer, admin_auth, outsider_auth, sibling_auth):
                assert (await client.post(f"{path}/responses", headers=actor, json=submission)).status_code == 403
                assert (await client.post(f"{path}/conversation", headers=actor, json={
                    "scene_id": first_scene_id, "message": "A question not written by the learner.",
                    "submission_key": suffix,
                })).status_code == 403
            assert (await client.post(f"/brain/classroom/{admin}/{lesson_id}/responses",
                                      headers=admin_auth, json=submission)).status_code == 403
            assert checked(await client.get(path))["responses"] == {}
            assert checked(await client.get(path))["dialogue"] == {}
            saved = checked(await client.post(f"{path}/responses", json=submission))
            assert saved["saved"] is True and "assessment" not in saved
            assert checked(await client.post(f"{path}/responses", json=submission)) == saved
            altered = {**submission, "text": "This is different work."}
            assert (await client.post(f"{path}/responses", json=altered)).status_code == 409
            portfolio = checked(await client.get(f"/brain/journal/portfolio/{learner}"))
            assert [(item["reflection"], item["evidence_only"]) for item in portfolio["items"]] == [(text, True)]
            assert checked(await client.get(transcript_path))["entries"] == []
            assert (await client.get(f"/brain/journal/portfolio/{learner}", headers=sibling_auth)).status_code == 403
            review.assert_not_awaited()

            assessment = {"submission_key": suffix}

            # An actual mounted assessment request must preserve the accepted work
            # when every configured provider is unavailable. Reopen with a fresh
            # authenticated HTTP client (as on a second device) before retrying.
            successful_review = review.side_effect
            review.side_effect = RuntimeError("synthetic provider outage")
            fail_review = True
            failed = await client.post(f"{path}/assessment", json=assessment)
            assert failed.status_code == 503
            assert "Your work is saved" in failed.json()["detail"]
            if live:
                assert provider_calls.count("Review") == 0
            else:
                review.assert_awaited_once()
            conn = await config.get_db_conn()
            try:
                assert await conn.fetchval(
                    'SELECT count(*) FROM "EvidenceAttempt" WHERE "studentId"=$1 AND "submissionKey"=$2',
                    learner, suffix,
                ) == 1
                assert await conn.fetchval(
                    'SELECT count(*) FROM "ClassroomAssessment" WHERE "studentId"=$1',
                    learner,
                ) == 0
                assert await conn.fetchval(
                    'SELECT count(*) FROM "StudentSkillState" WHERE "studentId"=$1',
                    learner,
                ) == 0
            finally:
                await conn.close()
            review.reset_mock()
            review.side_effect = successful_review
            fail_review = False
            async with AsyncClient(
                transport=ASGITransport(app=production_app), base_url="http://test",
                headers={"Authorization": f"Bearer {session(learner)}"},
            ) as reopened_client:
                reopened = checked(await reopened_client.get(path))
                assert reopened["responses"][first_scene_id]["text"] == text
                assert checked(await reopened_client.post(f"{path}/responses", json=submission)) == saved
                recovered = checked(await reopened_client.get(f"/brain/journal/portfolio/{learner}"))
                assert [(item["reflection"], item["evidence_only"]) for item in recovered["items"]] == [(text, True)]
                reviewed = checked(await reopened_client.post(f"{path}/assessment", json=assessment))
            if live:
                print("LIVE_FIRST_ASSESSMENT_RESULT " + json.dumps(reviewed, ensure_ascii=False), flush=True)
            assert reviewed["status"] == "reviewed", reviewed
            assert [(f["skill_id"], f["result"]) for f in reviewed["findings"]] == [(skill, "demonstrated")]
            assert reviewed["rubric_feedback"]
            assert checked(await client.post(f"{path}/assessment", json=assessment)) == reviewed
            if live:
                assert provider_calls.count("Review") == 1
                assert provider_calls.count("RubricReview") == 1
                print("LIVE_FIRST_EVIDENCE_REVIEWED_AND_RECOVERED")
            else:
                review.assert_awaited_once()
            credit_path = f"/brain/credits/{learner}"
            scope = checked(await client.post(f"{credit_path}/courses", headers=reviewer, json={
                "title": "Estuary field sampling",
                "track": first_request["track"],
                "bucket": "SCIENCE_CORE",
                "credit_units": 0.5,
                "skill_ids": [skill],
                "rationale": "Compare sample depths using independent evidence across two investigations.",
            }))
            approval_path = f"{credit_path}/approve/{scope['id']}"
            assert (await client.post(approval_path, headers=reviewer)).status_code == 409
            credits = checked(await client.get(credit_path))
            assert credits["approvedCourses"] == []
            assert checked(await client.get(transcript_path))["total_credits"] == 0

            # Transfer is authored after the first reviewed demonstration; its
            # cache identity must use the newly demonstrated readiness state.
            for request, classroom in (
                (second_request, reference.model_copy(update={
                    "scenes": [
                        s.model_copy(update={"learner_task": "Explain the changed boundary and design a sampling schedule."})
                        if s.id == scene.id else s for s in reference.scenes
                    ],
                })),
            ):
                slug = await current_classroom_slug(request, learner)
                await canonical_store.canonical_store.save(slug, {
                    "id": slug, "topic": request["topic"], "title": reference.blueprint.title,
                    "track": request["track"], "oas_standards": [],
                    "researcher_activated": False, "agent_name": "CI seed",
                    "blocks": [{"metadata": {
                        "classroom": classroom.model_dump(),
                        "source_context": [ESTUARY_SOURCE],
                    }}],
                })
            second_path = f"{collection}/transfer-{suffix}"
            assert checked(await client.post(second_path, json=second_request))["phase"] == "ready"
            second_submission = {
                **submission, "scene_id": scene.id,
                "submission_key": f"transfer-{suffix}", "text": second_text,
            }
            assert checked(await client.post(f"{second_path}/responses", json=second_submission))["saved"]
            retained = checked(await client.post(f"{second_path}/assessment", json={
                "submission_key": second_submission["submission_key"],
            }))
            if live:
                print("LIVE_TRANSFER_ASSESSMENT_RESULT " + json.dumps(retained, ensure_ascii=False), flush=True)
            assert retained["status"] == "reviewed", retained
            assert [(f["skill_id"], f["result"]) for f in retained["findings"]] == [(skill, "demonstrated")]
            if live:
                assert provider_calls.count("Review") == 2
                print("LIVE_TRANSFER_REVIEWED")
            # Even two reviewed independent demonstrations do not seal a
            # course without authorized parent approval.
            assert checked(await client.get(transcript_path))["entries"] == []
            assert (await client.post(approval_path, headers=sibling_auth)).status_code == 403
            assert (await client.post(approval_path, headers=outsider_auth)).status_code == 403
            assert (await client.post(approval_path)).status_code == 403
            assert checked(await client.post(approval_path, headers=reviewer))["isApproved"]
            assert checked(await client.post(approval_path, headers=reviewer))["isApproved"]
            courses = checked(await client.get(credit_path))["approvedCourses"]
            assert checked(await client.get("/brain/unit-maps/adaptive/progress"))["credits"] == 0.5
            assert [(course["proposalId"], course["creditUnits"]) for course in courses] == [(scope["id"], 0.5)]
            transcript = checked(await client.get(transcript_path))
            assert transcript == checked(await client.get(transcript_path, headers=reviewer))
            assert transcript["student_id"] == learner
            assert transcript["total_entries"] == 1 and transcript["total_credits"] == 0.5
            record = transcript["entries"][0]
            assert record["lessonId"] == f"course:{scope['id']}"
            assert record["courseTitle"] == "Estuary field sampling"
            assert record["track"] == "CREATION_SCIENCE" and record["creditHours"] == 0.5
            assert record["oasStandards"] == [skill] and record["sealedAt"]
            assert record["gradeLetter"] is None and record["percentScore"] is None
            for actor in (sibling_auth, outsider_auth):
                assert (await client.get(transcript_path, headers=actor)).status_code == 403
                assert (await client.get(credit_path, headers=actor)).status_code == 403
            unaffected = checked(await client.get(sibling_transcript, headers=sibling_auth))
            assert unaffected["total_credits"] == 0 and unaffected["entries"] == []
            assert unaffected == checked(await client.get(sibling_transcript, headers=reviewer))
            dashboard = checked(await client.get("/brain/api/parent/dashboard", headers=reviewer))
            assert dashboard["family_total_credits"] == 0.5
            assert {row["student_id"]: row["total_credits"] for row in dashboard["students"]} == {
                learner: 0.5, sibling: 0,
            }

        conn = await config.get_db_conn()
        try:
            assert [tuple(row) for row in await conn.fetch(
                'SELECT "skillId",status,"evidenceCount" FROM "StudentSkillState" WHERE "studentId"=$1',
                learner,
            )] == [(skill, "demonstrated", 2)]
            assert await conn.fetchval(
                'SELECT count(*) FROM "TranscriptEntry" WHERE "studentId"=$1 AND "sealedAt" IS NOT NULL',
                learner,
            ) == 1
            if live:
                print("LIVE_CREDIT_AND_SINGLE_SEALED_TRANSCRIPT_VERIFIED")
        finally:
            await conn.close()
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_four_day_household_work_and_review(monkeypatch):
    """Replay four lesson days in disposable stores. Teacher responses are deterministic."""
    redis = disposable_redis()
    stem = uuid4().hex
    parent = f"week-parent-{stem}"
    ages = [(11, 5), (13, 7), (14, 9), (16, 11)]
    children = [f"week-{age}-{stem}" for age, _ in ages]
    skill = f"depth-{stem}"
    base = estuary_classroom()
    scene = next(s for s in base.scenes if s.portfolio_title)
    work = [
        ("I only recorded one sample and have no comparison yet.", "needs_review"),
        ("Salt water rises because salt makes it lighter than fresh water.", "developing"),
        ("Would evaporation change the density before the tide returns?", "needs_review"),
        ("I compared equal volumes at two depths, controlled temperature and replicated the measurements. "
         "Greater mass at depth indicates denser water below.", "demonstrated"),
    ]

    async def review(policy, schema, context):
        quote = context["learner_work"]["text"]
        return schema.model_validate({"findings": [{
            "skill_id": skill, "result": dict(work)[quote], "confidence": 0.95,
            "evidence_quote": quote, "reasoning": "Check the density claim against paired depth observations.",
            "next_step": "Measure equal volumes at two depths and compare their masses.",
        }]})

    for module in (canonical_store, rate_limit, redis_client):
        monkeypatch.setattr(module, "redis_client", redis)
    monkeypatch.setattr(classrooms, "generate_json", review)
    try:
        conn = await config.get_db_conn()
        try:
            await conn.execute(
                'INSERT INTO "User"(id,name,email,role,"coppaVerified") VALUES ($1,$1,$2,\'PARENT\',TRUE)',
                parent, f"{parent}@example.test")
            for child, (_, grade) in zip(children, ages):
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","gradeLevel","coppaVerified") VALUES ($1,$1,$2,\'STUDENT\',$3,$4,TRUE)',
                    child, f"{child}@example.test", parent, str(grade))
            await conn.execute(
                'INSERT INTO "CurriculumConcept"(id,title,description,track,difficulty) '
                "VALUES ($1,'Sampling','Compare two depths','CREATION_SCIENCE','EMERGING')", skill)
        finally:
            await conn.close()

        next_for_child = {}
        for day, (answer, expected) in enumerate(work, 1):
            for i, (age, grade) in enumerate(ages):
                child = children[i]
                key = f"{stem}-{day}-{age}"
                request = {"topic": f"Estuary field study day {day} {stem}", "targets": [skill],
                           "track": "CREATION_SCIENCE", "level": f"Age {age}, grade {grade}"}
                if child in next_for_child:
                    key = next_for_child[child]["item"]
                    request = next_for_child[child]["request"]
                    assert request["level"] == f"Age {age}, grade {grade}"
                slug = await current_classroom_slug(request, child)
                await canonical_store.canonical_store.save(slug, {
                    "id": slug, "topic": request["topic"], "title": base.blueprint.title,
                    "track": request["track"], "oas_standards": [], "researcher_activated": False,
                    "agent_name": "CI seed", "blocks": [{"metadata": {
                        "classroom": base.model_dump(), "source_context": [ESTUARY_SOURCE]}}],
                })
                async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                                       headers={"Authorization": f"Bearer {token(child)}"}) as client:
                    path = f"/brain/classroom/{child}/{key}"
                    assert checked(await client.post(path, json=request))["phase"] == "ready"
                    other = {"Authorization": f"Bearer {token(children[(i+1) % 4])}"}
                    assert (await client.get(path, headers=other)).status_code == 403
                    submission = {"scene_id": scene.id, "text": answer, "submission_key": key}
                    assert checked(await client.post(path + "/responses", json=submission))["saved"]
                    result = checked(await client.post(path + "/assessment", json={"submission_key": key}))
                    assert result["findings"][0]["result"] == expected
                    follow = "/brain/unit-maps/adaptive/next"
                    payload = {"item": key, "submission": key, "skill": skill}
                    recommendation = checked(await client.post(follow, json=payload))
                    assert recommendation["mode"] == {"developing": "Reteach", "needs_review": "Check understanding",
                                                      "demonstrated": "Apply in a new setting"}[expected]
                    assert recommendation["request"]["targets"] == [skill]
                    assert recommendation["item"] != key
                    next_for_child[child] = recommendation
                    progress = checked(await client.get("/brain/unit-maps/adaptive/progress"))
                    if expected == "developing":
                        assert progress["next"][0]["item"] == key
                    if expected == "demonstrated":
                        assert progress["skills"][0]["status"] == "demonstrated"
                        assert not progress["next"]
                    assert recommendation["item"] == checked(await client.post(follow, json=payload))["item"]
                    assert (await client.post(follow, json=payload, headers=other)).status_code == 404
                    portfolio = checked(await client.get(f"/brain/journal/portfolio/{child}"))
                    assert len(portfolio["items"]) == day
                    assert {it["reflection"] for it in portfolio["items"]} == {x[0] for x in work[:day]}
                    assert checked(await client.get(f"/brain/credits/{child}"))["approvedCourses"] == []

            async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                                   headers={"Authorization": f"Bearer {token(parent)}"}) as family:
                dashboard = checked(await family.get("/brain/api/parent/dashboard"))
                assert {s["student_id"] for s in dashboard["students"]} == set(children)
                assert dashboard["family_total_credits"] == 0
                assert (await family.get("/brain/api/parent/dashboard", headers={
                    "Authorization": f"Bearer {token(children[0])}"})).status_code == 403
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_study_invitation_and_moderation(monkeypatch):
    from app.api import study
    redis = disposable_redis()
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(study, "_ready", False)
    student, guest, parent, guardian, outsider = [uuid4().hex for _ in range(5)]
    try:
        conn = await config.get_db_conn()
        try:
            for uid, owner in [(parent, None), (guardian, None), (student, parent), (guest, guardian), (outsider, parent)]:
                await conn.execute('INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES($1,$1,$2,$3,$4,TRUE)',
                                   uid, uid + "@example.test", "STUDENT" if owner else "PARENT", owner)
        finally:
            await conn.close()
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as client:
            def headers(uid):
                return {"Authorization": f"Bearer {token(uid)}"}

            async def act(uid, action, g=None, value="", status=200):
                payload = {"action": action, "value": value, "item": ESTUARY_ITEM}
                if g:
                    payload.update(room=g["id"], member=g["alias"])
                result = await client.post("/brain/study", headers=headers(uid), json=payload)
                assert result.status_code == status, result.text
                if status == 200:
                    return result.json()["groups"][0]

            checked(await client.post(f"/brain/classroom/{student}/{ESTUARY_ITEM}",
                                      headers=headers(student), json={"topic": "Estuary layers", "track": "CREATION_SCIENCE"}))
            host = await act(student, "start")
            await act(student, "approve", host, status=403)
            await act(parent, "approve", host)
            code = (await act(student, "invite", host))["code"]
            member = await act(guest, "join", value=code)
            await act(outsider, "join", value=code, status=400)
            await act(guest, "post", member, "hello", 403)
            await act(guardian, "approve", member)
            lesson = checked(await client.get(f"/brain/classroom/{guest}/{member['item']}", headers=headers(guest)))
            assert lesson["phase"] == "ready" and not lesson["responses"] and not lesson["dialogue"]
            post = (await act(guest, "post", member, "Which layer is denser?"))["posts"][0]
            assert not post["shared"]
            await act(guest, "publish", member, post["id"], 403)
            assert len((await act(student, "post", host, study.quick[0]))["posts"]) == 1
            await act(guardian, "publish", member, post["id"])
            assert len(checked(await client.get("/brain/study", headers=headers(student)))["groups"][0]["posts"]) == 2
            assert not checked(await client.get("/brain/study", headers=headers(outsider)))["groups"]
            checked(await client.post("/brain/study", headers=headers(parent),
                                      json={"action":"leave","room":host["id"],"member":"Host"}))
            await act(guest, "post", member, "hello", 403)
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_unit_map(monkeypatch):
    from app.api import unit_maps as units
    redis = disposable_redis()
    monkeypatch.setattr(units, "_ready", False)
    monkeypatch.setattr(units, "enforce_rate_limit", AsyncMock())
    learner = str(uuid4())
    try:
        conn = await config.get_db_conn()
        try:
            await conn.execute('INSERT INTO "User"(id,name,email,role,"coppaVerified") VALUES ($1,$1,$2,$3,TRUE)', learner, learner+"@example.org", "STUDENT")
        finally:
            await conn.close()
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers={"Authorization": "Bearer "+token(learner)}) as client:
            root = "/brain/unit-maps"
            nodes = (await client.post(root+"/outline", json={"topic":"Energy"})).json()["nodes"]
            assert len(nodes) == 31
            assert all(node["mapping_status"] in {"candidates","no_match"} for node in nodes)
            assert all(0 < n < i for i, node in enumerate(nodes, 1) for n in node["needs"])
            subject = dict(topic="Energy", level="1,6,11", track="CREATION_SCIENCE")
            grades = ["1","6","11"]
            request = dict(subject=subject, focus=nodes[0], grades=grades, depth="One week", options=[])
            lanes = [units.Lane(grade=g, check="What feels warm?", teach="Rub your hands together and notice how the temperature changes.",
                                task="Investigate warmth for grade "+g, hint="Compare before and after.", proof="Describe the change.") for g in grades]
            guide = units.Guide(opening="Can moving hands get warmer?", materials=[], steps=["Rub","Observe"],
                                lanes=lanes[:2], together="Share what you felt.")
            monkeypatch.setattr(units, "generate_json", AsyncMock(return_value=guide))
            assert (await client.post(root+"/guide",json=request)).status_code == 502
            guide.lanes = lanes
            assert (await client.post(root+"/guide",json=request)).status_code == 200
            path = root+"/new-"+learner
            unit = dict(request=subject, revision=0, depth="One week", options=[],
                        parts=[dict(nodes[0], key="first", selected=True, guide=guide.model_dump()),
                               dict(nodes[1], key="second", selected=False, needs_keys=["first"])])
            assert (await client.put(path,json=unit)).json()["revision"] == 1
            assert (await client.put(path,json=unit)).status_code == 409
            saved = (await client.get(path)).json()
            assert not saved["parts"][1]["selected"]
            assert (await client.put(path,json=saved)).json()["revision"] == 2
            assert (await client.get(root)).json()[0]["count"] == 2
            parent, child, skill = (str(uuid4()) for _ in range(3))
            conn = await config.get_db_conn()
            try:
                await conn.execute('INSERT INTO "User"(id,name,email,role,"coppaVerified") VALUES ($1,$1,$2,$3,TRUE)', parent, parent+"@example.org", "PARENT")
                await conn.execute('INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                                   child, child+"@example.org", "STUDENT", parent)
                await conn.execute('INSERT INTO "CurriculumConcept"(id,title,description,track,difficulty) '
                                   "VALUES ($1,'Heat transfer','Heat transfer','CREATION_SCIENCE','EMERGING')", skill)
            finally:
                await conn.close()
            adult = {"Authorization":"Bearer "+token(parent)}
            kid = {"Authorization":"Bearer "+token(child)}
            foundation = str(uuid4())
            conn = await config.get_db_conn()
            try:
                await conn.execute('INSERT INTO "CurriculumConcept"(id,title,description,track,difficulty) '
                                   "VALUES ($1,'Temperature','Compare degrees','CREATION_SCIENCE','EMERGING')", foundation)
                await conn.execute('INSERT INTO "CurriculumConceptPrerequisite"("conceptId","prerequisiteId") VALUES($1,$2)',skill,foundation)
            finally:
                await conn.close()
            def alignment(key, quote, confidence=0.95):
                return units.Alignment(skill=key, proof_quote=quote, confidence=confidence,
                                       rationale="Compare the observed change after rubbing hands.")
            matches = units.Matches(matches=[alignment("invented", "Describe the change."),
                                             alignment(skill, "Describe the change.")])
            monkeypatch.setattr(units, "generate_json", AsyncMock(return_value=matches))
            for lane in lanes:
                focus = dict(lane=lane.model_dump(), title="Heat transfer", question="How can heat transfer?")
                match = checked(await client.post(root+"/adaptive/plan",json=focus,headers=kid))
                assert match["targets"] == [skill]
                assert match["checks"] == ["Check first • Temperature"]
            matches.matches = [alignment(skill,"Missing quotation"),alignment(skill,"Describe the change.",0.4)]
            assert checked(await client.post(root+"/adaptive/plan",json=focus,headers=kid))["targets"] == []
            assert checked(await client.post(root+"/adaptive/plan",json={**focus,"target":skill},headers=kid))["targets"] == []
            matches.matches = [alignment(skill,"Describe the change.")]
            chosen = checked(await client.post(root+"/adaptive/plan",json={**focus,"target":skill},headers=kid))
            assert chosen["targets"] == [skill]
            assert checked(await client.get(root+"/adaptive/progress",headers=kid))["credits"] == 0
            assert (await client.get(root+"/skills/search",params={"q":skill})).json()[0]["id"] == skill
            assert (await client.get(root+"/family/children",headers=adult)).json()[0]["id"] == child
            unit["parts"][0].update(target=skill, complete=True, lesson="new-old")
            assert (await client.put(path,json=unit,headers=adult)).status_code == 200
            route = path+"/assign/first"
            payload = dict(child=child,grade="6",revision=1)
            assert (await client.post(route,json=payload)).status_code == 403
            assert (await client.post(route,json=dict(payload,child=learner),headers=adult)).status_code == 403
            assert (await client.post(route,json=payload,headers=adult)).json()["created"]
            assert not (await client.post(route,json=payload,headers=adult)).json()["created"]
            # The learner Today uses this owner-scoped index, even before any classroom exists.
            summaries = checked(await client.get(root, headers=kid))
            assert len(summaries) == 1
            assert summaries[0]["topic"] == "Energy" and summaries[0]["count"] == 1
            assigned = summaries[0]["item"]
            assert assigned.startswith("new-")
            assert assigned not in {row["item"] for row in checked(await client.get(root, headers=adult))}
            assert assigned not in {row["item"] for row in checked(await client.get(root))}
            assert checked(await client.get(root + "/" + assigned, headers=adult)) is None
            copy = (await client.get(root+"/"+assigned,headers=kid)).json()
            assert copy["request"]["level"] == "6" and len(copy["parts"]) == 1
            part = copy["parts"][0]
            assert part["target"] == skill and not part["lesson"] and not part["complete"]
            assert [x["grade"] for x in part["guide"]["lanes"]] == ["6"]
            # A second same-grade child gets a separate copy and a different
            # readiness result because the foundation was actually demonstrated.
            sibling_id, attempt_id = str(uuid4()), str(uuid4())
            conn = await config.get_db_conn()
            try:
                await conn.execute('INSERT INTO "User"(id,name,email,role,"parentId","gradeLevel","coppaVerified") VALUES($1,$1,$2,$3,$4,$5,TRUE)',
                                   sibling_id, sibling_id+"@example.org", "STUDENT", parent, "6")
                await conn.execute("""INSERT INTO "EvidenceAttempt"(id,"studentId","canonicalSlug","lessonId",kind,content,"submissionKey")
                    VALUES($1,$2,'synthetic','another-unit','response','{"text":"compared temperature"}'::jsonb,$1)""",
                                   attempt_id,sibling_id)
                await conn.execute("""INSERT INTO "EvidenceEvaluation"(id,"attemptId","evaluatorId","skillId",result,reasoning)
                    VALUES($1,$2,$3,$4,'demonstrated','teacher fixture')""",str(uuid4()),attempt_id,parent,foundation)
                await conn.execute("""INSERT INTO "StudentSkillState"("studentId","skillId",status,"lastEvidenceId","lastDemonstratedAt")
                    VALUES($1,$2,'demonstrated',$3,now())""",sibling_id,foundation,attempt_id)
            finally:
                await conn.close()
            assert checked(await client.post(route,json={**payload,"child":sibling_id},headers=adult))["created"]
            second_headers = {"Authorization":"Bearer "+token(sibling_id)}
            second = checked(await client.get(root,headers=second_headers))[0]["item"]
            assert second != assigned
            assert checked(await client.get(root+"/"+second,headers=kid)) is None
            assert checked(await client.get(root+"/"+assigned,headers=second_headers)) is None
            sibling_focus = dict(lane=lanes[1].model_dump(), title="Heat transfer", question="How can heat transfer?",target=skill)
            assert checked(await client.post(root+"/adaptive/plan", json=sibling_focus, headers=second_headers))["checks"] == []
            assert checked(await client.post(root+"/adaptive/plan", json=sibling_focus, headers=kid))["checks"] == ["Check first • Temperature"]
            updated = checked(await client.get(path,headers=adult))
            updated["parts"][0]["guide"]["opening"] = "A revised opening for a future family investigation."
            assert checked(await client.put(path,json=updated,headers=adult))["revision"] == 2
            assert checked(await client.get(root+"/"+assigned,headers=kid))["parts"][0]["guide"]["opening"] == guide.opening
            assert checked(await client.get(root+"/"+second,headers=second_headers))["parts"][0]["guide"]["opening"] == guide.opening

            # The open-and-go weekly reference uses the real owner-scoped unit
            # map, preserves academic state, and only copies learner material.
            conn = await config.get_db_conn()
            try:
                await conn.execute('UPDATE "User" SET "gradeLevel"=$2 WHERE id=$1', child, "6")
            finally:
                await conn.close()
            assert (await client.get(root+"/weekly/context", headers=kid)).status_code == 403
            weekly_context = checked(await client.get(root+"/weekly/context", headers=adult))
            assert len(weekly_context["students"]) == 2
            before_credit = checked(await client.get(root+"/adaptive/progress", headers=kid))["credits"]
            pack = checked(await client.post(root+"/weekly/prepare", headers=adult,
                json={"direction":"Energy, heat & survival"}))
            assert len(pack["unit"]["parts"]) == 4
            assert pack["unit"]["parts"][1]["guide"]["teacher_key"]
            repeat = checked(await client.post(root+"/weekly/prepare", headers=adult,
                json={"direction":"Energy, heat & survival"}))
            assert repeat["item"] == pack["item"]
            copied_route = checked(await client.post(root+"/"+pack["item"]+"/assign-journey",
                headers=adult, json={"child":child,"grade":"6","revision":pack["unit"]["revision"]}))
            assert copied_route["created"]
            copy_week = checked(await client.get(root+"/"+copied_route["item"], headers=kid))
            assert copy_week["weekly"] is None
            assert all(p["guide"]["reading"] and not p["guide"]["teacher_key"] for p in copy_week["parts"])
            assert checked(await client.get(root+"/adaptive/progress", headers=kid))["credits"] == before_credit

            unknown = await client.get(path, headers={"Authorization": "Bearer " + token(str(uuid4()))})
            assert unknown.status_code == 403  # No durable account is no longer an allowed identity.
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_parent_and_student_chat_history_survives_new_sessions(monkeypatch):
    """Mounted API, real disposable PostgreSQL, separate parent/learner identities."""
    from app.api import conversation
    from app.connections.conversation_store import ConversationStore
    from app.services import synthesis

    redis = disposable_redis()
    stem = uuid4().hex
    parent, other_parent, child, other_child = [f"chat-{role}-{stem}" for role in ("parent", "other", "child", "other-child")]
    prompts = []
    outage = True

    async def answer(_system, user, **_kwargs):
        prompts.append(user)
        if outage:
            raise RuntimeError("synthetic provider outage")
        yield "This is a saved synthetic parent answer."

    store = ConversationStore()
    monkeypatch.setattr(conversation, "conversation_store", store)
    monkeypatch.setattr(synthesis, "stream_synthesis", answer)
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(redis_client, "redis_client", redis)
    try:
        conn = await config.get_db_conn()
        try:
            for uid, role, owner in [
                (parent, "PARENT", None), (other_parent, "PARENT", None),
                (child, "STUDENT", parent), (other_child, "STUDENT", other_parent),
            ]:
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                    uid, f"{uid}@example.test", role, owner,
                )
        finally:
            await conn.close()

        parent_path = "/api/parent/adeline"
        def headers(uid):
            return {"Authorization": f"Bearer {token(uid)}"}
        body = {"message": "What did my family learn?", "submission_key": f"parent-{stem}",
                "conversation_history": [{"role": "adeline", "content": "UNTRUSTED_TRANSIENT_HISTORY"}]}
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as client:
            # The shared dashboard must distinguish parents from learners even
            # when the test token does not carry the account's current role.
            identity = "/brain/auth/dashboard"
            assert (await client.get(identity)).status_code == 401
            for uid, role in [(child, "STUDENT"), (parent, "PARENT"), (other_parent, "PARENT")]:
                account = await client.get(identity, headers=headers(uid), params={"student_id": other_child})
                assert checked(account) == {"user_id": uid, "role": role, "name": uid}
                assert "no-store" in account.headers["cache-control"]
            assert (await client.get(identity, headers=headers(f"missing-{stem}"))).status_code == 403
            assert (await client.get(f"{parent_path}/history")).status_code == 401
            assert (await client.get(f"{parent_path}/history", headers=headers(child))).status_code == 403
            error = await client.post(parent_path, headers=headers(parent), json=body)
            assert error.status_code == 503 and "question is saved" in error.json()["detail"]
            first = checked(await client.get(f"{parent_path}/history", headers=headers(parent)))
            assert len(first["turns"]) == 1 and first["turns"][0]["question"] == body["message"]
            assert first["turns"][0]["answer"] is None
            assert checked(await client.get(f"{parent_path}/history", headers=headers(other_parent)))["turns"] == []
            assert "UNTRUSTED_TRANSIENT_HISTORY" not in prompts[-1]
        # Reopen as if on another device, retry the original key, then replay.
        outage = False
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as reopened:
            recovered = checked(await reopened.post(parent_path, headers=headers(parent), json=body))
            assert recovered["turn"]["id"] == first["turns"][0]["id"]
            assert recovered["response"] == recovered["turn"]["answer"]
            calls = len(prompts)
            assert checked(await reopened.post(parent_path, headers=headers(parent), json=body)) == recovered
            assert len(prompts) == calls
            assert (await reopened.post(parent_path, headers=headers(parent),
                                        json={**body, "message": "Different question"})).status_code == 409
            second = checked(await reopened.post(parent_path, headers=headers(parent), json={
                "message": "Can you explain more?", "submission_key": f"second-{stem}",
            }))
            assert body["message"] in prompts[-1] and recovered["response"] in prompts[-1]
            one = checked(await reopened.get(f"{parent_path}/history?limit=1", headers=headers(parent)))
            assert one["has_more"] and one["turns"] == [second["turn"]]
            older = checked(await reopened.get(
                f"{parent_path}/history?limit=1&before={one['turns'][0]['id']}", headers=headers(parent)
            ))
            assert not older["has_more"] and older["turns"] == [recovered["turn"]]
            assert checked(await reopened.get(f"{parent_path}/history", headers=headers(other_parent)))["turns"] == []
            # A same-named key belonging to another parent is a separate record.
            other = checked(await reopened.post(parent_path, headers=headers(other_parent), json=body))
            assert other["turn"]["id"] != recovered["turn"]["id"]
            assert len(checked(await reopened.get(f"{parent_path}/history", headers=headers(parent)))["turns"]) == 2

            await store.connect()
            await store.save_interaction(child, "My saved question", "My saved answer")
            await store.save_interaction(other_child, "Other private question", "Other private answer")
            student_path = f"/conversation/history/{child}"
            student_data = checked(await reopened.get(student_path, headers=headers(child)))
            assert [(item["role"], item["content"]) for item in student_data["messages"]] == [
                ("user", "My saved question"), ("adeline", "My saved answer"),
            ]
            assert checked(await reopened.get(student_path, headers=headers(parent))) == student_data
            assert (await reopened.get(student_path, headers=headers(other_parent))).status_code == 403
            assert (await reopened.get(student_path, headers=headers(other_child))).status_code == 403
            assert (await reopened.get(student_path)).status_code == 401
            latest = checked(await reopened.get(f"{student_path}?limit=1", headers=headers(child)))
            assert latest["has_more"] and latest["messages"][0]["content"] == "My saved answer"
            older = checked(await reopened.get(
                f"{student_path}?limit=1&before={latest['messages'][0]['id']}", headers=headers(child)
            ))
            assert not older["has_more"] and older["messages"][0]["content"] == "My saved question"
    finally:
        if store._engine:
            await store._engine.dispose()
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_mounted_account_roles_and_opportunity_board_device_sync(monkeypatch):
    """Use independent signed sessions on the mounted API and migrated test DB."""
    from app.api import opportunities as scout

    redis = disposable_redis()
    stem = uuid4().hex
    parent, learner, other, outsider, admin = (f"board-{role}-{stem}" for role in ("parent", "learner", "other", "outsider", "admin"))
    monkeypatch.setattr(scout, "_ready", False)
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(redis_client, "redis_client", redis)
    try:
        conn = await config.get_db_conn()
        try:
            for uid, role, owner in [(parent, "PARENT", None), (learner, "STUDENT", parent),
                                     (other, "PARENT", None), (outsider, "STUDENT", other),
                                     (admin, "ADMIN", None)]:
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","gradeLevel","coppaVerified") VALUES ($1,$1,$2,$3,$4,$5,TRUE)',
                    uid, f"{uid}@example.test", role, owner, "8",
                )
        finally:
            await conn.close()

        def bearer(uid, claim="STUDENT"):
            signed = jwt.encode({"sub": uid, "aud": "authenticated", "exp": time.time() + 300,
                                 "app_metadata": {"role": claim}}, config.STUDENT_JWT_SECRET, algorithm="HS256")
            return {"Authorization": f"Bearer {signed}"}

        base = "/brain/api/opportunities/board"
        item = scout._fallbacks("Oklahoma", 8)[0]
        import_body = {"owner": learner, "item": item, "stage": "Preparing", "action": "import"}
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as client:
            assert (await client.get("/brain/admin/env-check")).status_code == 401
            assert checked(await client.get("/brain/admin/env-check", headers=bearer(admin)))["users_total"] >= 5
            assert (await client.get("/brain/admin/env-check", headers=bearer(learner, "ADMIN"))).status_code == 403
            assert (await client.get("/brain/admin/env-check", headers=bearer(other, "ADMIN"))).status_code == 403
            conn = await config.get_db_conn()
            try:
                await conn.execute('UPDATE "User" SET role=\'PARENT\' WHERE id=$1', admin)
            finally:
                await conn.close()
            assert (await client.get("/brain/admin/env-check", headers=bearer(admin, "ADMIN"))).status_code == 403

            assert (await client.get(base)).status_code == 401
            assert (await client.post(base, headers=bearer(other), json=import_body)).status_code == 403
            assert (await client.post(base, headers=bearer(parent), json=import_body)).status_code == 403
            assert (await client.get(base, headers=bearer(learner), params={"expected_account": outsider})).status_code == 403
            assert (await client.post(base, headers=bearer(learner), params={"expected_account": outsider}, json=import_body)).status_code == 403
            record = checked(await client.post(base, headers=bearer(learner), json=import_body))["plan"]
            assert record["revision"] == 1 and record["stage"] == "Preparing"
            # Lost response and repeated import do not increment the revision.
            assert checked(await client.post(base, headers=bearer(learner), json=import_body))["plan"] == record
            for uid in (other, outsider):
                assert all(p["owner"] != learner for p in checked(await client.get(base, headers=bearer(uid))))
                assert (await client.post(base, headers=bearer(uid), json={**record, "stage": "Completed"})).status_code == 403

        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               cookies={"auth_token": token(parent)}) as family:
            result = await family.get(base)
            assert "no-store" in result.headers["cache-control"]
            profile = checked(result)[0]
            assert profile["managed"] and profile["plans"] == [record]
            approved = checked(await family.post(base, json={**record, "stage": "Parent review",
                "rules": "Grade 8 is allowed in the organizer rules.", "decision": "Eligible",
                "min_grade": 8, "evidence": "Parent cannot author evidence."}))["plan"]
            assert approved["revision"] == 2 and approved["decision"] == "Eligible"
            assert approved["evidence"] == ""

        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               cookies={"auth_token": token(learner)}) as reopened:
            assert checked(await reopened.get(base))[0]["plans"] == [approved]
            assert (await reopened.post(base, json=import_body)).status_code == 409
            assert (await reopened.post(base, json={**record, "stage": "Completed"})).status_code == 409
            draft = checked(await reopened.post(base, json={**approved, "rules": "Check new age and grade rules.",
                "requirements": ["Prepare a portfolio"], "project": True,
                "evidence": "An independently saved student draft of the work."}))["plan"]
            assert draft["decision"] == "Unchecked" and draft["revision"] == 3
            assert checked(await reopened.get(base))[0]["plans"] == [draft]
            assert checked(await reopened.post(base, json={**draft, "action": "remove"}))["removed"]
            assert checked(await reopened.get(base))[0]["plans"] == []
            assert (await reopened.post(base, json=import_body)).status_code == 409
            recreated = checked(await reopened.post(base, json={**import_body, "action": "save", "stage": "Saved"}))["plan"]
            assert recreated["revision"] == 5
            assert (await reopened.post(base, json={**draft, "stage": "Completed"})).status_code == 409
            assert checked(await reopened.get(base))[0]["plans"] == [recreated]
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_learner_chat_question_reservation_retry_and_exact_display(monkeypatch):
    """Mounted signed sessions, disposable Postgres, provider outage and retry."""
    from app.api import conversation
    from app.connections.conversation_store import ConversationStore

    redis = disposable_redis()
    stem = uuid4().hex
    learner, parent, stranger = (f"chat-recovery-{role}-{stem}" for role in ("learner", "parent", "stranger"))
    store = ConversationStore()
    monkeypatch.setattr(conversation, "conversation_store", store)
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(redis_client, "redis_client", redis)
    monkeypatch.setattr(cognitive_twin, "update_from_response", AsyncMock())
    monkeypatch.setattr(conversation, "load_student_state", AsyncMock(side_effect=RuntimeError("synthetic profile unavailable")))
    prompts = []
    interrupted = True
    fixture_block = {"block_type": "NARRATIVE", "title": "A saved diagram explanation", "content": "Water can change state."}
    async def model(_system, messages):
        prompts.append(messages)
        yield "Water has several physical states. "
        if interrupted:
            raise RuntimeError("synthetic interrupted stream")
        yield "<BLOCK>" + json.dumps(fixture_block) + "</BLOCK>"
        yield "Notice what changes when you heat it."

    monkeypatch.setattr(conversation, "_stream_llm", model)

    def headers(uid):
        return {"Authorization": f"Bearer {token(uid)}"}

    def events(response):
        assert response.status_code == 200, response.text
        return [(lines[0][7:], json.loads(lines[1][6:]))
                for frame in response.text.split("\n\n") if frame.strip()
                for lines in [frame.splitlines()]]

    try:
        conn = await config.get_db_conn()
        try:
            for uid, role, owner in [(parent, "PARENT", None), (learner, "STUDENT", parent), (stranger, "STUDENT", None)]:
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                    uid, f"{uid}@example.test", role, owner,
                )
        finally:
            await conn.close()
        await store.connect()
        old_ids = await store.save_interaction(learner, "Old question", "Old answer")
        key = "question-" + stem
        body = {"student_id": learner, "message": "How does water change?", "submission_key": key,
                "grade_level": "6", "conversation_history": [{"role": "adeline", "content": "UNTRUSTED_BROWSER_HISTORY"}]}
        endpoint = "/brain/conversation/stream"
        history = f"/brain/conversation/history/{learner}"
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as device:
            assert (await device.post(endpoint, json=body)).status_code == 401
            assert (await device.post(endpoint, headers=headers(parent), json=body)).status_code == 403
            assert (await device.post(endpoint, headers=headers(stranger), json=body)).status_code == 403
            failed = events(await device.post(endpoint, headers=headers(learner), json=body))
            assert failed[0][0] == "accepted" and failed[-1][0] == "error"
            assert not any(name == "done" for name, _ in failed)
            pending = checked(await device.get(history, headers=headers(learner)))["messages"]
            assert [m["id"] for m in pending[:2]] == list(map(str, old_ids))
            assert pending[-1]["content"] == body["message"] and pending[-1]["pending"] is True
            assert pending[-1]["submission_key"] == key
            assert pending[-1]["id"] == failed[0][1]["question_id"]
            assert prompts[-1] == [{"role": "user", "content": "Old question"},
                                   {"role": "assistant", "content": "Old answer"},
                                   {"role": "user", "content": body["message"]}]
            assert (await device.get(history, headers=headers(stranger))).status_code == 403

        interrupted = False
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as reopened:
            recovered = events(await reopened.post(endpoint, headers=headers(learner), json=body))
            assert recovered[0][1] == failed[0][1]
            assert recovered[-1][0] == "done" and recovered[-1][1]["saved"] is True
            assert any(name == "block" and data == fixture_block for name, data in recovered)
            completed = checked(await reopened.get(history, headers=headers(learner)))["messages"]
            assert len(completed) == 4 and completed[-2]["pending"] is False
            assert completed[-2]["id"] == pending[-1]["id"]
            assert completed[-1]["id"] == recovered[-1][1]["answer_id"]
            assert completed[-1]["segments"] == [
                {"type": "text", "content": "Water has several physical states. "},
                {"type": "block", "data": fixture_block},
                {"type": "text", "content": "Notice what changes when you heat it."},
            ]
            calls = len(prompts)
            replay = events(await reopened.post(endpoint, headers=headers(learner), json=body))
            assert replay[0][1] == recovered[0][1] and replay[-1] == recovered[-1]
            assert len(prompts) == calls
            assert checked(await reopened.get(history, headers=headers(parent)))["messages"] == completed
            assert (await reopened.post(endpoint, headers=headers(learner),
                                        json={**body, "message": "Different question"})).status_code == 409
            one = checked(await reopened.get(history, headers=headers(learner), params={"limit": 1}))
            older = checked(await reopened.get(history, headers=headers(learner),
                                               params={"limit": 1, "before": one["messages"][0]["id"]}))
            assert older["messages"][0]["pending"] is False

            # One attempt owns the same key even under simultaneous requests.
            other_key = "concurrent-" + stem
            reservations = await asyncio.gather(*[
                store.reserve_turn(learner, other_key, "Concurrent question", {"grade_level": "6"}) for _ in range(2)
            ])
            assert sorted(r["status"] for r in reservations) == ["busy", "reserved"]
            first = next(r for r in reservations if r["status"] == "reserved")
            assert (await reopened.post(endpoint, headers=headers(learner),
                                        json={**body, "submission_key": other_key, "message": "Concurrent question"})).status_code == 409
            # Simulate a terminated worker and prove a stale lease cannot seal.
            conn = await config.get_db_conn()
            try:
                await conn.execute("UPDATE conversation_messages SET turn_lease_until=NOW()-INTERVAL '1 second' "
                                   "WHERE student_id=$1 AND submission_key=$2 AND role='USER'", learner, other_key)
            finally:
                await conn.close()
            second = await store.reserve_turn(learner, other_key, "Concurrent question", {"grade_level": "9"})
            assert second["status"] == "reserved" and second["request"] == {"grade_level": "6"}
            assert second["question_id"] == first["question_id"]
            assert await store.finish_turn(learner, other_key, first["lease"], "Stale", [],
                                           zpd_zone="IN_ZPD", mastery_band="DEVELOPING", track="CREATION_SCIENCE") is None
            assert await store.finish_turn(learner, other_key, second["lease"], "Canonical",
                                           [{"type": "text", "content": "Canonical"}],
                                           zpd_zone="IN_ZPD", mastery_band="DEVELOPING", track="CREATION_SCIENCE")
            assert (await store.reserve_turn(learner, other_key, "Concurrent question", {}))["status"] == "complete"
            isolated = await store.reserve_turn(stranger, other_key, "Another student's question", {})
            assert isolated["status"] == "reserved" and isolated["question_id"] != second["question_id"]
    finally:
        if store._engine:
            await store._engine.dispose()
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_opportunity_private_drafts_recover_without_submitting_or_overwriting(monkeypatch):
    """Two independently authenticated devices and two roles on disposable Postgres."""
    from app.api import opportunities as scout

    redis = disposable_redis()
    stem = uuid4().hex
    parent, learner, other = (f"draft-{role}-{stem}" for role in ("parent", "learner", "other"))
    monkeypatch.setattr(scout, "_ready", False)
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(redis_client, "redis_client", redis)
    base = "/brain/api/opportunities/board"
    item = scout._fallbacks("Oklahoma", 8)[0]
    try:
        conn = await config.get_db_conn()
        try:
            for uid, role, owner in [(parent, "PARENT", None), (learner, "STUDENT", parent),
                                     (other, "PARENT", None)]:
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","gradeLevel","coppaVerified") VALUES ($1,$1,$2,$3,$4,$5,TRUE)',
                    uid, f"{uid}@example.test", role, owner, "8",
                )
        finally:
            await conn.close()
        def device(uid):
            return AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               cookies={"auth_token": token(uid)})

        async with device(learner) as first, device(learner) as second, device(parent) as family, device(other) as stranger:
            original = checked(await first.post(base, json={"owner": learner, "item": item}))["plan"]
            # Temporarily incomplete eligibility and exact raw line breaks are
            # valid for a private draft but not for an official application.
            fields = {"stage": "Preparing", "min_grade": 10, "max_grade": 8, "decision": "Eligible",
                      "skills": "  Prepare portfolio\n\n  Ask for a reference\n",
                      "project": True, "evidence": "Unsubmitted independent student notes."}
            body = {"owner": learner, "link": item["url"], "revision": 0, "base_revision": 1, "fields": fields}
            assert (await stranger.post(base + "/draft", json=body)).status_code == 403
            assert (await first.post(base + "/draft", json=body, params={"expected_account": other})).status_code == 403
            response = await first.post(base + "/draft", json=body)
            assert "no-store" in response.headers["cache-control"]
            saved = checked(response)
            assert saved["revision"] == 1 and saved["fields"]["skills"] == fields["skills"]
            assert saved["fields"]["decision"] == "Unchecked" and saved["fields"]["evidence"] == fields["evidence"]
            assert checked(await second.post(base + "/draft", json=body)) == saved
            profile = checked(await second.get(base))[0]
            assert profile["drafts"] == [saved] and profile["plans"] == [original]
            assert checked(await family.get(base))[0]["drafts"] == []
            assert checked(await stranger.get(base)) == []

            # Simultaneous revisions: the first writer wins, not last arrival.
            edits = [{**body, "revision": 1, "fields": {**fields, "skills": f"Version {i}"}} for i in range(2)]
            outcomes = await asyncio.gather(first.post(base + "/draft", json=edits[0]),
                                            second.post(base + "/draft", json=edits[1]))
            assert sorted(r.status_code for r in outcomes) == [200, 409]
            winner = checked(next(r for r in outcomes if r.is_success))
            assert winner["revision"] == 2
            assert checked(await second.get(base))[0]["drafts"] == [winner]
            assert (await first.post(base, json={**original, "draft_revision": 1})).status_code == 409

            parent_draft = checked(await family.post(base + "/draft", json={**body, "fields": {
                **fields, "rules": "Still checking requirements", "evidence": "Cannot author learner evidence."}}))
            assert parent_draft["fields"]["evidence"] == "" and parent_draft["fields"]["decision"] == "Eligible"
            official = checked(await family.get(base))[0]["plans"][0]
            assert official == original and official["decision"] == "Unchecked" and not official["project"]
            committed = checked(await family.post(base, json={**original, "rules": "Official rules allow grade 8.",
                "decision": "Eligible", "min_grade": 8, "draft_revision": parent_draft["revision"]}))
            approved = committed["plan"]
            assert approved["revision"] == 2 and approved["decision"] == "Eligible"
            assert committed["draft"]["fields"] is None and committed["draft"]["revision"] == 2
            assert checked(await second.get(base))[0]["drafts"] == [winner]
            # A stale official base cannot be overwritten even with the current draft revision.
            assert (await second.post(base, json={**approved, "draft_revision": 2})).status_code == 409

            # Explicitly reviewing against base 2 allows a new draft version, not a submission.
            rebased = checked(await second.post(base + "/draft", json={**body, "revision": 2, "base_revision": 2,
                "fields": {**fields, "min_grade": 7, "max_grade": 9}}))
            assert rebased["revision"] == 3
            assert checked(await family.get(base))[0]["plans"] == [approved]
            deleted = checked(await family.post(base, json={**approved, "action":"remove", "draft_revision": 2}))
            assert deleted["removed"] and checked(await family.get(base))[0]["plans"] == []
            reopened = checked(await first.get(base))[0]
            assert reopened["plans"] == [] and reopened["drafts"] == [rebased]
            assert reopened["drafts"][0]["item"] == original["item"]

            # Recreate with explicit acknowledgement; stale draft replay cannot revive cleared notes.
            restored = checked(await first.post(base, json={**original, "revision": 0, "draft_revision": 3,
                "requirements": ["Prepare portfolio"], "project": True, "evidence": fields["evidence"]}))
            assert restored["plan"]["revision"] == 4 and restored["draft"]["revision"] == 4
            assert restored["draft"]["fields"] is None and "assessment" not in restored["plan"]
            assert (await second.post(base + "/draft", json={**body, "revision": 2, "base_revision": 2})).status_code == 409
            assert checked(await second.get(base))[0]["plans"] == [restored["plan"]]
            # Parent link revocation blocks any later board/draft access.
            conn = await config.get_db_conn()
            try:
                await conn.execute('UPDATE "User" SET "parentId"=$2 WHERE id=$1', learner, other)
            finally:
                await conn.close()
            assert checked(await family.get(base)) == []
            assert (await family.post(base + "/draft", json={**body, "revision": 2})).status_code == 403
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_classroom_position_is_durable_revisioned_and_not_evidence(monkeypatch):
    """A second signed-in client sees the last acknowledged page, not browser state."""
    redis = disposable_redis()
    suffix = uuid4().hex
    learner, parent, outsider = (f"position-{role}-{suffix}" for role in ("learner", "parent", "outsider"))
    for module in (canonical_store, rate_limit, redis_client):
        monkeypatch.setattr(module, "redis_client", redis)
    try:
        conn = await config.get_db_conn()
        try:
            for user_id, role, owner in ((parent, "PARENT", None), (learner, "STUDENT", parent), (outsider, "STUDENT", None)):
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                    user_id, f"{user_id}@example.test", role, owner,
                )
        finally:
            await conn.close()
        path = f"/brain/classroom/{learner}/{ESTUARY_ITEM}"
        auth = {"Authorization": f"Bearer {token(learner)}"}
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test", headers=auth) as first:
            opened = checked(await first.post(path, json={"topic": "Estuaries", "track": "CREATION_SCIENCE", "level": "8"}))
            assert opened["position"] == {"scene_id": None, "revision": 0}
            scenes = opened["classroom"]["scenes"]
            assert scenes[0]["response_required"] and not scenes[1].get("response_required")
            initial = {"scene_id": scenes[0]["id"], "revision": 0}
            for actor in (parent, outsider):
                assert (await first.post(f"{path}/position", headers={"Authorization": f"Bearer {token(actor)}"}, json=initial)).status_code == 403
            assert (await first.post(f"{path}/position", json={"scene_id": "not-a-page", "revision": 0})).status_code == 422
            assert (await first.post(f"{path}/position", json={"scene_id": scenes[1]["id"], "revision": 0})).status_code == 422
            receipt = checked(await first.post(f"{path}/position", json=initial))
            assert receipt == {**initial, "revision": 1}
            assert checked(await first.post(f"{path}/position", json=initial)) == receipt
            assert checked(await first.get(path))["responses"] == {}
            conn = await config.get_db_conn()
            try:
                assert await conn.fetchval('SELECT count(*) FROM "EvidenceAttempt" WHERE "studentId"=$1', learner) == 0
            finally:
                await conn.close()
            answer = {"scene_id": scenes[0]["id"], "text": "I predict the more dense salt water will settle underneath.",
                      "submission_key": suffix}
            assert checked(await first.post(f"{path}/responses", json=answer))["saved"]
            async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test", headers=auth) as second:
                reopened = checked(await second.get(path))
                assert reopened["position"] == receipt
                assert reopened["responses"][scenes[0]["id"]]["text"] == answer["text"]
                next_page = {"scene_id": scenes[1]["id"], "revision": 1}
                moved = checked(await second.post(f"{path}/position", json=next_page))
                assert moved == {**next_page, "revision": 2}
                assert (await first.post(f"{path}/position", json=initial)).status_code == 409
                assert checked(await first.get(path))["position"] == moved
                assert checked(await second.post(f"{path}/position", json=next_page)) == moved
                assert (await second.post(f"{path}/position", json={"scene_id": scenes[-1]["id"], "revision": 2})).status_code == 422
            final = checked(await first.get(path))
            assert final["responses"] == reopened["responses"] and final["dialogue"] == {}
            conn = await config.get_db_conn()
            try:
                assert await conn.fetchval('SELECT count(*) FROM "EvidenceAttempt" WHERE "studentId"=$1', learner) == 1
                assert await conn.fetchval('SELECT count(*) FROM "StudentSkillState" WHERE "studentId"=$1', learner) == 0
                assert await conn.fetchval('SELECT count(*) FROM "TranscriptEntry" WHERE "studentId"=$1', learner) == 0
            finally:
                await conn.close()
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_classroom_private_drafts_resume_without_awarding_evidence(monkeypatch):
    from app.curriculum.classroom import Blueprint, Classroom, Scene
    from tests.test_classroom import blueprint, scene
    from tests.test_interactive_models import model_scene

    redis = disposable_redis()
    suffix = uuid4().hex
    learner, parent, outsider, admin = (f"draft-{role}-{suffix}" for role in ("learner", "parent", "outsider", "admin"))
    for module in (canonical_store, rate_limit, redis_client):
        monkeypatch.setattr(module, "redis_client", redis)
    coach = AsyncMock(side_effect=lambda policy, schema, context: schema.model_validate({"message": "Compare the two observations.", "teaching_move": "explain"}))
    monkeypatch.setattr(classrooms, "generate_json", coach)
    try:
        conn = await config.get_db_conn()
        try:
            for user_id, role, owner in ((parent, "PARENT", None), (learner, "STUDENT", parent), (outsider, "STUDENT", None), (admin, "ADMIN", None)):
                await conn.execute('INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                                   user_id, f"{user_id}@example.test", role, owner)
        finally:
            await conn.close()
        request = {"topic": f"Synthetic heating model {suffix}", "track": "CREATION_SCIENCE", "level": "8"}
        plan = blueprint()
        plan["scenes"][0].update(type="interactive", purpose="independent_attempt")
        model = Classroom(blueprint=Blueprint(**plan), scenes=[model_scene(), *[Scene(**scene(i)) for i in range(1, 4)]])
        slug = await current_classroom_slug(request, learner)
        await canonical_store.canonical_store.save(slug, {
            "id": slug, "topic": request["topic"], "title": model.blueprint.title, "track": request["track"],
            "oas_standards": [], "researcher_activated": False, "agent_name": "CI seed",
            "blocks": [{"metadata": {"classroom": model.model_dump()}}],
        })
        path = f"/brain/classroom/{learner}/draft-{suffix}"
        auth = {"Authorization": f"Bearer {token(learner)}"}

        def draft(scene_id, channel, text, revision=0, base=None, activity=None, key=None):
            return {"scene_id": scene_id, "channel": channel, "revision": revision, "value": {
                "submission_key": key or uuid4().hex, "base_submission_key": base, "text": text, "activity": activity,
            }}

        async def evidence_count():
            conn = await config.get_db_conn()
            try:
                count = await conn.fetchval('SELECT count(*) FROM "EvidenceAttempt" WHERE "studentId"=$1', learner)
                assert await conn.fetchval('SELECT count(*) FROM "TranscriptEntry" WHERE "studentId"=$1', learner) == 0
                return count
            finally:
                await conn.close()

        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test", headers=auth) as first:
            opened = checked(await first.post(path, json=request))
            assert opened["drafts_available"] and opened["responses"] == {}
            assert checked(await first.get(path + "/drafts")) == {}
            body = draft("s1", "work", "My unfinished explanation.")
            for actor in (parent, outsider, admin):
                headers = {"Authorization": f"Bearer {token(actor)}"}
                assert (await first.get(path + "/drafts", headers=headers)).status_code == 403
                assert (await first.post(path + "/drafts", headers=headers, json=body)).status_code == 403
            initial = checked(await first.post(path + "/drafts", json=body))
            assert initial == {"revision": 1, "value": body["value"]}
            assert checked(await first.post(path + "/drafts", json=body)) == initial
            question = draft("s1", "question", "Why does the temperature stop rising?")
            asked = checked(await first.post(path + "/drafts", json=question))
            assert await evidence_count() == 0
            assert checked(await first.get(path))["dialogue"] == {}
            parent_state = checked(await first.get(path, headers={"Authorization": f"Bearer {token(parent)}"}))
            assert "private_drafts" not in parent_state and body["value"]["text"] not in json.dumps(parent_state)
            assert question["value"]["text"] not in json.dumps(parent_state)
            coach.assert_not_awaited()

            async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test", headers=auth) as second:
                response = await second.get(path + "/drafts")
                assert response.headers.get("cache-control") == "private, no-store"
                assert checked(response) == {"s1": {"work": initial, "question": asked}}
                later = draft("s1", "work", "My completed explanation.", revision=1)
                updated = checked(await second.post(path + "/drafts", json=later))
                assert updated["revision"] == 2
                assert (await first.post(path + "/drafts", json=body)).status_code == 409
                stale_submit = {"scene_id": "s1", "text": body["value"]["text"], "submission_key": body["value"]["submission_key"], "draft_revision": 1}
                assert (await first.post(path + "/responses", json=stale_submit)).status_code == 409
                assert await evidence_count() == 0
                submitted = {"scene_id": "s1", "text": later["value"]["text"], "submission_key": later["value"]["submission_key"], "draft_revision": 2}
                receipt = checked(await second.post(path + "/responses", json=submitted))
                assert checked(await first.post(path + "/responses", json=submitted)) == receipt
                assert await evidence_count() == 1
                assert checked(await first.get(path + "/drafts"))["s1"]["work"] == {"revision": 3, "value": None}
                assert (await first.post(path + "/drafts", json=later)).status_code == 409

                message = {"scene_id": "s1", "message": question["value"]["text"], "submission_key": question["value"]["submission_key"], "draft_revision": 1}
                turn = checked(await second.post(path + "/conversation", json=message))
                assert checked(await first.post(path + "/conversation", json=message)) == turn
                coach.assert_awaited_once()
                assert checked(await first.get(path + "/drafts"))["s1"]["question"] == {"revision": 2, "value": None}
                assert (await first.post(path + "/drafts", json=question)).status_code == 409
                assert await evidence_count() == 1

                prediction = {"stage": "prediction", "prediction": "The ice will warm up.", "inputs": {}, "trials": []}
                predicted = draft("s0", "work", prediction["prediction"], activity=prediction)
                first_lab = checked(await second.post(path + "/drafts", json=predicted))
                observation = {"stage": "observation", "prediction": prediction["prediction"], "inputs": {"energy_kj": 20.9}, "trials": [{"energy_kj": 4.2}, {"energy_kj": 20.9}]}
                premature = draft("s0", "work", "The temperature stayed at zero.", revision=1, activity=observation)
                assert (await first.post(path + "/drafts", json=premature)).status_code == 422
                assert checked(await first.get(path + "/drafts"))["s0"]["work"] == first_lab
                assert await evidence_count() == 1
                prediction_submit = {"scene_id": "s0", "text": prediction["prediction"], "activity": prediction,
                                     "submission_key": predicted["value"]["submission_key"], "draft_revision": 1}
                assert checked(await second.post(path + "/responses", json=prediction_submit))["saved"]
                assert await evidence_count() == 2
                partial = draft("s0", "work", "", revision=2, base=prediction_submit["submission_key"], activity=observation)
                saved_lab = checked(await first.post(path + "/drafts", json=partial))
                assert checked(await second.get(path + "/drafts"))["s0"]["work"] == saved_lab
                assert saved_lab["value"]["activity"]["trials"] == observation["trials"]
                assert await evidence_count() == 2  # Recording trials in a draft isn't a submission.
                discard = {"scene_id": "s0", "channel": "work", "revision": 3, "value": None}
                assert checked(await second.post(path + "/drafts", json=discard)) == {"revision": 4, "value": None}
                assert (await first.post(path + "/drafts", json=partial)).status_code == 409
                assert await evidence_count() == 2
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_reading_checkpoint_survives_device_switch_and_is_private():
    redis = disposable_redis()
    from app.api import reading_session
    suffix = uuid4().hex
    learner, sibling = f"reader-{suffix}", f"sibling-{suffix}"
    try:
        conn = await config.get_db_conn()
        try:
            for user_id in (learner, sibling):
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"gradeLevel","coppaVerified") VALUES ($1,$1,$2,\'STUDENT\',\'8\',TRUE)',
                    user_id, f"{user_id}@example.test",
                )
            # A new disposable CI database can use the same compatibility path as production.
            reading_session._COLUMNS_READY = False
        finally:
            await conn.close()
        path = "/api/reading-session"
        auth = {"Authorization": f"Bearer {token(learner)}"}
        create = {"book_id": "just-so-stories", "status": "wishlist", "expected_student_id": learner}
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test", headers=auth) as first:
            wish = checked(await first.post(path, json=create))
            opened = checked(await first.post(path, json=dict(create, status="reading")))
            assert opened["id"] == wish["id"] and opened["status"] == "reading"
            progress = path + "/" + opened["id"] + "/progress"
            initial = {"revision": opened["progress_revision"], "current_location": "epubcfi(/6/2!/4/8)",
                       "reading_seconds": 91, "bookmarks": [{"cfi": "epubcfi(/6/2!/4/8)", "chapter": "one.xhtml"}],
                       "expected_student_id": learner}
            saved = checked(await first.patch(progress, json=initial))
            assert saved["status"] == "reading" and saved["completed_at"] is None
            assert saved["reading_seconds"] == 91 and saved["reading_minutes"] == 1
            assert checked(await first.patch(progress, json=initial)) == saved
            async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test", headers=auth) as second:
                reopened = checked(await second.post(path, json=dict(create, status="reading")))
                assert reopened == saved
                shelf = checked(await second.get(path))
                assert shelf["reading"][0]["bookmarks"] == initial["bookmarks"]
                newer = dict(initial, revision=saved["progress_revision"], current_location="epubcfi(/6/4!/4/10)", reading_seconds=125)
                latest = checked(await second.patch(progress, json=newer))
                assert latest["reading_seconds"] == 125 and latest["progress_revision"] == saved["progress_revision"] + 1
                assert (await first.patch(progress, json=initial)).status_code == 409
                assert (await first.patch(path + "/" + opened["id"], json={"current_location":"stale"})).status_code == 409
            async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                                  headers={"Authorization": f"Bearer {token(sibling)}"}) as other:
                assert (await other.patch(progress, json=dict(initial, expected_student_id=sibling))).status_code == 403
                assert (await other.post(path, json=create)).status_code == 403
                assert checked(await other.get(path))["reading"] == []
                own = checked(await other.post(path, json=dict(create, expected_student_id=sibling, status="reading")))
                assert own["id"] != opened["id"] and own["reading_seconds"] == 0 and own["bookmarks"] == []
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_monitor_ticket_and_snapshot_enforce_household_and_single_use(monkeypatch):
    from app.api import realtime
    redis = disposable_redis()
    monkeypatch.setattr(realtime, "redis_client", redis)
    suffix = uuid4().hex
    parent, learner, outsider = [f"monitor-{role}-{suffix}" for role in ("parent", "child", "outsider")]
    try:
        conn = await config.get_db_conn()
        try:
            for user_id, role, owner in ((parent, "PARENT", None), (learner, "STUDENT", parent), (outsider, "PARENT", None)):
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","coppaVerified") VALUES ($1,$1,$2,$3,$4,TRUE)',
                    user_id, f"{user_id}@example.test", role, owner,
                )
        finally:
            await conn.close()
        path = f"/monitor/{learner}"
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as anon:
            assert (await anon.get(path + "/snapshot")).status_code == 401
            assert (await anon.post(path + "/ticket")).status_code == 401
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers={"Authorization": f"Bearer {token(outsider)}"}) as other:
            assert (await other.get(path + "/snapshot")).status_code == 403
            assert (await other.post(path + "/ticket")).status_code == 403
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers={"Authorization": f"Bearer {token(parent)}"}) as owner:
            receipt = await owner.post(path + "/ticket")
            issued = checked(receipt)
            assert receipt.headers["cache-control"] == "private, no-store"
            assert issued["expires_in"] == 45
            ws = SimpleNamespace(headers={"sec-websocket-protocol": "adeline-monitor, " + issued["ticket"]})
            assert await realtime._authorize_monitor(ws, learner) == parent
            assert await realtime._authorize_monitor(ws, learner) is None
            wrong = checked(await owner.post(path + "/ticket"))
            ws2 = SimpleNamespace(headers={"sec-websocket-protocol": "adeline-monitor, " + wrong["ticket"]})
            assert await realtime._authorize_monitor(ws2, outsider) is None
            assert await realtime._authorize_monitor(ws2, learner) is None
        closed = AsyncMock()
        await realtime.monitor_ws(SimpleNamespace(headers={}, close=closed), learner)
        closed.assert_awaited_once_with(code=1008)
        legacy = AsyncMock()
        await realtime.session_ws(SimpleNamespace(close=legacy), "legacy")
        legacy.assert_awaited_once_with(code=1008)
    finally:
        await config.close_db_pool()
        await redis.aclose()



@pytest.mark.asyncio
async def test_everyday_activity_and_opportunity_evidence_require_parent_review(monkeypatch):
    from app.api import activities, opportunities
    from app.connections.curriculum_graph import curriculum_graph
    redis = disposable_redis()
    monkeypatch.setattr(opportunities, "_ready", False)
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(redis_client, "redis_client", redis)
    suffix = uuid4().hex
    parent, learner, outsider = [f"activity-{role}-{suffix}" for role in ("parent", "child", "other")]
    skill = f"SCI.ACTIVITY.{suffix}"
    report_text = "I compared dough with and without yeast; yeast releases carbon dioxide during fermentation."
    monkeypatch.setattr(activities, "_map_activity_with_gemini", AsyncMock(return_value={
        "categories": ["baking"], "course_title": "Bread fermentation", "primary_track": "CREATION_SCIENCE",
    }))
    monkeypatch.setattr(curriculum_graph, "get_grade_standards", AsyncMock(return_value=[
        {"id": skill, "track": "CREATION_SCIENCE", "subject": "Science", "description": "Explain fermentation", "mastered": False},
    ]))
    evaluator = AsyncMock(return_value={"learning_status": "EXTENDING", "standard_codes": [skill, "invented"],
                                        "concepts_demonstrated": ["fermentation"], "mastery_question": None})
    monkeypatch.setattr(activities, "_evaluate_concept_mastery", evaluator)
    from app.services import storage
    attachment = "https://example.test/synthetic-photo.jpg"
    monkeypatch.setattr(activities, "upload_mastery_evidence", AsyncMock(return_value="synthetic-private-key"))
    monkeypatch.setattr(activities, "get_evidence_url", AsyncMock(return_value=attachment))
    monkeypatch.setattr(storage, "get_evidence_url", AsyncMock(return_value=attachment))
    try:
        conn = await config.get_db_conn()
        try:
            for user_id, role, owner in ((parent, "PARENT", None), (learner, "STUDENT", parent), (outsider, "STUDENT", None)):
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","gradeLevel",state,"coppaVerified") VALUES ($1,$1,$2,$3,$4,$5,$6,TRUE)',
                    user_id, f"{user_id}@example.test", role, owner, "8" if role == "STUDENT" else None, "Oklahoma",
                )
            await conn.execute(
                'INSERT INTO "OASStandard"(code,subject,grade,"gradeBand",strand,description,track) '
                "VALUES ($1,'Science',8,'6-8','Synthetic test only','Explain fermentation','CREATION_SCIENCE')",
                skill,
            )
        finally:
            await conn.close()

        def device(who):
            return AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers={"Authorization": f"Bearer {token(who)}"})

        report = {"student_id": learner, "description": report_text, "grade_level": "8", "activity_date": "2026-12-23"}
        ledger_path = f"/curriculum/students/{learner}/portfolio"
        async with device(learner) as child:
            result = checked(await child.post("/activities/report", json=report))
            assert result["evidence_saved"] and not result["sealed"]
            assert result["credit_hours"] == 0 and result["standards_mastered"] == []
            assert result["suggested_standard_codes"] == [skill]
            changed_owner = await child.post("/activities/report", json=dict(report, student_id=outsider))
            assert changed_owner.status_code == 403
            replay = checked(await child.post("/activities/report", json=report))
            assert replay["activity_id"] == result["activity_id"]
            evaluator.assert_awaited_once()
            attached = checked(await child.post(f"/activities/{result['activity_id']}/evidence",
                                  files={"file": ("photo.jpg", b"synthetic", "image/jpeg")}))
            assert attached["file_url"] == attachment
            listing = checked(await child.get(f"/activities/{learner}"))
            assert listing["total_credits"] == 0 and listing["activities"][0]["evidence_saved"]
            assert listing["activities"][0]["evidence_urls"] == [attachment]
            saved = checked(await child.get(ledger_path))
            assert len(saved["attempts"]) == 1 and saved["evaluations"] == []
            attempt = saved["attempts"][0]
            assert attempt["content"]["text"] == report_text
            review_path = f"/curriculum/students/{learner}/evidence/{attempt['id']}/evaluate"
            finding = {"skill_id": skill, "result": "demonstrated", "reasoning": "Observed learner explain the controlled comparison."}
            assert (await child.post(review_path, json=finding)).status_code == 403
            forged = {"canonical_slug": "everyday-learning", "lesson_id": "activity-forged", "kind": "real_world_action",
                      "content": {"text": "I did work"}, "submission_key": "activity-report:forged"}
            assert (await child.post(f"/curriculum/students/{learner}/evidence", json=forged)).status_code == 422
            # The same activity writer must remain safe when invoked by the account-owned opportunity board.
            item = opportunities._fallbacks("Oklahoma", 8)[0]
            project = opportunities.Plan(owner=learner, item=item, project=True,
                evidence="I independently explained the variables in my yeast experiment and how I controlled them.",
                action="assess")
            submission = checked(await child.post("/brain/api/opportunities/board", json=project.model_dump(mode="json")))
            assessment = submission["plan"]["assessment"]
            assert assessment["evidence_saved"] and not assessment["sealed"] and assessment["credit_hours"] == 0
            # Model outage still saves the learner's report without granting credit.
            evaluator.side_effect = RuntimeError("synthetic provider outage")
            outage = checked(await child.post("/activities/report", json=dict(report, description="I recorded the temperature every ten minutes.")))
            assert outage["evidence_saved"] and not outage["sealed"] and not outage["suggested_standard_codes"]
        async with device(outsider) as other:
            assert (await other.get(ledger_path)).status_code == 403
            assert (await other.get(f"/activities/{learner}")).status_code == 403
            assert (await other.post(f"/activities/{result['activity_id']}/evidence",
                                     files={"file": ("photo.jpg", b"mock", "image/jpeg")})).status_code == 404
            assert (await other.post(review_path, json=finding)).status_code == 403
        conn = await config.get_db_conn()
        try:
            for table in ("TranscriptEntry", "StandardMastery", "StudentSkillState"):
                assert await conn.fetchval(f'SELECT COUNT(*) FROM "{table}" WHERE "studentId"=$1', learner) == 0
            assert await conn.fetchval("SELECT COUNT(*) FROM student_journal WHERE student_id=$1", learner) == 0
        finally:
            await conn.close()
        async with device(parent) as owner:
            saved = checked(await owner.get(ledger_path))
            assert len(saved["attempts"]) == 3
            assert next(a for a in saved["attempts"] if a["id"] == attempt["id"])["activity_evidence_urls"] == [attachment]
            checked(await owner.post(review_path, json=finding))
            reviewed = checked(await owner.get(ledger_path))
            assert reviewed["evaluations"][0]["evaluatorId"] == parent
        conn = await config.get_db_conn()
        try:
            assert await conn.fetchval('SELECT COUNT(*) FROM "StudentSkillState" WHERE "studentId"=$1', learner) == 1
            assert await conn.fetchval('SELECT COUNT(*) FROM "TranscriptEntry" WHERE "studentId"=$1', learner) == 0
        finally:
            await conn.close()
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_curriculum_library_is_read_only_and_learner_scoped(monkeypatch):
    from app.services.curriculum_library import library_item_id
    redis = disposable_redis()
    monkeypatch.setattr(rate_limit, "redis_client", redis)
    monkeypatch.setattr(redis_client, "redis_client", redis)
    suffix = uuid4().hex
    parent, learner, sibling, outsider = [f"library-{role}-{suffix}" for role in ("parent", "child", "sibling", "other")]
    skill, historical = f"SCI.LIBRARY.{suffix}", f"SCI.ARCHIVE.{suffix}"
    try:
        conn = await config.get_db_conn()
        try:
            for user_id, role, owner in ((parent, "PARENT", None), (learner, "STUDENT", parent),
                                         (sibling, "STUDENT", parent), (outsider, "PARENT", None)):
                await conn.execute(
                    'INSERT INTO "User"(id,name,email,role,"parentId","gradeLevel","coppaVerified") VALUES ($1,$1,$2,$3,$4,$5,TRUE)',
                    user_id, f"{user_id}@example.test", role, owner, "5" if role == "STUDENT" else None,
                )
            for identifier, status in ((skill, "VERIFIED_IDENTITY"), (historical, "LEGACY")):
                await conn.execute(
                    """INSERT INTO "OASStandard"(code,subject,grade,"gradeBand",strand,description,track,
                        "progressionLane","progressionReviewStatus","progressionIsTerminal",
                        "progressionSourceTitle","progressionSourceUrl","progressionSourceVersion")
                        VALUES ($1,'Science',5,'3-5','PS3',$2,'CREATION_SCIENCE',
                        'science:5:PS3',$3,true,'Synthetic curriculum source','https://example.test/standards','2020')""",
                    identifier, "Explain energy transfer " + suffix, status,
                )
        finally:
            await conn.close()

        def device(who=None):
            return AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                headers={"Authorization": f"Bearer {token(who)}"} if who else {})

        catalog = "/curriculum/library"
        scoped = f"/curriculum/students/{learner}/library"
        async with device() as anon:
            assert (await anon.get(catalog)).status_code == 401
        async with device(parent) as owner:
            result = await owner.get(catalog, params={"q": suffix})
            assert result.headers["cache-control"] == "private, no-store"
            public = checked(result)
            assert len(public["tracks"]) == 10 and public["match_count"] == 1
            entry = public["items"][0]
            assert entry["id"] == skill and entry["item_id"] == library_item_id(skill)
            assert "progress" not in entry and "saved_lesson" not in entry
            private = checked(await owner.get(scoped, params={"q": suffix, "grade": 5}))
            assert private["items"][0]["progress"] == "not_started"
            assert private["items"][0]["saved_lesson"] is None
            assert checked(await owner.get(scoped, params={"q": suffix, "grade": 4}))["items"] == []
            resolved = checked(await owner.get(scoped + "/target", params={"target": skill}))
            assert resolved["request"]["targets"] == [skill] and resolved["request"]["level"] == "5"
            assert resolved["item_id"] == entry["item_id"]
            assert (await owner.get(scoped + "/target", params={"target": historical})).status_code == 404
        async with device(learner) as child:
            assert checked(await child.get(scoped, params={"q": suffix}))["items"][0]["id"] == skill
            forged = dict(resolved["request"], targets=[historical])
            assert (await child.post(f"/classroom/{learner}/{resolved['item_id']}", json=forged)).status_code == 422
            assert (await child.get(f"/curriculum/students/{sibling}/library", params={"q": suffix})).status_code == 403
        async with device(outsider) as other:
            assert (await other.get(scoped)).status_code == 403
            assert (await other.get(scoped + "/target", params={"target": skill})).status_code == 403
        conn = await config.get_db_conn()
        try:
            assert await conn.fetchval('SELECT COUNT(*) FROM "StudentExperience" WHERE "studentId"=$1', learner) == 0
            assert await conn.fetchval('SELECT COUNT(*) FROM "StudentSkillState" WHERE "studentId"=$1', learner) == 0
        finally:
            await conn.close()
        from app.connections.student_experience_store import student_experience_store
        from app.curriculum.classroom import CLASSROOM_VERSION
        key = classrooms.plan_key("saved-library-" + suffix)
        await student_experience_store.claim(learner, key, "synthetic-library-" + suffix)
        await student_experience_store.save_ready(learner, key, title="Synthetic saved lesson",
            track="CREATION_SCIENCE", blocks=[], metadata={"format_version": CLASSROOM_VERSION,
                "phase": "ready", "request": resolved["request"]})
        async with device(learner) as child:
            item = checked(await child.get(scoped, params={"q": suffix}))["items"][0]
            assert item["saved_lesson"] == {"item_id": "saved-library-" + suffix, "phase": "ready"}
        async with device(sibling) as other_child:
            item = checked(await other_child.get(f"/curriculum/students/{sibling}/library", params={"q": suffix}))["items"][0]
            assert item["saved_lesson"] is None
    finally:
        await config.close_db_pool()
        await redis.aclose()


@pytest.mark.asyncio
async def test_cross_unit_review_queue_is_current_learner_owned_and_read_only():
    """Real Postgres, mounted authenticated route, no paid generation."""
    learner, sibling, adult = (str(uuid4()) for _ in range(3))
    keys = {label: str(uuid4()) for label in (
        "due", "recent", "developing", "foreign", "mismatch", "unmapped", "secure")}
    attempts = {label: str(uuid4()) for label in keys}
    conn = await config.get_db_conn()
    try:
        for uid, role in ((learner, "STUDENT"), (sibling, "STUDENT"), (adult, "PARENT")):
            await conn.execute('INSERT INTO "User"(id,name,email,role,"gradeLevel","coppaVerified") VALUES($1,$1,$2,$3,$4,TRUE)',
                               uid, uid+"@example.org", role, "6")
        for label, skill in keys.items():
            if label != "unmapped":
                await conn.execute('''INSERT INTO "CurriculumConcept"(id,title,description,track,difficulty)
                    VALUES($1,$2,$2,'APPLIED_MATHEMATICS','EMERGING')''', skill, label)
            owner = sibling if label == "foreign" else learner
            await conn.execute('''INSERT INTO "EvidenceAttempt"(id,"studentId","canonicalSlug","lessonId",kind,content,"submissionKey")
                VALUES($1,$2,'old-unit',$3,'response','{"text":"synthetic review fixture"}'::jsonb,$1)''',
                               attempts[label], owner, "different-unit-"+label)
            status = "developing" if label == "developing" else "secure" if label == "secure" else "demonstrated"
            await conn.execute('''INSERT INTO "EvidenceEvaluation"(id,"attemptId","evaluatorId","skillId",result,reasoning)
                VALUES($1,$2,$3,$4,$5,'controlled fixture')''',
                               str(uuid4()), attempts[label], adult, skill,
                               "developing" if label == "mismatch" else status)
            await conn.execute('''INSERT INTO "StudentSkillState"("studentId","skillId",status,"lastEvidenceId","lastDemonstratedAt")
                VALUES($1,$2,$3,$4,CASE WHEN $5 THEN now()-interval '2 days' ELSE now()-interval '20 days' END)''',
                               learner, skill, status, attempts[label], label == "recent")
        before = await conn.fetch('SELECT * FROM "StudentSkillState" WHERE "studentId"=$1 ORDER BY "skillId"', learner)
    finally:
        await conn.close()
    try:
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test") as client:
            path = "/brain/unit-maps/adaptive/reviews"
            def headers(uid):
                return {"Authorization": "Bearer "+token(uid)}
            rows = checked(await client.get(path, headers=headers(learner)))
            assert {r["title"] for r in rows} == {"due", "developing", "secure"}
            assert rows[0]["action"] == "reteach"
            assert all(r["request"]["targets"] == [keys[r["title"]]] for r in rows)
            assert all(r["item_id"].startswith("review-") for r in rows)
            assert checked(await client.get(path, headers=headers(sibling))) == []
            assert checked(await client.get(path, headers=headers(adult))) == []
            assert checked(await client.get(path, headers=headers(learner))) == rows
            coverage = checked(await client.get("/curriculum/library/coverage", headers=headers(learner)))
            assert len(coverage["tracks"]) == 10
            assert all(len(track["grades"]) == 14 for track in coverage["tracks"])
            assert "not proof" in coverage["scope"]
            for label, expected in (("due","demonstrated"), ("developing","developing"),
                                    ("foreign","not_started"), ("mismatch","not_started")):
                library = checked(await client.get(f"/curriculum/students/{learner}/library",
                    params={"q": keys[label]}, headers=headers(learner)))
                assert library["items"][0]["progress"] == expected

            # Neither a read nor another account's fabricated review ID can
            # create a lesson or write evidence/mastery.
            wrong = await client.post("/brain/classroom/"+sibling+"/"+rows[0]["item_id"],
                                      json=rows[0]["request"], headers=headers(sibling))
            assert wrong.status_code == 409
            conn = await config.get_db_conn()
            try:
                assert await conn.fetch('SELECT * FROM "StudentSkillState" WHERE "studentId"=$1 ORDER BY "skillId"', learner) == before
                await conn.execute('''UPDATE "StudentSkillState" SET "lastDemonstratedAt"=now()
                    WHERE "studentId"=$1 AND "skillId"=$2''', learner, keys["due"])
            finally:
                await conn.close()
            assert {r["title"] for r in checked(await client.get(path, headers=headers(learner)))} == {"developing", "secure"}
    finally:
        await config.close_db_pool()
