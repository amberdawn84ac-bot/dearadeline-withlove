import pytest

from app.connections import redis_client as redis_client_module
from app.curriculum.family_style import CANONICAL_FORMAT_VERSION
from app.services.resource_router import (
    ResourceQuery,
    ResourceRouter,
    _curated,
    _curated_archive_evidence,
    _nasa,
    _youtube_resources,
    resource_block_for_lesson,
    resource_block_from_packet,
)


class DummyClient:
    pass


@pytest.mark.asyncio
async def test_makecode_is_a_game_builder_with_portfolio_evidence():
    results = await _curated(ResourceQuery(
        topic="build a conservation of energy arcade game",
        track="CREATION_SCIENCE",
        resource_types=("GAME_BUILDER",),
    ), DummyClient())
    makecode = next(item for item in results if item.id == "makecode:arcade")
    assert makecode.resource_type == "GAME_BUILDER"
    assert makecode.game_mode == "BUILD"
    assert "playable project" in makecode.portfolio_output.lower()


@pytest.mark.asyncio
async def test_commercial_context_forces_phet_to_link():
    results = await _curated(ResourceQuery(
        topic="conservation of energy physics",
        track="CREATION_SCIENCE",
        commercial_context=True,
    ), DummyClient())
    phet = next(item for item in results if item.id == "phet:search")
    assert phet.use_mode == "LINK"
    assert phet.license == "CC BY-NC 4.0"


@pytest.mark.asyncio
async def test_provider_failure_does_not_break_router(monkeypatch):
    async def broken(*_args, **_kwargs):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr("app.services.resource_router._loc", broken)
    packet = await ResourceRouter().search(ResourceQuery(
        topic="build a game",
        track="CREATIVE_ECONOMY",
        resource_types=("GAME_BUILDER",),
    ))
    assert any(item["id"] == "makecode:arcade" for item in packet["resources"])
    assert "loc" in packet["provider_failures"]


@pytest.mark.asyncio
async def test_lesson_resource_block_is_live_not_canonical_content(monkeypatch):
    async def fake_search(_query):
        return {"resources": [{"id": "makecode:arcade"}], "rules": ["unknown means link"]}

    monkeypatch.setattr("app.services.resource_router.resource_router.search", fake_search)
    block = await resource_block_for_lesson("energy", "CREATION_SCIENCE", "8")
    assert block["block_type"] == "RESOURCE_COLLECTION"
    assert block["canonical_format_version"] == CANONICAL_FORMAT_VERSION
    assert block["experience_stage"] == "RESOURCE"
    assert block["metadata"]["resources"][0]["id"] == "makecode:arcade"


def test_math_resource_block_requires_fresh_demonstration_after_play():
    block = resource_block_from_packet({
        "track": "APPLIED_MATHEMATICS",
        "resources": [{"id": "mathigon-polypad", "resource_type": "MANIPULATIVE"}],
        "rules": ["Playing is practice, not mastery."],
    })

    assert block["title"] == "Play with the idea, then prove it"
    assert "fresh case" in block["content"]
    assert block["metadata"]["requires_evidence"] is True
    assert block["metadata"]["exact_target_required"] is True


def test_science_youtube_is_restricted_to_approved_channels():
    videos = _youtube_resources(ResourceQuery(topic="chemical reactions", track="CREATION_SCIENCE"))
    providers = {video.provider for video in videos}
    assert providers == {"Science Buddies", "The Royal Institution", "HHMI BioInteractive"}
    assert all(video.license == "YOUTUBE_LINK_OR_OFFICIAL_EMBED" for video in videos)


def test_history_youtube_requires_evidence_checking():
    videos = _youtube_resources(ResourceQuery(topic="Great Depression", track="TRUTH_HISTORY"))
    assert {video.provider for video in videos} >= {"Voices of the Past", "U.S. National Archives"}
    assert all("verify" in video.mastery_prompt.lower() for video in videos)


@pytest.mark.asyncio
async def test_curated_science_sources_include_models_experiments_and_real_data():
    results = await _curated(ResourceQuery(topic="diffusion", track="CREATION_SCIENCE"), DummyClient())
    ids = {item.id for item in results}
    assert {"concord:models", "science-buddies:projects", "hhmi:biointeractive", "bhl:search"} <= ids


@pytest.mark.asyncio
async def test_math_resources_are_part_of_the_broader_router_not_a_four_site_whitelist():
    results = await _curated(ResourceQuery(
        topic="ratios percentages and package claims",
        track="APPLIED_MATHEMATICS",
        grade_level="7",
    ), DummyClient())
    ids = {item.id for item in results}

    assert {"mathigon:polypad", "nrich:investigations"} <= ids
    assert {"makecode:arcade", "khan:practice", "concord:models"} <= ids


@pytest.mark.asyncio
async def test_curated_history_sources_include_docsteach_and_dpla():
    results = await _curated(ResourceQuery(topic="Great Depression", track="TRUTH_HISTORY"), DummyClient())
    ids = {item.id for item in results}
    assert {"docsteach:primary", "dpla:search"} <= ids


def test_robber_baron_evidence_pack_uses_item_pages_and_claim_boundaries():
    results = _curated_archive_evidence(ResourceQuery(
        topic="railroads monopoly Standard Oil",
        track="TRUTH_HISTORY",
        resource_types=("PRIMARY_SOURCE",),
    ))

    assert {item.id for item in results} == {
        "archives:pacific-railway-act-1862",
        "archives:interstate-commerce-act-1887",
        "loc:2001695241",
        "loc:2007675471",
    }
    assert all(item.availability == "VERIFIED_ARCHIVE_ITEM" for item in results)
    assert all(item.source_item_id and item.holding_institution for item in results)
    assert all("search?" not in item.source_url for item in results)
    assert all(item.evidence_scope for item in results)


def test_poison_squad_evidence_pack_supplies_verified_item_pages():
    # Matches the seed's archive_query, the full investigation title, and the
    # short queue name — all three must resolve to verified primary sources so
    # TRUTH_HISTORY authoring's item-level-source gate can pass.
    for topic in (
        "Harvey Wiley Poison Squad Bureau of Chemistry formaldehyde milk Pure Food and Drug Act 1906",
        "The Poison Squad: Formaldehyde Milk and the Fight for Food Safety",
        "Poison Squad",
    ):
        results = _curated_archive_evidence(ResourceQuery(
            topic=topic, track="TRUTH_HISTORY", resource_types=("PRIMARY_SOURCE",),
        ))
        assert {item.id for item in results} == {
            "archives:pure-food-and-drug-act-1906",
            "archives:meat-inspection-act-1906",
        }, topic
        assert all(item.availability == "VERIFIED_ARCHIVE_ITEM" for item in results)
        assert all(item.resource_type == "PRIMARY_SOURCE" for item in results)
        assert all(item.source_url.startswith("https://www.archives.gov/") for item in results)
        assert all(item.evidence_scope and item.holding_institution for item in results)


class _RecordingRedis:
    def __init__(self):
        self.set_calls: list[dict] = []

    async def get(self, *_args, **_kwargs):
        return None

    async def set(self, key, value, *, ex=None):
        self.set_calls.append({"key": key, "ex": ex})


@pytest.mark.asyncio
async def test_healthy_primary_source_packet_keeps_the_full_hour_ttl(monkeypatch):
    fake = _RecordingRedis()
    monkeypatch.setattr(redis_client_module, "redis_client", fake)

    await ResourceRouter().search(ResourceQuery(
        topic="Harvey Wiley Poison Squad Pure Food and Drug Act 1906",
        track="TRUTH_HISTORY",
        resource_types=("PRIMARY_SOURCE",),
        interactive_preferred=False,
        limit=8,
    ))

    assert fake.set_calls and fake.set_calls[-1]["ex"] == 3600
    assert fake.set_calls[-1]["key"].startswith("resource-router:v9:")


@pytest.mark.asyncio
async def test_primary_source_query_with_nothing_verified_gets_a_short_ttl(monkeypatch):
    fake = _RecordingRedis()
    monkeypatch.setattr(redis_client_module, "redis_client", fake)

    async def empty(*_args, **_kwargs):
        return []

    for provider in ("_loc", "_smithsonian", "_nasa", "_inaturalist", "_curated"):
        monkeypatch.setattr(f"app.services.resource_router.{provider}", empty)

    # An unmatched history topic: no live items, no hardcoded archive pack.
    await ResourceRouter().search(ResourceQuery(
        topic="a history topic with no verified coverage anywhere",
        track="TRUTH_HISTORY",
        resource_types=("PRIMARY_SOURCE",),
        interactive_preferred=False,
        limit=8,
    ))

    assert fake.set_calls and fake.set_calls[-1]["ex"] == 120


def test_archive_evidence_pack_does_not_leak_into_unrelated_history():
    assert _curated_archive_evidence(ResourceQuery(
        topic="The Boston Tea Party",
        track="TRUTH_HISTORY",
    )) == []
    assert _curated_archive_evidence(ResourceQuery(
        topic="Poison Squad",
        track="CREATION_SCIENCE",
    )) == []


@pytest.mark.asyncio
async def test_router_keeps_verified_archive_items_when_live_loc_api_fails(monkeypatch):
    async def broken(*_args, **_kwargs):
        raise RuntimeError("provider unavailable")

    async def empty(*_args, **_kwargs):
        return []

    monkeypatch.setattr("app.services.resource_router._loc", broken)
    for provider in ("_smithsonian", "_nasa", "_inaturalist", "_curated"):
        monkeypatch.setattr(f"app.services.resource_router.{provider}", empty)

    packet = await ResourceRouter().search(ResourceQuery(
        topic="railroads monopoly Standard Oil",
        track="TRUTH_HISTORY",
        resource_types=("PRIMARY_SOURCE",),
        interactive_preferred=False,
        limit=8,
    ))

    assert packet["provider_failures"] == ["loc"]
    archive = [item for item in packet["resources"] if item["availability"] == "VERIFIED_ARCHIVE_ITEM"]
    assert len(archive) == 4
    assert any(item["resource_type"] == "VIDEO" for item in packet["resources"])


@pytest.mark.asyncio
async def test_verified_items_outrank_archive_search_pages(monkeypatch):
    async def empty(*_args, **_kwargs):
        return []

    for provider in ("_loc", "_smithsonian", "_nasa", "_inaturalist"):
        monkeypatch.setattr(f"app.services.resource_router.{provider}", empty)

    packet = await ResourceRouter().search(ResourceQuery(
        topic="railroads monopoly Standard Oil corporate power",
        track="TRUTH_HISTORY",
        resource_types=("PRIMARY_SOURCE",),
        interactive_preferred=False,
        limit=8,
    ))

    assert [
        item["availability"] for item in packet["resources"][:4]
    ] == ["VERIFIED_ARCHIVE_ITEM"] * 4


def test_youtube_videos_are_available_for_science_and_homestead():
    science = _youtube_resources(ResourceQuery(topic="yeast fermentation", track="CREATION_SCIENCE"))
    homestead = _youtube_resources(ResourceQuery(topic="sourdough starter", track="HOMESTEADING"))
    assert science and homestead
    assert all(item.resource_type == "VIDEO" for item in science)


def test_nasa_searches_homestead_science_topics():
    import inspect
    assert "HOMESTEADING" in inspect.getsource(_nasa)


@pytest.mark.asyncio
async def test_router_does_not_duplicate_youtube_when_curated_already_includes_them(monkeypatch):
    async def empty(*_args, **_kwargs):
        return []

    for provider in ("_loc", "_smithsonian", "_nasa", "_inaturalist"):
        monkeypatch.setattr(f"app.services.resource_router.{provider}", empty)

    packet = await ResourceRouter().search(ResourceQuery(
        topic="yeast fermentation",
        track="CREATION_SCIENCE",
        limit=12,
    ))
    ids = [item["id"] for item in packet["resources"]]
    assert len(ids) == len(set(ids))
    assert any(item["resource_type"] == "VIDEO" for item in packet["resources"])


@pytest.mark.parametrize("topic,pack", [
    ("dakota war", "dakota"),
    ("trail of tears", "cherokee"),
    ("osage reign of terror", "osage"),
    ("tulsa race massacre", "tulsa"),
    ("sand creek massacre", "sand_creek"),
    ("indigenous boarding schools", "boarding_schools"),
    ("japanese american internment", "japanese_american"),
    ("blair mountain", "blair_mountain"),
    ("tuskegee syphilis", "tuskegee"),
    ("forced sterilization", "sterilization"),
    ("wilmington coup", "wilmington"),
    ("indian citizenship act", "citizenship"),
])
def test_history_catalog_matches_reviewed_topic_packs(topic, pack):
    from app.services.resource_router import _history_packs
    assert _history_packs(ResourceQuery(topic=topic, track="TRUTH_HISTORY")) == [pack]
    assert _history_packs(ResourceQuery(topic=topic, track="CREATION_SCIENCE")) == []


def test_history_catalog_normalizes_dakota_38_plus_2_and_does_not_overmatch():
    from app.services.resource_router import _history_packs
    assert _history_packs(ResourceQuery(topic="Dakota 38+2", track="JUSTICE_CHANGEMAKING")) == ["dakota"]
    assert _history_packs(ResourceQuery(topic="The Boston Tea Party", track="TRUTH_HISTORY")) == []


@pytest.mark.asyncio
async def test_history_catalog_loads_persisted_resources_and_preserves_provenance(monkeypatch):
    import json
    from app.services.resource_router import _history_catalog
    record = {"id":"history:treaty-traverse-des-sioux-1851","title":"Treaty with the Sisseton and Wahpeton Dakota (Traverse des Sioux, 1851)","provider":"Oklahoma State University — Treaties explorer","resource_type":"PRIMARY_SOURCE","source_url":"https://treaties.okstate.edu/treaties/treaty-with-the-sioux-sisseton-and-wahpeton-bands-1851-0588","description":"Ratified treaty text concerning land cession and obligations.","creator_or_issuer":"United States and Sisseton and Wahpeton Dakota signatories","source_date":"1851-07-23","holding_institution":"Oklahoma State University — Treaties explorer","source_identifier":"10 Stat. 949; NAI 176216231","source_item_id":"treaty-traverse-des-sioux-1851","evidence_scope":"Shows written treaty terms, not whether compensation or obligations were fulfilled or how consent was obtained.","availability":"VERIFIED_ARCHIVE_ITEM","verified_at":"2026-12-26","license":"PUBLIC_DOMAIN_US_GOVERNMENT","commercial_use":"CHECK_ITEM","use_mode":"LINK","age_range":"All ages with guidance; younger learners can compare promises and obligations.","skills_practiced":["source analysis","corroboration","claim boundaries"],"discovery_prompt":"Make a two-column list of the parties’ obligations and questions about fulfillment.","mastery_prompt":"Explain what this record establishes, whose perspective is represented, and what should be corroborated independently.","portfolio_output":"Save a cited claim-and-evidence card with the record identifier, date, evidence, and limitations."}
    class Conn:
        closed = False
        async def fetch(self, sql, packs):
            assert '"HistorySourceCatalog"' in sql
            assert packs == ["dakota"]
            return [{"resource": json.dumps(record)}]
        async def close(self):
            self.closed = True
    conn = Conn()
    async def get_conn():
        return conn
    monkeypatch.setattr("app.config.get_db_conn", get_conn)
    results = await _history_catalog(ResourceQuery(topic="Dakota 38+2", track="TRUTH_HISTORY"), DummyClient())
    assert conn.closed
    assert len(results) == 1
    assert results[0].availability == "VERIFIED_ARCHIVE_ITEM"
    assert results[0].use_mode == "LINK"
    assert results[0].evidence_scope and results[0].source_identifier
    assert results[0].creator_or_issuer and results[0].source_date


@pytest.mark.asyncio
async def test_history_catalog_failure_is_isolated_and_not_cached_for_an_hour(monkeypatch):
    fake = _RecordingRedis()
    monkeypatch.setattr(redis_client_module, "redis_client", fake)
    async def broken(*_args, **_kwargs):
        raise RuntimeError("catalog unavailable")
    async def empty(*_args, **_kwargs):
        return []
    for provider in ("_loc", "_smithsonian", "_nasa", "_inaturalist", "_curated"):
        monkeypatch.setattr(f"app.services.resource_router.{provider}", empty)
    monkeypatch.setattr("app.services.resource_router._history_catalog", broken)
    packet = await ResourceRouter().search(ResourceQuery(topic="Dakota 38+2", track="TRUTH_HISTORY", resource_types=("PRIMARY_SOURCE",)))
    assert "history_catalog" in packet["provider_failures"]
    assert fake.set_calls[-1]["ex"] == 120
