"""Mounted arbitrary-topic journey regression (no paid provider calls)."""
import os
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app import config
from app.main import app as production_app
from tests.test_family_journey import checked, disposable_redis, token

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_FAMILY_JOURNEY") != "1",
    reason="Requires the disposable Postgres and Redis CI services",
)


@pytest.mark.asyncio
async def test_student_chosen_water_journey_survives_sessions_without_implied_credit(monkeypatch):
    """Non-reference topic: real route storage and readiness, bounded author/catalog fixtures."""
    from app.api import unit_maps as units
    from app.services.unit_grounding import CurriculumCandidate

    redis = disposable_redis()
    # Ensure this pytest event loop owns the temporary connection pool.
    monkeypatch.setattr(config, "_db_pool", None)
    monkeypatch.setattr(config, "_db_pool_lock", None)
    monkeypatch.setattr(units, "_ready", False)
    monkeypatch.setattr(units, "enforce_rate_limit", AsyncMock())
    learner, outsider, skill = (str(uuid4()) for _ in range(3))
    # A whole topic, rather than one isolated lesson or the seeded Energy route.
    # The provider is deterministic; each proposed prerequisite is only a
    # teaching-order suggestion, not a verified academic requirement.
    rows = [
        ("Properties", "States of water", "What changes when water freezes?", [],
         "Explain the distinct properties of solid, liquid and gaseous water.", "Classify three new examples and explain their state."),
        ("Properties", "Evaporation", "Why does a puddle disappear?", [1],
         "Explain that liquid water can change to water vapor without boiling.", "Predict which of two new puddles dries faster and why."),
        ("Properties", "Condensation", "Where do droplets on a cold glass come from?", [1, 2],
         "Explain how cooling water vapor can turn it into liquid.", "Explain an unfamiliar fogged mirror using a diagram."),
        ("Water on Earth", "The water cycle", "How can water return from clouds to streams?", [2, 3],
         "Trace evaporation, condensation, precipitation and collection.", "Trace a drop through a new landscape and label phase changes."),
        ("Water on Earth", "Watersheds", "Where does rain falling on a hillside go?", [4],
         "Explain how terrain directs surface water into drainage basins.", "Mark a watershed boundary on a new contour map."),
        ("Water on Earth", "Groundwater", "Where can rain go below the surface?", [5],
         "Explain that water can occupy openings in soil and permeable rock.", "Predict which new rock sample transmits water more easily."),
        ("Soil and plants", "Water infiltration field kit", "Which soil allows water through fastest?", [6],
         "Compare how soil properties affect infiltration rates.", "Measure infiltration in two unfamiliar soil samples and justify the comparison."),
        ("Soil and plants", "Plant water transport", "How does water reach leaves?", [7],
         "Explain how roots and vascular tissues move water through a plant.", "Draw and explain water transport in a new plant specimen."),
        ("Soil and plants", "Runoff and erosion", "What happens when rain hits bare soil?", [5, 7],
         "Explain how runoff can carry loose soil downhill.", "Predict erosion from two new ground cover designs and justify the prediction."),
        ("Measurement", "Volume", "How much water does a container hold?", [],
         "Compare liquid volumes in standard units.", "Calculate and compare the capacities of new containers."),
        ("Measurement", "Rain gauges", "How much rain fell during a storm?", [10],
         "Explain why a calibrated gauge measures rainfall depth.", "Read two new gauges and compare their observed rainfall."),
        ("Measurement", "Flow rate", "How quickly does water leave a bucket?", [10],
         "Calculate water volume transferred per unit of time.", "Use new measured volumes and times to calculate rates."),
        ("Stewardship", "Water use", "Where does household water go each day?", [10, 12],
         "Distinguish direct water uses and quantify conservation choices.", "Compare projected water savings from two new household plans."),
        ("Stewardship", "Water quality observations", "What can visible water changes tell us?", [5, 9],
         "Distinguish observable properties from proof of safe drinking water.", "Evaluate two new observations and identify safety claims they cannot establish."),
        ("Stewardship", "Riparian buffers", "How can streambank plants influence runoff?", [9],
         "Explain how vegetation can reduce erosion and slow surface runoff.", "Compare new streambank designs and explain how plants might affect sediment."),
        ("Projects", "Rain collection model", "How much rain could a model roof collect?", [11, 12],
         "Relate rainfall depth, collection area and collected volume.", "Estimate collection volume from a new roof model and rainfall measurement."),
        ("Projects", "Irrigation comparison", "Which design delivers water where plants need it?", [7, 13],
         "Compare irrigation designs using soil and consumption constraints.", "Evaluate two unfamiliar irrigation designs against given constraints."),
        ("Projects", "Design a rain garden", "How might a garden reduce stormwater runoff?", [7, 9, 11, 15],
         "Explain how a garden design can change runoff and infiltration.", "Sketch a new site design and justify its drainage and infiltration features."),
    ]
    authored = units.AuthoredJourney(nodes=[units.AuthoredNode(
        section=section, title=title, question=question, needs=needs,
        understanding=understanding, independent_evidence=evidence,
    ) for section, title, question, needs, understanding, evidence in rows])
    real = CurriculumCandidate(id=skill, title="Water infiltration field kit", track="CREATION_SCIENCE",
                               level="6-8", kind="concept")
    # Simulate one relevant candidate and 17 honest no-match results from lookup.
    # The candidate ID is actually present in disposable Postgres; it is not an
    # authored ID. Keep lookup deterministic despite the larger catalog's contents.
    candidate_groups = [[] for _ in rows]
    candidate_groups[6] = [real]
    lookup = AsyncMock(return_value=candidate_groups)
    monkeypatch.setattr(units, "candidates_for_outline", lookup)
    monkeypatch.setattr(units, "candidates", AsyncMock(return_value=[{
        "id": skill, "title": real.title, "track": real.track,
    }]))
    proof = "Sketch a new site design and justify its drainage and infiltration features."
    # Both attempted matches must fail closed: a known but low-confidence skill
    # and an invented skill with an otherwise valid quote and high confidence.
    matches = units.Matches(matches=[
        units.Alignment(skill=skill, proof_quote=proof, confidence=0.4,
                        rationale="The proposed task might touch the suggested skill."),
        units.Alignment(skill="invented-water-skill", proof_quote=proof, confidence=0.99,
                        rationale="This fabricated identifier is outside the supplied catalog."),
    ])
    author = AsyncMock(side_effect=[authored, matches])
    monkeypatch.setattr(units, "generate_json", author)
    root, path = "/brain/unit-maps", "/brain/unit-maps/new-" + learner
    try:
        conn = await config.get_db_conn()
        try:
            for uid in (learner, outsider):
                await conn.execute('INSERT INTO "User"(id,name,email,role,"coppaVerified") VALUES ($1,$1,$2,$3,TRUE)',
                                   uid, uid+"@example.org", "STUDENT")
            await conn.execute('INSERT INTO "CurriculumConcept"(id,title,description,track,difficulty) '
                               "VALUES ($1,'Water infiltration field kit','Compare infiltration rates','CREATION_SCIENCE','EMERGING')", skill)
        finally:
            await conn.close()
        student_headers = {"Authorization": "Bearer " + token(learner)}
        subject = {"topic": "Water", "level": "6", "track": "CREATION_SCIENCE"}
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers=student_headers) as first:
            before = checked(await first.get(root + "/adaptive/progress"))
            nodes = checked(await first.post(root + "/outline", json=subject))["nodes"]
            assert len(nodes) == 18 and len({n["section"] for n in nodes}) == 6
            assert nodes[6]["mapping_status"] == "candidates"
            assert [c["id"] for c in nodes[6]["curriculum_candidates"]] == [skill]
            assert all(n["mapping_status"] == "no_match" and not n["curriculum_candidates"]
                       for i, n in enumerate(nodes) if i != 6)
            assert author.await_args.args[1] is units.AuthoredJourney
            assert author.await_args.args[2]["topic"] == "Water"
            lookup.assert_awaited_once()

            # Select just two investigations and keep every unselected branch
            # available. Convert the proposed one-based dependencies into stable keys.
            chosen = {12, 18}
            parts = [dict(n, key=f"water-{i}", selected=i in chosen,
                          needs_keys=[f"water-{j}" for j in n["needs"]])
                     for i, n in enumerate(nodes, 1)]
            assert checked(await first.put(path, json={"request": subject, "revision": 0,
                "parts": parts, "depth": "One week", "options": [], "journey": True,
                "journey_started": True, "foundations": True}))["revision"] == 1
            assert checked(await first.get(root + "/adaptive/progress")) == before

        # New authenticated session on another device; no reliance on local UI state.
        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers={"Authorization": "Bearer " + token(learner)}) as second:
            saved = checked(await second.get(path))
            assert saved["request"]["topic"] == "Water" and saved["journey_started"]
            assert len(saved["parts"]) == 18
            assert {p["key"] for p in saved["parts"] if p["selected"]} == {"water-12", "water-18"}
            assert saved["parts"][17]["needs_keys"] == ["water-7", "water-9", "water-11", "water-15"]
            assert all(not p["complete"] and not p["lesson"] and p["adaptation"] is None for p in saved["parts"])
            assert checked(await second.get(root))[0]["item"] == "new-" + learner

            # A relevant catalog candidate is not yet verified alignment; simply
            # opening readiness must not invent a target or create mastery state.
            packet = checked(await second.get(path + "/readiness/water-7"))
            assert packet["targets"] == [] and packet["foundations"] == []
            lane = units.Lane(grade="6", check="Where does runoff go?",
                              teach="Show how porous soil and planted ground can slow runoff from a model roof.",
                              task="Draw a rain garden for a previously unseen yard.",
                              hint="Consider soil, slopes and drainage together.", proof=proof)
            adapted = checked(await second.post(root + "/adaptive/plan", json={
                "lane": lane.model_dump(), "title": saved["parts"][17]["title"],
                "question": saved["parts"][17]["question"],
            }))
            assert adapted["targets"] == [] and adapted["labels"] == []
            assert adapted["primary_track"] is None
            saved["parts"][17]["adaptation"] = adapted
            assert checked(await second.put(path, json=saved))["revision"] == 2
            recovered = checked(await second.get(path))
            assert recovered["parts"][17]["adaptation"]["targets"] == []
            assert (await second.put(path, json=saved)).status_code == 409
            assert checked(await second.get(path + "/readiness/water-18"))["targets"] == []
            assert checked(await second.get(root + "/adaptive/progress")) == before
            assert before["credits"] == 0 and before["skills"] == []

        async with AsyncClient(transport=ASGITransport(app=production_app), base_url="http://test",
                               headers={"Authorization": "Bearer " + token(outsider)}) as other:
            assert checked(await other.get(path)) is None
            assert (await other.get(path + "/readiness/water-18")).status_code == 404
            assert (await other.put(path, json=recovered)).status_code == 409
        assert author.await_count == 2  # no other provider calls during recovery/readiness
        conn = await config.get_db_conn()
        try:
            assert await conn.fetchval('SELECT COUNT(*) FROM "EvidenceAttempt" WHERE "studentId"=$1', learner) == 0
            assert await conn.fetchval('SELECT COUNT(*) FROM "StudentSkillState" WHERE "studentId"=$1', learner) == 0
        finally:
            await conn.close()
    finally:
        await config.close_db_pool()
        await redis.aclose()


