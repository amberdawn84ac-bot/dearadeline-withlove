"""Isolated reviewed-source packet for instructional acceptance, not a content cache."""
import json
from pathlib import Path


def cherokee_records():
    """Reviewed records snapshotted verbatim from the 20261230 catalog migration."""
    path = Path(__file__).resolve().parent / "fixtures" / "cherokee_source_acceptance.json"
    return json.loads(path.read_text(encoding="utf-8"))


def cherokee_source_context():
    """Project the packet exactly as the runtime does; no live database or fetch."""
    from app.curriculum.scene_materials import available_sources

    return list(available_sources(cherokee_records(), include_catalog=False).values())


def require_participant_inspection(scene, sources):
    """Acceptance assertion: supplied reviewed records of both perspectives must be inspected."""
    from app.curriculum.truth_policy import participant_comparison

    supplied_ids = {source["id"] for source in sources}
    if any(use.source_id not in supplied_ids for use in scene.source_uses):
        raise ValueError("Source comparison references an unsupplied record.")
    reviewed_ids = {
        source["id"] for source in sources
        if source.get("resource_type") == "PRIMARY_SOURCE"
        and source.get("availability") == "VERIFIED_ARCHIVE_ITEM"
        and source.get("source_claim_boundary")
        and source.get("evidence_scope") == "link_metadata"
    }
    inspected = {
        use.source_id for use in scene.source_uses
        if use.evidence_purpose == "inspect_source" and use.source_id in reviewed_ids
    }
    if not participant_comparison(inspected):
        raise ValueError("Practice must inspect supplied Cherokee and other participant records; metadata citations alone do not qualify.")
    return sorted(inspected)
