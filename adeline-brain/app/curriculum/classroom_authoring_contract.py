"""Provider response schemas and pedagogical validation, independent of route persistence."""
import json
from typing import get_args

from app.curriculum.classroom import (
    Blueprint, Scene, CLASSROOM_AUTHORING_REVISION, RUBRIC_CONTRACT_REVISION,
    TARGET_BINDING_REVISION, VISUAL_CONTRACT_REVISION, TeachingRepresentation,
)
from app.curriculum.classroom_quality import (
    validate_teaching_plan, validate_teaching_scene, portfolio_requested,
    validate_review_target_bindings, independent_evidence_scene,
)
from app.curriculum.fraction_evidence import (
    constrain_fraction_scene_schema, fraction_delivery_rules, fraction_lesson,
    validate_fraction_plan, validate_fraction_scene,
    FRACTION_CHECK_PORTFOLIO_TITLE, FRACTION_APPLY_PORTFOLIO_TITLE,
)
from app.curriculum.classroom_review import (
    QualityReview, checked_review_ids, resolve_quality_review, scene_evidence_catalog,
    validate_review_decisions, validate_repair_changes,
)


# Order is intentional: the provider must allocate the required pedagogical
# stages before authoring optional extensions. The persisted Blueprint remains
# an ordered list; existing saved plans and older providers are not migrated.
AUTHORING_SCENE_GROUPS = (
    ("opening", True, ("introduce",)),
    ("initial_attempt", False, ("independent_attempt",)),
    ("explanation", False, ("explain",)),
    ("practice", False, ("practice",)),
    ("additional_instruction", True, ("explain", "practice", "apply")),
    ("independent_check", False, ("independent_check",)),
    ("follow_up", True, ("apply", "reflect")),
)


def normalize_authoring_blueprint(content):
    data = json.loads(content)
    if not isinstance(data, dict) or not isinstance(data.get("scenes"), dict):
        return data  # Backward-compatible list form, still validated below.
    groups = data["scenes"]
    expected = {name for name, _, _ in AUTHORING_SCENE_GROUPS}
    if set(groups) != expected:
        raise ValueError("Return all seven named scene groups; optional groups may be empty arrays.")
    scenes = []
    for name, multiple, purposes in AUTHORING_SCENE_GROUPS:
        value = groups[name]
        if multiple and not isinstance(value, list):
            raise ValueError(f"Scene group {name} must be an array.")
        items = value if multiple else [value]
        for item in items:
            if not isinstance(item, dict) or item.get("purpose") not in purposes:
                raise ValueError(f"Scene group {name} needs purpose from {purposes}.")
            scenes.append(item)
    return {**data, "scenes": scenes}


def validate_draft(schema, content, context):
    from app.services.classroom_assessment import (
        Review, RubricReview, checked_findings, checked_rubric_review,
        resolve_assessment_review,
    )

    if schema is QualityReview:
        draft = resolve_quality_review(content, context["scenes"])
    elif schema in (Review, RubricReview):
        draft = resolve_assessment_review(schema, content, context["learner_work"]["text"])
    elif schema is Blueprint and context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION:
        draft = schema.model_validate(normalize_authoring_blueprint(content))
    else:
        draft = schema.model_validate_json(content)
    # Cross-document rules belong inside the repair loop too.
    if schema is Scene:
        brief = context["requested_scene"]
        if (draft.id, draft.type) != (brief["id"], brief["type"]):
            raise ValueError("Preserve the requested scene id and type exactly.")
        roles = {r["id"] for r in context["blueprint"]["roster"]}
        if any(action.role_id not in roles for action in draft.actions):
            raise ValueError("Use only role_id values from the supplied roster.")
        if context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION:
            teaching_brief = brief
            if (context.get("visual_contract") == VISUAL_CONTRACT_REVISION
                    and fraction_lesson(context) and brief.get("purpose") == "explain"):
                # Preserve the objective even if the scene brief is generic.
                teaching_brief = {**brief, "objective": f"{brief.get('objective', '')} Explain equivalent fractions."}
            validate_teaching_scene(
                draft,
                teaching_brief,
                context["previous_scenes"],
                context["supplied_resources"],
                # v5 remains strict for already-started drafts; v6 adds
                # reserved independent data without rewriting either version's saved scenes.
                strict_fraction_contract=context.get("visual_contract") in {"visual-first-v5", "visual-first-v6", VISUAL_CONTRACT_REVISION},
            )
            validate_fraction_scene(draft, context)
        if context.get("quality_repair_fields"):
            validate_repair_changes(
                context["scene_being_revised"], draft.model_dump(),
                context["quality_repair_fields"],
            )
    if schema is Blueprint and "track" in context:
        if draft.teaching_design is None:
            raise ValueError("Include an explicit teaching_design.")
        if context.get("rubric_contract") == RUBRIC_CONTRACT_REVISION and (
            draft.class_quality_rubric is None or draft.mastery_rubric is None
        ):
            raise ValueError("Include both class_quality_rubric and mastery_rubric.")
        if context["track"] not in [t.value for t in draft.integrated_tracks]:
            raise ValueError("Include the requested track in integrated_tracks.")
        if context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION:
            validate_teaching_plan(
                draft, context["runtime_capabilities"],
                require_rubrics=context.get("rubric_contract") == RUBRIC_CONTRACT_REVISION,
                require_portfolio=portfolio_requested(context),
                require_visual_plan=context.get("visual_contract") in {"visual-first-v4", "visual-first-v5", "visual-first-v6", VISUAL_CONTRACT_REVISION},
                strict_fraction_contract=context.get("visual_contract") in {"visual-first-v5", "visual-first-v6", VISUAL_CONTRACT_REVISION},
                track=context["track"],
                require_all_track_visual=context.get("visual_contract") == VISUAL_CONTRACT_REVISION,
            )
            if context.get("visual_contract") == VISUAL_CONTRACT_REVISION:
                has_image = any(source.get("image_url") for source in context.get("supplied_resources", []))
                for brief in draft.scenes:
                    if brief.visual_kind in {"image", "annotated_image"} and not has_image:
                        raise ValueError(f"{brief.id}: no supplied image; plan a supported native representation.")
                    if brief.visual_kind in {"concept_map", "annotated_image"} and independent_evidence_scene(brief.model_dump()):
                        raise ValueError(f"{brief.id}: independent evidence cannot plan a completed concept map or annotated image.")
            validate_fraction_plan(draft, context)
    if schema is Blueprint and context.get("skill_binding_contract") == TARGET_BINDING_REVISION:
        validate_review_target_bindings(draft, context.get("curriculum_targets", []))
    if schema is QualityReview:
        checked_review_ids(
            draft, {c["id"] for c in context["class_quality_rubric"]["criteria"]},
            {s["id"] for s in context["scene_briefs"]},
            scenes=context["scenes"],
        )
        validate_review_decisions(draft, context["scene_briefs"])
    elif schema is Review:
        # The evaluator still enforces actual independence before persisting.
        # Repair invented target IDs and nonverbatim quotes instead of losing
        # the entire assessment after the provider call returns.
        checked_findings(draft, context["targets"], context["learner_work"], independent=False)
    elif schema is RubricReview:
        checked_rubric_review(
            draft, context["rubric"], context["learner_work"], context["independent"]
        )
    return draft


# The saved Interaction model intentionally accepts multiple types with defaults.
# Authoring one specific mechanism must not require or advertise the others.
INTERACTION_AUTHORING_FIELDS = {
    "diagram": ("nodes", "edges"),
    "sequence": ("steps",),
    "matching": ("choices", "pairs"),
    "graph_compare": ("series_a", "series_b", "series_a_label", "series_b_label"),
    "molecule_builder": ("formula",),
    "matter_properties": ("sample",),
    "water_heating": (),
    "energy_ramp": (),
    "dc_circuit": (),
    "fraction_compare": (),
    "mass_balance": (),
    "air_volume": (),
}


def scene_delivery_rules(context):
    brief = context.get("requested_scene", {})
    mechanism = brief.get("mechanism")
    rules = (
        "\nScene delivery checklist (check before returning JSON): "
        f"id={brief.get('id')!r}, type={brief.get('type')!r}. "
        f"Use the planned activity mechanism {mechanism!r} if one is specified. "
        "For slide, quiz and pbl set simulation, sorting and interaction to null; "
        "actions.focus may be content, task or visual, never activity without a mechanism. "
        "Only pbl may have a non-null portfolio_title. "
        "For interactive populate exactly ONE of simulation, sorting or interaction; "
        "the other two must be null. Every interaction needs prediction_prompt and "
        "observation_prompt, including diagrams, sequence and matching. "
    )
    if context.get("visual_contract") == VISUAL_CONTRACT_REVISION and brief.get("visual_kind"):
        rules += (f"Deliver the exact planned visual_kind={brief['visual_kind']!r}; "
                  "do not substitute another visual representation. ")
    images = [source.get("image_url") for source in context.get("supplied_resources", [])
              if isinstance(source.get("image_url"), str) and source["image_url"].startswith("https://")]
    if images:
        rules += "An image or annotated_image must use one exact supplied image_url and cite its supplied source_id. "
    else:
        rules += "No source image is supplied. Never use type=image or annotated_image or invent an image URL; use a native concept map, table, chart, layer stack, or worked example instead. "
    rules += ("A source with evidence_scope=link_metadata supplies a link and description, not the original text. "
              "Cite only what its actual supplied metadata establishes. Do not invent exact quotations, "
              "statistics or dates; if the task needs the original, direct the learner to inspect it and "
              "provide an explicitly illustrative practice case if it cannot be opened. "
              "For each source_use distinguish inspect_source (an invitation to inspect the original; "
              "metadata_excerpt must be null) from metadata_evidence (quote an exact short substring of "
              "the supplied title or content establishing a specific claim; this is metadata, not the full source). ")
    if brief.get("purpose") == "explain":
        rules += "Include a separate worked-through example (conceptual or numerical) distinct from the main explanation and learner task. "
    independent = brief.get("purpose") in {"independent_attempt", "independent_check"} or (
        brief.get("purpose") == "apply" and (brief.get("review_targets") or brief.get("portfolio_title"))
    )
    if independent:
        rules += (
            "Supply a concrete fresh task now: all necessary data, a specific real or illustrative "
            "case, feasible materials/setup, or an accessible supplied source to inspect, plus its "
            "independent deliverable. Do not merely announce problems or representations to be provided "
            "later. Visuals must contain actual rendered inputs, not pre-matched results or the "
            "answer revealed in titles, alt text, captions, table cells, labels or annotations. "
            "A learner may inspect observations or given values and derive the conclusion independently. "
            "Do not recycle the case just demonstrated; no worked solution, coaching or peer correction "
            "before this response. "
        )
    rules += (
        "When comparing physical fractional amounts or fraction areas, explicitly establish equal-sized "
        "wholes and equal subdivisions within each whole, unless unequal whole sizes are the intended "
        "investigation; equal fraction numbers do not imply equal physical amounts from unequal wholes. "
    )
    if mechanism in INTERACTION_AUTHORING_FIELDS:
        allowed = ("kind", "prediction_prompt", "observation_prompt",
                   *INTERACTION_AUTHORING_FIELDS[mechanism])
        rules += "For this interaction provide ONLY these fields: " + ", ".join(allowed) + ". "
        rules += "Do not return unused fields from other mechanisms, even as empty arrays. "
    if mechanism == "diagram":
        rules += "Use 2–10 uniquely identified nodes and edges joining existing distinct nodes. "
    if mechanism == "sequence":
        rules += "Use 3–8 unique steps with consecutive positions starting at 1. "
    if mechanism == "graph_compare":
        rules += "Use equal finite numeric series with 2–8 values and meaningful labels. "
    if mechanism == "matching":
        rules += (
            "Matching uses 2–6 pairs and 2–6 choices INSIDE interaction. Every pair has "
            "id, prompt, match_id and reason. match_id must exactly equal an existing "
            "interaction.choices[].id, not a label, pair id, index or new id. "
            "Structural example only (replace example text with this lesson's content): "
            '{"kind":"matching","prediction_prompt":"Predict the matches and explain why.",'
            '"observation_prompt":"Explain what changed after checking.",'
            '"choices":[{"id":"c1","label":"First choice"},{"id":"c2","label":"Second choice"}],'
            '"pairs":[{"id":"p1","prompt":"First concrete prompt","match_id":"c1","reason":"Explain the first match."},'
            '{"id":"p2","prompt":"Second concrete prompt","match_id":"c2","reason":"Explain the second match."}]}.'
        )
    return rules + fraction_delivery_rules(context)


def authoring_contract(schema, context):
    """Match new-authoring instructions to the contract we actually validate.

    Saved documents still use the backward-compatible Pydantic models. JSON-mode
    providers need these same stronger instructions, not the permissive read schema.
    """
    from app.services.classroom_assessment import Review, RubricReview, learner_evidence_catalog

    contract = schema.model_json_schema()
    # Structured provider output is especially important for review decisions:
    # bind to the exact task's IDs, not a generic schema or a guessed verdict.
    if schema is QualityReview:
        ids = [c["id"] for c in context["class_quality_rubric"]["criteria"]]
        props = contract["$defs"]["QualityFinding"]["properties"]
        props["criterion_id"] = {"type": "string", "enum": ids}
        props["scene_id"] = {"type": "string", "enum": [s["id"] for s in context["scene_briefs"]]}
        props["verdict"] = {"type": "string", "enum": ["pass", "revise"]}
        # Model selects a real passage; the server stores the exact quote.
        # Avoid large enums for unusually complex classrooms; local validation
        # always rejects unknown or cross-scene references.
        refs = [entry["ref"] for entry in scene_evidence_catalog(context["scenes"])]
        if not refs:
            raise ValueError("Quality review requires visible scene evidence.")
        props.pop("scene_quote")
        props["scene_evidence_ref"] = {
            "type": "string",
            "description": "A supplied current scene_evidence_catalog reference belonging to scene_id.",
        }
        if len(refs) <= 250:
            props["scene_evidence_ref"]["enum"] = refs
        contract["properties"]["findings"].update(minItems=len(ids), maxItems=len(ids))
    elif schema in (Review, RubricReview):
        refs = [p["ref"] for p in learner_evidence_catalog(context["learner_work"]["text"])]
        reference = {
            "type": "string",
            "description": "Select an exact reference from current learner_evidence_catalog.",
        }
        if refs and len(refs) <= 250:
            reference["enum"] = refs
        name = "Finding" if schema is Review else "RubricObservation"
        props = contract["$defs"][name]["properties"]
        props.pop("evidence_quote")
        if schema is Review:
            ids = [target["id"] for target in context["targets"]]
            if ids:
                props["skill_id"] = {"type": "string", "enum": ids}
            props["learner_evidence_ref"] = reference
            contract["properties"]["findings"]["maxItems"] = min(4, len(ids)) if refs else 0
        else:
            ids = [c["id"] for c in context["rubric"]["criteria"]]
            props["criterion_id"] = {"type": "string", "enum": ids}
            props["learner_evidence_ref"] = (
                {"anyOf": [reference, {"type": "null"}]} if refs else {"type": "null"}
            )
            contract["properties"]["observations"].update(minItems=len(ids), maxItems=len(ids))
    if (
        schema is Blueprint
        and context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION
    ):
        brief = contract["$defs"]["SceneBrief"]
        binding = context.get("skill_binding_contract") == TARGET_BINDING_REVISION
        skill_ids = [target["id"] for target in context.get("curriculum_targets", [])]
        if binding:
            brief["properties"]["review_targets"] = {
                "type": "array", "items": {"type": "string", **({"enum": skill_ids} if skill_ids else {})},
                "maxItems": min(4,len(skill_ids)),
                "description": "Exact supplied curriculum IDs assessed by this scene's planned evidence. Independent_check/apply must use pbl to bind IDs; quiz or slide must leave this empty.",
            }
        brief["properties"]["evidence"] = {
            "type": "string", "minLength": 1, "maxLength": 600,
            "description": "Concrete learner output for THIS scene, including introductions, explanations and reflections; never null or just participation.",
        }
        contract["properties"]["teaching_design"] = {"$ref": "#/$defs/TeachingDesign"}
        if context.get("rubric_contract") == RUBRIC_CONTRACT_REVISION:
            for name in ("class_quality_rubric", "mastery_rubric"):
                contract["properties"][name] = {"$ref": "#/$defs/ClassRubric"}
        contract["$defs"]["SceneBrief"]["properties"]["mechanism"] = {
            "anyOf": [
                {
                    "type": "string",
                    "enum": [
                        item["id"]
                        for item in context["runtime_capabilities"]["mechanisms"]
                    ],
                },
                {"type": "null"},
            ],
        }
        # Encode the scene-level compatibility rules in the output contract,
        # not just prose. JSON-mode providers see the same explicit variants.
        from copy import deepcopy

        definitions = contract["$defs"]
        mechanisms = [item["id"] for item in context["runtime_capabilities"]["mechanisms"]]
        def scene_variant(name, types, purposes, mechanism):
            variant = deepcopy(brief)
            variant["title"] = name
            variant["properties"]["type"] = {"type": "string", "enum": types}
            variant["properties"]["purpose"] = {"type": "string", "enum": list(purposes)}
            variant["properties"]["mechanism"] = mechanism
            if context.get("visual_contract") == VISUAL_CONTRACT_REVISION:
                choices = list(get_args(TeachingRepresentation))
                if not any(source.get("image_url") for source in context.get("supplied_resources", [])):
                    choices = [kind for kind in choices if kind not in {"image", "annotated_image"}]
                if set(purposes).issubset({"independent_attempt", "independent_check"}):
                    choices = [kind for kind in choices if kind not in {"concept_map", "annotated_image"}]
                variant["properties"]["visual_kind"] = {"anyOf": [
                    {"type": "string", "enum": choices}, {"type": "null"},
                ]}
                if name in {"ExplanationSceneBrief", "ExplanationInteractiveSceneBrief"} and fraction_lesson(context):
                    # The primary explanation is quantitative. Keep supplemental
                    # maps available on other scenes; don't promise an incompatible
                    # representation in this specific math lesson.
                    if types == ["interactive"]:
                        variant["properties"]["visual_kind"] = {"type": "string", "enum": ["native_activity"]}
                        variant["properties"]["mechanism"] = {"type": "string", "enum": ["fraction_compare"]}
                    else:
                        variant["properties"]["type"] = {"type": "string", "enum": ["slide"]}
                        variant["properties"]["visual_kind"] = {"type": "string", "enum": ["fraction_area"]}
            if binding:
                targets = variant["properties"]["review_targets"]
                if not set(purposes).intersection({"independent_attempt","practice","independent_check","apply"}):
                    targets["maxItems"] = 0
            if "pbl" not in types or not set(purposes).intersection({"independent_check", "apply"}):
                variant["properties"]["portfolio_title"] = {"type": "null"}
            elif fraction_lesson(context):
                title = (FRACTION_CHECK_PORTFOLIO_TITLE if "independent_check" in purposes
                         else FRACTION_APPLY_PORTFOLIO_TITLE)
                variant["properties"]["portfolio_title"] = {"anyOf": [
                    {"type": "string", "enum": [title]}, {"type": "null"},
                ]}
            definitions[name] = variant
            return {"$ref": "#/$defs/" + name}

        # A list with anyOf items allowed the model to omit the check or put
        # explanation before the diagnostic. Require distinct objects instead.
        properties = {}
        limits = {"opening": 2, "additional_instruction": 3, "follow_up": 3}
        for name, multiple, purposes in AUTHORING_SCENE_GROUPS:
            prefix = "".join(part.title() for part in name.split("_"))
            independent = name in {"initial_attempt", "independent_check"}
            reserved = independent and fraction_lesson(context)
            regular_types = (["pbl"] if reserved else ["quiz", "pbl"]) if independent else ["slide", "quiz", "pbl"]
            regular = scene_variant(
                prefix + "SceneBrief", regular_types, purposes, {"type": "null"},
            )
            if reserved:
                fields = definitions[prefix + "SceneBrief"]["properties"]
                fields["visual_kind"] = {"type": "null"}
                fields["visual_reason"] = {"type": "null"}
            shape = regular if independent else {
                "anyOf": [
                    regular,
                    scene_variant(prefix + "InteractiveSceneBrief", ["interactive"], purposes,
                                  {"type": "string", "enum": mechanisms}),
                ],
            }
            properties[name] = (
                {"type": "array", "items": shape, "maxItems": limits[name]} if multiple else shape
            )
        contract["properties"]["scenes"] = {
            "type": "object",
            "properties": properties,
            "description": (
                "Named scene groups in teaching order. Every required stage is a substantive distinct task. "
                "Optional groups may be empty arrays. Workshop practice uses interactive or pbl; "
                "the last scene is pbl, quiz or interactive, never slide. No fixed total length. "
                "Each scene has concrete learner evidence."
            ),
        }

    if schema is Scene:
        properties = contract["properties"]
        # JSON Schema cannot express a dynamic dictionary in strict output mode.
        # These three participation bands are already required by Scene itself.
        properties["family_roles"] = {
            "type": "object",
            "properties": {
                band: {"type": "string", "minLength": 1}
                for band in ("elementary", "middle", "high_school")
            },
        }
        brief = context.get("requested_scene", {})
        if (context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION
                and independent_evidence_scene(brief)):
            properties["worked_example"] = {"type": "null"}
        if brief.get("id"):
            properties["id"] = {"type": "string", "enum": [brief["id"]]}
        if brief.get("type"):
            properties["type"] = {"type": "string", "enum": [brief["type"]]}
        if brief.get("type") in ("slide", "quiz", "pbl"):
            for field in ("simulation", "sorting", "interaction"):
                properties[field] = {"type": "null"}
            # Non-interactive scenes cannot narrate a nonexistent activity.
            contract["$defs"]["Speech"]["properties"]["focus"] = {
                "anyOf": [
                    {"type": "string", "enum": ["content", "task", "visual"]},
                    {"type": "null"},
                ],
            }
        if brief.get("type") and (
            brief["type"] != "pbl"
            or brief.get("purpose") and brief["purpose"] not in {"independent_check", "apply"}
        ):
            properties["portfolio_title"] = {"type": "null"}
        elif brief.get("portfolio_title"):
            properties["portfolio_title"] = {"type": "string", "enum": [brief["portfolio_title"]]}
        mechanism = brief.get("mechanism")
        if brief.get("type") == "interactive" and mechanism:
            catalog = context["runtime_capabilities"]["mechanisms"]
            field = next(
                item["scene_field"] for item in catalog if item["id"] == mechanism
            )
            models = {
                "simulation": "Simulation",
                "sorting": "Sorting",
                "interaction": "Interaction",
            }
            for name, model_name in models.items():
                properties[name] = (
                    {"$ref": f"#/$defs/{model_name}"}
                    if field == name
                    else {"type": "null"}
                )
            discriminator = {"simulation": "model", "interaction": "kind"}.get(field)
            if discriminator:
                contract["$defs"][models[field]]["properties"][discriminator] = {
                    "type": "string",
                    "enum": [mechanism],
                }
            if field == "interaction":
                spec = contract["$defs"]["Interaction"]
                allowed = {
                    "kind", "prediction_prompt", "observation_prompt",
                    *INTERACTION_AUTHORING_FIELDS[mechanism],
                }
                # Omitting irrelevant properties in the strict provider schema
                # prevents the model from inventing cross-mechanism data.
                # The read model restores backward-compatible empty defaults.
                spec["properties"] = {
                    key: value for key, value in spec["properties"].items()
                    if key in allowed
                }
                for name, minimum in {
                    "nodes": 2, "edges": 1, "steps": 3, "choices": 2, "pairs": 2,
                    "series_a": 2, "series_b": 2,
                }.items():
                    if name in spec["properties"]:
                        spec["properties"][name]["minItems"] = minimum
                for label in ("series_a_label", "series_b_label"):
                    if label in spec["properties"]:
                        spec["properties"][label]["minLength"] = 1
        if brief.get("type") and mechanism != "diagram":
            contract["$defs"]["Speech"]["properties"]["node_id"] = {"type": "null"}
        if brief.get("type") == "pbl":
            properties["steps"]["minItems"] = (
                2 if brief.get("purpose") in ("practice", "apply") else 1
            )
        if brief.get("type") == "quiz":
            properties["question"] = {"$ref": "#/$defs/Question"}
        elif brief.get("type"):
            properties["question"] = {"type": "null"}
        if context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION:
            from copy import deepcopy

            definitions = contract["$defs"]
            sources = context.get("supplied_resources", [])
            source_ids = sorted({source["id"] for source in sources if source.get("id")})
            image_urls = sorted({
                source["image_url"] for source in sources
                if isinstance(source.get("image_url"), str)
                and source["image_url"].startswith("https://")
                and source.get("id")
            })
            if source_ids:
                definitions["SourceUse"]["properties"]["source_id"] = {
                    "type": "string", "enum": source_ids,
                }
            else:
                properties["source_uses"]["maxItems"] = 0

            # A linked source page is not an image. Images are only authorable
            # when an actual vetted image URL was supplied with a source ID.
            original = deepcopy(definitions["VisualElement"])
            native = deepcopy(original)
            native["properties"]["type"] = {
                "type": "string",
                "enum": ["text", "shape", "line", "table", "formula", "chart", "layer_stack",
                         "number_line", "fraction_area", "process", "timeline", "concept_map"],
            }
            if independent_evidence_scene(brief):
                native["properties"]["type"]["enum"].remove("concept_map")
            native["properties"]["url"] = {"type": "null"}
            fraction_strips = (
                context.get("visual_contract") == VISUAL_CONTRACT_REVISION
                and fraction_lesson(context) and brief.get("purpose") == "explain"
                and brief.get("visual_kind") == "fraction_area"
            )
            if fraction_strips:
                native["properties"]["type"] = {"type": "string", "enum": ["fraction_area"]}
                native["properties"]["values"]["minItems"] = 2
                native["properties"]["values"]["maxItems"] = 2
                for unused in ("labels", "headers", "rows"):
                    native["properties"][unused]["maxItems"] = 0
                definitions["Visual"]["properties"]["elements"]["minItems"] = 2
            definitions["VisualElement"] = native
            if image_urls and not fraction_strips:
                image = deepcopy(original)
                image["title"] = "SourcedVisualElement"
                image["properties"]["type"] = {"type": "string", "enum": ["image"] if independent_evidence_scene(brief) else ["image", "annotated_image"]}
                image["properties"]["url"] = {"type": "string", "enum": image_urls}
                image["properties"]["alt"]["minLength"] = 1
                definitions["SourcedVisualElement"] = image
                definitions["Visual"]["properties"]["elements"]["items"] = {
                    "anyOf": [
                        {"$ref": "#/$defs/VisualElement"},
                        {"$ref": "#/$defs/SourcedVisualElement"},
                    ],
                }
            if brief.get("visual_kind") in {
                "image", "chart", "table", "layer_stack", "number_line", "fraction_area", "process", "timeline", "concept_map", "annotated_image"
            }:
                properties["visual"] = {"$ref": "#/$defs/Visual"}
            if brief.get("purpose") == "explain":
                # Explicit worked examples prevent thin exposition and provide
                # an accessible option even when a supplied image cannot load.
                properties["worked_example"] = {
                    "type": "string", "minLength": 20, "maxLength": 1500,
                    "description": "A distinct worked-through conceptual or numerical example; not a repetition of content or the learner task.",
                }

        roster = context.get("blueprint", {}).get("roster", [])
        if roster:
            contract["$defs"]["Speech"]["properties"]["role_id"] = {
                "type": "string",
                "enum": [role["id"] for role in roster],
            }

        constrain_fraction_scene_schema(contract, context)

    def strict(node):
        if isinstance(node, list):
            return [strict(item) for item in node]
        if not isinstance(node, dict):
            return node
        result = {key: strict(value) for key, value in node.items() if key != "default"}
        if result.get("type") == "object":
            result["additionalProperties"] = False
            result["required"] = list(result.get("properties", {}))
        return result

    return strict(contract)


def authoring_response_format(provider, schema, context):
    from app.services.classroom_assessment import Review, RubricReview

    strict_authoring = schema in (Scene, Blueprint) and (
        provider == "openai" or (
            provider == "gemini"
            and context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION
        )
    )
    strict_review = provider == "openai" and schema in (QualityReview, Review, RubricReview)
    if not (strict_authoring or strict_review):
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema.__name__,
            "strict": True,
            "schema": authoring_contract(schema, context),
        },
    }


