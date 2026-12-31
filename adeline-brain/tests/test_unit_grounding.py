from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.api import unit_maps
from app.services.unit_grounding import CurriculumCandidate, query_words


def outline_nodes(count=16, sections=5):
    return unit_maps.Outline(nodes=[
        unit_maps.Node(section=f"Branch {i%sections}", title=f"Topic {i}",
            question=f"How does example {i} work?",
            understanding=f"Explain the relationship shown in example {i}.",
            independent_evidence=f"Predict and justify a new case for example {i}.",
            needs=[i] if i else [],
            curriculum_candidates=[CurriculumCandidate(id="fabricated",title="Made up",
                track="CREATION_SCIENCE",level="3",kind="standard")])
        for i in range(count)
    ])


def test_catalog_query_keywords_are_bounded_and_plain():
    assert query_words("Photosynthesis; drop TABLE!!", "CO2 & photosynthesis") == "photosynthesis | drop | table"
    assert query_words("123 & *") == ""


@pytest.mark.asyncio
async def test_general_outline_uses_substantive_coverage_and_server_candidates():
    nodes = outline_nodes()
    real = CurriculumCandidate(id="real",title="A catalog concept",track="CREATION_SCIENCE",
                               level="6-8",kind="concept")
    conn = AsyncMock()
    with (
        patch.object(unit_maps,"enforce_rate_limit",AsyncMock()),
        patch.object(unit_maps,"generate_json",AsyncMock(return_value=nodes)) as author,
        patch.object(unit_maps,"get_db_conn",AsyncMock(return_value=conn)),
        patch.object(unit_maps,"candidates_for_outline",AsyncMock(return_value=[[real]]+[[]]*15)) as catalog,
    ):
        result = await unit_maps.outline(unit_maps.MapRequest(topic="Water",level="1,6,11",track="CREATION_SCIENCE"),"child")
    assert len(result.nodes)==16
    assert len({n.section for n in result.nodes})==5
    assert result.nodes[0].mapping_status=="candidates"
    assert result.nodes[0].curriculum_candidates==[real]
    assert result.nodes[1].mapping_status=="no_match"
    assert all(c.id!="fabricated" for n in result.nodes for c in n.curriculum_candidates)
    assert author.await_args.args[2]["level"]=="1,6,11"
    assert catalog.await_args.args[2]=="CREATION_SCIENCE"


@pytest.mark.asyncio
async def test_incomplete_generic_outline_is_not_presented_as_comprehensive():
    with (
        patch.object(unit_maps,"enforce_rate_limit",AsyncMock()),
        patch.object(unit_maps,"generate_json",AsyncMock(return_value=outline_nodes(16,1))),
        patch.object(unit_maps,"ground_outline",AsyncMock()) as ground,
    ):
        with pytest.raises(HTTPException) as error:
            await unit_maps.outline(unit_maps.MapRequest(topic="Water"),"child")
    assert error.value.status_code==502
    ground.assert_not_awaited()


@pytest.mark.asyncio
async def test_catalog_outage_preserves_outline_but_drops_model_ids():
    with patch.object(unit_maps,"get_db_conn",AsyncMock(side_effect=RuntimeError("offline"))):
        result = await unit_maps.ground_outline(outline_nodes(),None)
    assert all(n.mapping_status=="unavailable" and not n.curriculum_candidates for n in result.nodes)


def test_authoring_contract_requires_complete_map_and_separate_evidence():
    from app.curriculum.classroom_authoring_contract import authoring_contract, validate_draft

    schema = authoring_contract(unit_maps.AuthoredJourney, {})
    assert schema["properties"]["nodes"]["minItems"] == 16
    assert schema["properties"]["nodes"]["maxItems"] == 32
    fields = schema["$defs"]["AuthoredNode"]
    assert {"understanding", "independent_evidence", "needs"} <= set(fields["required"])
    assert "curriculum_candidates" not in fields["properties"]

    with pytest.raises(ValueError, match="at least 16"):
        validate_draft(unit_maps.AuthoredJourney, outline_nodes(8).model_dump_json(), {})
    with pytest.raises(ValueError, match="five distinct"):
        validate_draft(unit_maps.AuthoredJourney, outline_nodes(16, 1).model_dump_json(), {})
    data = outline_nodes()
    data.nodes[0].independent_evidence = data.nodes[0].understanding
    with pytest.raises(ValueError, match="separate, substantive"):
        validate_draft(unit_maps.AuthoredJourney, data.model_dump_json(), {})
    assert len(validate_draft(unit_maps.AuthoredBranch, outline_nodes(6).model_dump_json(), {}).nodes) == 6


@pytest.mark.asyncio
async def test_short_provider_map_is_repaired_before_returning_a_journey(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.api import classrooms

    monkeypatch.setattr(classrooms, "GEMINI_API_KEY", "test")
    monkeypatch.setattr(classrooms, "OPENAI_API_KEY", "")
    monkeypatch.setattr(classrooms, "GROQ_API_KEY", "")
    monkeypatch.setattr(classrooms, "_provider_retry_at", 0)

    def response(outline):
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=outline.model_dump_json()),
            finish_reason="stop")], usage=None)

    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=[
        response(outline_nodes(8)), response(outline_nodes(18)),
    ])
    manager = MagicMock()
    manager.__aenter__ = AsyncMock(return_value=client)
    manager.__aexit__ = AsyncMock(return_value=False)

    async def ground(result, track):
        return result

    with (
        patch("openai.AsyncOpenAI", return_value=manager),
        patch.object(unit_maps, "enforce_rate_limit", AsyncMock()),
        patch.object(unit_maps, "ground_outline", side_effect=ground),
    ):
        result = await unit_maps.outline(unit_maps.MapRequest(topic="Horse care", level="8"), "student")
    assert len(result.nodes) == 18
    calls = client.chat.completions.create.await_args_list
    assert len(calls) == 2
    assert "at least 16" in calls[1].kwargs["messages"][-1]["content"]
    assert not any(node.curriculum_candidates for node in result.nodes)
