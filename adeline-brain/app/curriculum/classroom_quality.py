"""Checks for new authoring. Older saved classrooms retain their original contract."""

import re

from app.curriculum.classroom import Blueprint, Scene

VISUAL_KINDS = {"image", "chart", "table", "layer_stack", "number_line", "fraction_area", "process", "timeline"}
VISUAL_MODELS = {"proportional", "rectangle_area", "mixture_fraction", "water_heating",
                 "energy_ramp", "dc_circuit", "fraction_compare", "mass_balance", "diagram", "molecule_builder", "air_volume", "graph_compare", "matter_properties"}


def normalized(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def portfolio_requested(context: dict) -> bool:
    """Recognize explicit artifact requests, not topics mentioning a portfolio."""
    if context.get("portfolio_required"):
        return True
    need = str(context.get("learning_need") or "")
    if re.search(r"\b(?:no|without|not|don't|do not)\s+(?:a\s+)?(?:save\s+(?:a\s+)?)?portfolio\b", need, re.I):
        return False
    return bool(re.search(
        r"\b(?:save[sd]?|write|submit|create|produce|record)\b[^.!?\n]{0,50}\bportfolio\b", need, re.I,
    ))


def validate_teaching_plan(blueprint: Blueprint, capabilities: dict, *, require_rubrics=False,
                           require_portfolio=False, require_visual_plan=False, track=None) -> None:
    if blueprint.teaching_design is None:
        raise ValueError("Give the lesson an explicit teaching design.")
    if require_rubrics and (
        blueprint.class_quality_rubric is None or blueprint.mastery_rubric is None
    ):
        raise ValueError("Generate both class-quality and student-mastery rubrics before scenes.")
    mechanisms = {item["id"] for item in capabilities["mechanisms"]}
    errors = []
    if require_portfolio and not any(brief.portfolio_title for brief in blueprint.scenes):
        errors.append(
            "The request explicitly requires a portfolio artifact: plan a non-null portfolio_title "
            "on a substantive pbl independent_check or apply scene, and name its deliverable in evidence."
        )
    for brief in blueprint.scenes:
        if not brief.evidence or not brief.evidence.strip():
            errors.append(
                f"{brief.id}.evidence: name the actual learner work that will show progress."
            )
        if brief.type == "interactive" and brief.mechanism not in mechanisms:
            errors.append(f"{brief.id}: select one installed activity mechanism.")
        if brief.type != "interactive" and brief.mechanism is not None:
            errors.append(f"{brief.id}: only interactive scenes use a mechanism.")
    purposes = [brief.purpose for brief in blueprint.scenes]
    initial, final = (
        purposes.index("independent_attempt"),
        purposes.index("independent_check"),
    )
    instruction = blueprint.scenes[initial + 1 : final]
    if not any(brief.purpose == "explain" for brief in instruction):
        errors.append(
            "Explain the core idea after the initial attempt and before the final check."
        )
    if not any(brief.purpose in {"practice", "apply"} for brief in instruction):
        errors.append(
            "Give learners a chance to use the idea before checking it independently."
        )
    if blueprint.teaching_design.approach == "workshop" and not any(
        brief.type in {"interactive", "pbl"} and brief.purpose in {"practice", "apply"}
        for brief in instruction
    ):
        errors.append(
            "A workshop needs an interactive investigation or a hands-on project before the check."
        )
    if require_visual_plan:
        explanations = [brief for brief in instruction if brief.purpose == "explain"]
        for brief in explanations:
            if not brief.visual_kind or len(normalized(brief.visual_reason or "")) < 15:
                errors.append(f"{brief.id}: choose a teaching representation and name the concept it makes visible.")
            if brief.visual_kind == "native_activity" and (
                brief.type != "interactive" or brief.mechanism not in VISUAL_MODELS
            ):
                errors.append(f"{brief.id}: native_activity requires a supported visual model or diagram.")
        if track in {"APPLIED_MATHEMATICS", "CREATION_SCIENCE"} and not any(
            brief.visual_kind in VISUAL_KINDS | {"native_activity"} for brief in explanations
        ):
            errors.append("Math and science instruction needs at least one actual visual explanation or visual model.")
    if errors:
        raise ValueError("\n".join(errors))


def independent_evidence_scene(brief: dict) -> bool:
    """Fresh independent work must not carry a learner-visible worked solution."""
    purpose = brief.get("purpose")
    return purpose in {"independent_attempt", "independent_check"} or (
        purpose == "apply" and bool(brief.get("review_targets") or brief.get("portfolio_title"))
    )



def _fraction_operands(value) -> set[tuple[int, int]]:
    """Exact written operands, not reduced fraction equivalence classes."""
    if isinstance(value, str):
        return {
            (int(n), int(d)) for n, d in re.findall(r"(?<!\d)(\d{1,6})\s*/\s*(\d{1,6})(?!\d)", value)
            if int(d) > 0
        }
    if isinstance(value, list):
        return set().union(*(_fraction_operands(item) for item in value))
    if isinstance(value, dict):
        result = set().union(*(_fraction_operands(item) for item in value.values()))
        if value.get("type") == "fraction_area":
            operands = value.get("values") or []
            if len(operands) == 2 and all(
                isinstance(n, (int, float)) and not isinstance(n, bool) and float(n).is_integer()
                for n in operands
            ):
                n, d = (int(operand) for operand in operands)
                if d > 0:
                    result.add((n, d))
        return result
    return set()


def reject_reused_fraction_comparison(scene: dict, brief: dict, previous: list[dict]) -> None:
    """Reject exact reuse of a previously solved equivalent-fraction pair.

    This narrow check is intentionally not a general answer-leak detector.
    Preserve fresh comparisons with one familiar operand and other subjects'
    legitimate references to supplied data. A teacher still reviews prose,
    tasks, coaching and other forms of answer leakage.
    """
    if not independent_evidence_scene(brief):
        return
    objective = " ".join(str(brief.get(key) or "") for key in ("title", "objective", "brief", "evidence")).casefold()
    if not re.search(r"\bequivalent fractions?\b|\bfraction equivalen(?:ce|cy)\b", objective):
        return
    visible = {
        key: scene.get(key) for key in (
            "content", "key_points", "actions", "learner_task", "success_criteria",
            "family_roles", "visual", "steps", "materials",
        )
    }
    if scene.get("question"):
        visible["question"] = scene["question"].get("prompt")
    current = _fraction_operands(visible)
    for prior in previous:
        shared = current & _fraction_operands(prior.get("worked_example"))
        if any(a != b and a[0] * b[1] == b[0] * a[1] for a in shared for b in shared):
            raise ValueError(
                "Independent fraction comparison repeats an already solved pair. "
                "Use fresh unsolved operands; do not reveal the comparison answer in narration, "
                "steps, visuals, or participation instructions."
            )


def validate_teaching_scene(
    scene: Scene, brief: dict, previous: list[dict], sources: list[dict]
) -> None:
    if independent_evidence_scene(brief) and scene.worked_example is not None:
        raise ValueError(
            "Independent evidence cannot include a worked_example. Set it to null. "
            "Give concrete fresh unsolved inputs, with support limited to access and materials."
        )
    reject_reused_fraction_comparison(scene.model_dump(), brief, previous)
    roles = {normalized(value) for value in scene.family_roles.values()}
    if len(roles) != 3 or "" in roles:
        raise ValueError(
            "Give each age band genuinely different work with a specific output."
        )
    body, task = normalized(scene.content), normalized(scene.learner_task)
    if not body or not task or body == task:
        raise ValueError(
            "Give specific teaching or context and a separate, actionable task."
        )
    source_ids = {source["id"] for source in sources}
    cited = {use.source_id for use in scene.source_uses}
    by_source = {source["id"]: source for source in sources}
    for use in scene.source_uses:
        if use.evidence_purpose == "metadata_evidence":
            source = by_source.get(use.source_id, {})
            excerpt = " ".join((use.metadata_excerpt or "").split())
            if not any(excerpt in " ".join(str(source.get(field) or "").split())
                       for field in ("title", "content")):
                raise ValueError("A metadata evidence excerpt must occur exactly in the supplied source title or description, not an invented quotation.")
    approved_images = {
        source["image_url"]
        for source in sources
        if source["id"] in cited and source.get("image_url")
    }
    elements = scene.visual.elements if scene.visual else []
    # The wire format is intentionally shared with saved lessons, but not every
    # field is rendered for every type. Reject data silently lost by the native
    # renderers when authoring a new scene; do not change saved-scene parsing.
    for element in elements:
        if element.type == "fraction_area" and (element.labels or element.headers or element.rows):
            raise ValueError(
                f"{element.id}: fraction_area renders one strip from values=[numerator, denominator]; "
                "leave labels, headers and rows empty. Use one fraction_area element per equal-sized whole "
                "and a separate table for tabular data."
            )
        if element.type == "table" and (element.labels or element.values):
            raise ValueError(
                f"{element.id}: table renders headers and rows, not labels or values; "
                "put all required input data in matching rows, with explicit headers, and leave labels and values empty."
            )
    if any(element.type == "image" and element.url not in approved_images for element in elements):
        raise ValueError(
            "Use the exact image_url of a supplied, cited image. Otherwise replace it with a native visual or a worked example."
        )
    if brief["purpose"] == "explain":
        example = normalized(scene.worked_example or "")
        visual_teaches = any(
            element.type in VISUAL_KINDS
            for element in elements
        )
        planned = brief.get("visual_kind")
        if planned in VISUAL_KINDS and not any(element.type == planned for element in elements):
            raise ValueError(f"Render the planned {planned} representation; prose or an unrelated visual is not a substitute.")
        if planned == "timeline" and not cited:
            raise ValueError("Use a supplied cited source for the timeline's dates.")
        if planned == "native_activity" and (
            not scene.interaction and not scene.simulation
            or brief.get("mechanism") not in VISUAL_MODELS
        ):
            raise ValueError("Render the planned visual model or diagram.")
        if planned == "worked_example" and (not example or example in body or example == task):
            raise ValueError("Render a distinct worked example as planned.")
        if not visual_teaches and planned != "native_activity" and (not example or example in body or example == task):
            raise ValueError(
                "Teach the idea with a visual explanation or a distinct, worked-through example."
            )
    if (
        brief["purpose"] in {"practice", "apply"}
        and scene.type == "pbl"
        and len({normalized(step) for step in scene.steps} - {""}) < 2
    ):
        raise ValueError(
            "Provide at least two distinct steps for doing and checking the work."
        )
    if scene.portfolio_title and brief["purpose"] not in {"independent_check", "apply"}:
        raise ValueError(
            "A portfolio title belongs to a substantive independent or application project."
        )
    if brief.get("portfolio_title") and scene.portfolio_title != brief["portfolio_title"]:
        raise ValueError("Preserve the planned portfolio_title exactly; it identifies the real learner artifact.")
    if scene.type == "interactive" and brief.get("mechanism"):
        mechanism = (
            scene.interaction.kind
            if scene.interaction
            else scene.simulation.model
            if scene.simulation
            else "sorting"
        )
        if mechanism != brief["mechanism"]:
            raise ValueError(f"Use the planned mechanism {brief['mechanism']!r}.")
    if brief["purpose"] in {"independent_attempt", "independent_check"}:
        prompt = normalized(scene.question.prompt) if scene.question else task
        for prior in previous:
            question = prior.get("question")
            prior_prompt = (
                normalized(question["prompt"])
                if question
                else normalized(prior["learner_task"])
            )
            if prompt == prior_prompt:
                raise ValueError(
                    "Give a fresh independent task using a different example."
                )
    if any(body == normalized(prior["content"]) for prior in previous):
        raise ValueError("Write a new explanation or scenario for this scene; do not repeat an earlier page.")
    used = [use.source_id for use in scene.source_uses]
    if set(used) - source_ids or len(set(used)) != len(used):
        raise ValueError(
            "Reference each supplied source by its exact ID, at most once per scene."
        )


def validate_review_target_bindings(blueprint: Blueprint, targets: list[dict]) -> None:
    """Structural alignment gate: binding is a planned opportunity, not mastery."""
    allowed = {t["id"] for t in targets}
    for brief in blueprint.scenes:
        ids = brief.review_targets
        if len(set(ids)) != len(ids) or set(ids) - allowed:
            raise ValueError(f"{brief.id}: review_targets must use distinct supplied curriculum IDs.")
        if ids and brief.purpose not in {"independent_attempt", "practice", "independent_check", "apply"}:
            raise ValueError(f"{brief.id}: bind a target only to a scene that requests learner work.")
        if brief.purpose in {"independent_check", "apply"} and ids:
            if brief.type != "pbl":
                raise ValueError(f"{brief.id}: independent curriculum evidence must be an open project response, not selected answers.")
    if allowed and not any(
        b.purpose in {"independent_check", "apply"} and b.type == "pbl" and b.review_targets
        for b in blueprint.scenes
    ):
        raise ValueError("A targeted classroom needs an independent open project check or application with exact review_targets.")
    # Not every requested objective fits one lesson. The public plan will show the
    # remaining IDs instead of pretending they are covered or awarding them.
    return


def independently_bound_ids(blueprint: Blueprint) -> set[str]:
    return {target for brief in blueprint.scenes
            if brief.purpose in {"independent_check", "apply"} and brief.type == "pbl"
            for target in brief.review_targets}
