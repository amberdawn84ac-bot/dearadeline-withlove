#!/usr/bin/env python3
"""Read-only, deterministic curriculum production inventory, not lesson approval.

Run: python docs/curriculum-production/tools/build_curriculum_queue.py --repo . --ref <commit>
Reads existing Git-tracked authoritative seeds from one immutable revision.
Stdlib only. No credentials, network, database, or provider calls.
"""
import argparse
import ast
from collections import Counter, defaultdict, deque
import hashlib
import json
import subprocess
from pathlib import Path

PATHS = {
    "mapping": "adeline-brain/data/seeds/oas_to_8track.json",
    "review": "adeline-brain/data/seeds/standard_progression_review.json",
    "edges": "adeline-brain/data/seeds/verified_standard_progressions.json",
    "concepts": "adeline-brain/scripts/seed_knowledge_graph.py",
}
TRACKS = {
    "APPLIED_MATHEMATICS", "CREATION_SCIENCE", "CREATIVE_ECONOMY", "DISCIPLESHIP",
    "ENGLISH_LITERATURE", "GOVERNMENT_ECONOMICS", "HEALTH_NATUROPATHY",
    "HOMESTEADING", "JUSTICE_CHANGEMAKING", "TRUTH_HISTORY",
}
ASSIGNABLE = {"VERIFIED_IDENTITY", "VERIFIED_SUBSKILL", "CONTEXTUAL"}


def read_snapshot(repo, ref):
    commit = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--verify", ref + "^{commit}"], text=True
    ).strip()
    files = {
        name: subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{path}"])
        for name, path in PATHS.items()
    }
    return commit, files


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build_inventory(commit, files):
    mappings = json.loads(files["mapping"])["mappings"]
    review = json.loads(files["review"])["standards"]
    edges = json.loads(files["edges"])["edges"]
    standards = {}
    for row in mappings:
        ident = (row.get("standard_node") or row["neo4j_node"])["properties"]["id"]
        require(ident not in standards, f"Duplicate objective: {ident}")
        require(row["track"] in TRACKS, f"Unknown track: {ident}")
        standards[ident] = row
    require(set(standards) == set(review), "Mapping/review IDs differ")
    assignable = {
        ident for ident, meta in review.items()
        if meta["terminal"] and meta["review_status"] in ASSIGNABLE
    }
    official = {ident for ident, meta in review.items() if meta["review_status"] == "VERIFIED_IDENTITY"}
    for ident in official:
        source = standards[ident].get("source_record") or {}
        require(all(source.get(k) for k in ("text", "title", "url", "page", "version", "sha256")),
                f"Missing official provenance: {ident}")
        require(source["text"] == standards[ident]["standard_text"], f"Source text mismatch: {ident}")
    # Check progression integrity without treating flexible links as mandatory.
    seen, graph = set(), defaultdict(list)
    indegree, hard, support = Counter({ident: 0 for ident in assignable}), Counter(), Counter()
    for edge in edges:
        u, v, kind = (edge[k] for k in ("from_standard_id", "to_standard_id", "relation_type"))
        require(u in assignable and v in assignable, f"Invalid endpoint: {u} -> {v}")
        require(kind in {"PREREQUISITE_FOR", "FEEDS_INTO"}, f"Unknown relation: {kind}")
        require((u, v, kind) not in seen, f"Duplicate edge: {u} -> {v}")
        seen.add((u, v, kind))
        graph[u].append(v)
        indegree[v] += 1
        (hard if kind == "PREREQUISITE_FOR" else support)[v] += 1
    forward = deque(sorted(ident for ident, degree in indegree.items() if not degree))
    visited = 0
    while forward:
        u = forward.popleft()
        visited += 1
        for v in graph[u]:
            indegree[v] -= 1
            if indegree[v] == 0:
                forward.append(v)
    require(visited == len(assignable), "Progression cycle")
    for ident, meta in review.items():
        require((meta["prerequisite_count"], meta["support_count"]) == (hard[ident], support[ident]),
                f"Progression count discrepancy: {ident}")
    # Read literal concept definitions only; never import or execute the seeder.
    tree = ast.parse(files["concepts"])
    assignments = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key in {"CONCEPTS", "PREREQUISITES", "CROSS_TRACK_LINKS"}:
                assignments[key] = ast.literal_eval(node.value)
    concepts = assignments["CONCEPTS"]
    concept_ids = {row[0] for row in concepts}
    require(len(concept_ids) == len(concepts), "Duplicate concept ID")
    require(not (concept_ids & standards.keys()), "Concept/standard ID collision")
    for key, endpoints in (("PREREQUISITES", concept_ids), ("CROSS_TRACK_LINKS", TRACKS)):
        require(all(row[0] in endpoints and row[1] in endpoints for row in assignments[key]),
                f"Unknown graph edge: {key}")
    by_track = {t: {"official_objectives": [], "verified_local_subskills": [],
                    "contextual_objectives": [], "local_concepts": [],
                    "official_nonterminal": [], "retained_nonassignable": []} for t in sorted(TRACKS)}
    disposition = {
        "VERIFIED_IDENTITY": "official_objectives",
        "VERIFIED_SUBSKILL": "verified_local_subskills",
        "CONTEXTUAL": "contextual_objectives",
    }
    for ident, row in sorted(standards.items()):
        meta = review[ident]
        category = (disposition[meta["review_status"]] if ident in assignable
                    else "official_nonterminal" if ident in official else "retained_nonassignable")
        by_track[row["track"]][category].append(ident)
    for row in sorted(concepts):
        require(row[3] in TRACKS, f"Unknown concept track: {row[0]}")
        by_track[row[3]]["local_concepts"].append(row[0])
    require(sum(len(v["local_concepts"]) for v in by_track.values()) == len(concepts),
            "Concept inventory incomplete")
    return {
        "schema_version": 1,
        "source_commit": commit,
        "source_sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
        "inventory_status": "REPOSITORY_ONLY_NOT_LIVE",
        "default_artifact_status": "NOT_EVALUATED",
        "default_review_status": "NOT_EVALUATED",
        "next_action": "AUTHOR_REPLACEMENT_OR_VERIFY_REVIEWED_REPLACEMENT",
        "nonterminal_action": "VERIFY_CHILD_COVERAGE_OR_RETAIN_IDENTITY_NOT_SEPARATE_ASSIGNMENT",
        "source_framework_coverage": "INCOMPLETE_PENDING_EXTERNAL_CROSSWALK",
        "counts": {
            "mapped_ids": len(standards), "official_identities": len(official),
            "official_terminal": len(official & assignable),
            "assignable_ids": len(assignable), "local_concepts": len(concepts),
            "planning_items": len(assignable) + len(concepts), "progression_edges": len(seen),
            "by_track": {t: {k: len(v) for k, v in cats.items()} for t, cats in by_track.items()},
        },
        "tracks": by_track,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--ref", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    commit, files = read_snapshot(args.repo, args.ref)
    result = json.dumps(build_inventory(commit, files), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
