"""Checks for new authoring. Older saved classrooms retain their original contract."""

import re

from app.curriculum.classroom import Blueprint, Scene

VISUAL_KINDS = {"image", "chart", "table", "layer_stack", "number_line", "fraction_area", "process", "timeline", "concept_map", "annotated_image"}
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
                           require_portfolio=False, require_visual_plan=False, track=None,
                           strict_fraction_contract=True, require_all_track_visual=False) -> None:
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
            if (strict_fraction_contract and _equivalent_fraction_inquiry(brief.model_dump())
                    and brief.visual_kind == "chart"):
                errors.append(
                    f"{brief.id}: equivalent-fraction explanation needs equal-whole fraction_area strips, "
                    "a number_line, or native fraction_compare; an auto-scaled chart is not a partition model."
                )
            if brief.visual_kind == "native_activity" and (
                brief.type != "interactive" or brief.mechanism not in VISUAL_MODELS
            ):
                errors.append(f"{brief.id}: native_activity requires a supported visual model or diagram.")
        if (require_all_track_visual or track in {"APPLIED_MATHEMATICS", "CREATION_SCIENCE"}) and not any(
            brief.visual_kind in VISUAL_KINDS | {"native_activity"} for brief in explanations
        ):
            errors.append("Every track needs at least one actual visual explanation or visual model." if require_all_track_visual else "Math and science instruction needs at least one actual visual explanation or visual model.")
    if errors:
        raise ValueError("\n".join(errors))


def independent_evidence_scene(brief: dict) -> bool:
    """Fresh independent work must not carry a learner-visible worked solution."""
    purpose = brief.get("purpose")
    return purpose in {"independent_attempt", "independent_check"} or (
        purpose == "apply" and bool(brief.get("review_targets") or brief.get("portfolio_title"))
    )



def _brief_objective(brief: dict) -> str:
    return " ".join(str(brief.get(key) or "") for key in ("title", "objective", "brief", "evidence")).casefold()


def _equivalent_fraction_inquiry(brief: dict) -> bool:
    return bool(re.search(r"\bequivalent fractions?\b|\bfraction equivalen(?:ce|cy)\b", _brief_objective(brief)))


# These are written operands, not reduced fraction equivalence classes. The
# extended grammar recognises the slash notation and LaTeX forms actually seen
# in authoring output; it does not attempt to evaluate arbitrary expressions.
_SLASH_FRACTION = re.compile(r"(?<![\d.])([+-]?\d{1,6})\s*[/⁄∕]\s*([+-]?\d{1,6})(?!\d|\.\d)")
_LATEX_FRACTION = re.compile(
    r"\\(?:dfrac|tfrac|frac)\s*\{\s*([+-]?\d{1,6})\s*\}\s*\{\s*([+-]?\d{1,6})\s*\}"
)
_RAW_FRACTION_MARKUP = re.compile(r"\\(?:[a-zA-Z]+|[\[\]()])")


def _fraction_operands(value, *, extended=True) -> set[tuple[int, int]]:
    """Preserve numerator/denominator as written, with denominator sign normalized."""
    if isinstance(value, str):
        matches = (
            [*_SLASH_FRACTION.findall(value), *_LATEX_FRACTION.findall(value)]
            if extended else re.findall(r"(?<!\d)(\d{1,6})\s*/\s*(\d{1,6})(?!\d)", value)
        )
        result = set()
        for n, d in matches:
            n, d = int(n), int(d)
            if d != 0:
                result.add((n, d) if d > 0 else (-n, -d))
        return result
    if isinstance(value, list):
        return set().union(*(_fraction_operands(item, extended=extended) for item in value))
    if isinstance(value, dict):
        result = set().union(*(_fraction_operands(item, extended=extended) for item in value.values()))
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


def _visible_fraction_fields(scene: dict, *, extended=True) -> dict:
    """Project relevant text and native fraction data, never a private quiz key."""
    visible = {
        key: scene.get(key) for key in (
            "content", "key_points", "actions", "learner_task", "success_criteria",
            "family_roles", "visual", "steps", "materials",
        )
    }
    if scene.get("question"):
        visible["question"] = scene["question"].get("prompt")
    if not extended:
        return visible

    visible["title"] = scene.get("title")
    visible["worked_example"] = scene.get("worked_example")
    visible["actions"] = [
        {"text": action.get("text"), "note": action.get("note")}
        for action in scene.get("actions", []) if isinstance(action, dict)
    ]
    if scene.get("question"):
        visible["choices"] = [choice.get("label") for choice in scene["question"].get("choices", [])]

    visual = scene.get("visual")
    if visual:
        visible["visual"] = {
            "reading": visual.get("reading"),
            "elements": [
                {key: element.get(key) for key in ("type", "text", "alt", "labels", "headers", "rows", "values")}
                for element in visual.get("elements", [])
            ],
        }
    return visible


def _visible_text(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _visible_text(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _visible_text(item)


def _equivalent_pair(operands: set[tuple[int, int]]) -> bool:
    return any(a != b and a[0] * b[1] == b[0] * a[1] for a in operands for b in operands)


def reject_reused_fraction_comparison(scene: dict, brief: dict, previous: list[dict], *, extended=True) -> None:
    """Reject reuse of an exact equivalent-fraction pair already shown together.

    This narrow freshness check is intentionally not a general answer-leak
    detector. Only compare pairs of distinct written operands cooccurring in
    a single earlier scene; a fresh comparison may reuse one known operand.
    Earlier visible worked examples, explanation, narration, and visuals all
    matter. A prior unsolved pair is also not fresh. Human/content review must
    still assess coaching, implied answers and actual teaching quality.
    """
    if not independent_evidence_scene(brief) or not _equivalent_fraction_inquiry(brief):
        return
    current = _fraction_operands(_visible_fraction_fields(scene, extended=extended), extended=extended)
    for prior in previous:
        exposed = _visible_fraction_fields(prior) if extended else prior.get("worked_example")
        shared = current & _fraction_operands(exposed, extended=extended)
        if _equivalent_pair(shared):
            raise ValueError(
                "Independent fraction comparison repeats an already solved pair. "
                "Use fresh unsolved operands; do not reveal the comparison answer in narration, "
                "steps, visuals, or participation instructions."
            )


def _validate_equivalent_fraction_scene(scene: Scene, brief: dict) -> None:
    if not re.search(r"\bfractions?\b", _brief_objective(brief)):
        return
    visible = _visible_fraction_fields(scene.model_dump())
    if scene.question:
        # Explanation is shown after an attempt, but it still uses plain text.
        visible["post_attempt_explanation"] = scene.question.explanation
    if any(_RAW_FRACTION_MARKUP.search(value) for value in _visible_text(visible)):
        raise ValueError(
            "Fraction instruction is rendered as plain text. Use readable 1/2 notation, "
            "not raw LaTeX commands or delimiters, in learner-facing text."
        )

    if not _equivalent_fraction_inquiry(brief):
        return
    elements = scene.visual.elements if scene.visual else []
    for element in elements:
        if element.type == "chart" and (element.headers or element.rows):
            raise ValueError(
                f"{element.id}: chart renders labels and values, not headers or rows; "
                "do not hide comparison data in unrendered chart fields."
            )
    if brief.get("purpose") != "explain":
        return
    planned = brief.get("visual_kind")
    if planned == "chart":
        raise ValueError(
            "Equivalent-fraction explanation cannot use an auto-scaled chart as its planned partition model. "
            "Choose paired equal-whole fraction_area strips, a number_line, or native fraction_compare."
        )
    if planned == "fraction_area":
        strips = set()
        for element in elements:
            if element.type != "fraction_area":
                continue
            n, d = (int(operand) for operand in element.values)
            strips.add((n, d))
            # Titles with written operands must match the actual rendered strip.
            named = _fraction_operands(element.text)
            if named and (n, d) not in named:
                raise ValueError(f"{element.id}: the fraction in the title must match the visible strip values.")
        # Preserve the existing planned-representation error when no strip exists.
        if strips and not _equivalent_pair(strips):
            raise ValueError(
                "Equivalent-fraction explanation needs two distinct equal-whole fraction_area strips "
                "representing the same value with different partitions (for example 1/2 and 2/4). "
                "One strip, duplicate operands or unequal fractions do not demonstrate equivalence."
            )


def validate_teaching_scene(
    scene: Scene, brief: dict, previous: list[dict], sources: list[dict], *,
    strict_fraction_contract: bool = True,
) -> None:
    if independent_evidence_scene(brief) and scene.visual and any(
        element.type in {"concept_map", "annotated_image"} for element in scene.visual.elements
    ):
        raise ValueError("Independent evidence must not include a completed concept map or labeled illustration key. Provide fresh unlabeled inputs instead.")
    if independent_evidence_scene(brief) and scene.worked_example is not None:
        raise ValueError(
            "Independent evidence cannot include a worked_example. Set it to null. "
            "Give concrete fresh unsolved inputs, with support limited to access and materials."
        )
    reject_reused_fraction_comparison(scene.model_dump(), brief, previous, extended=strict_fraction_contract)
    if strict_fraction_contract:
        _validate_equivalent_fraction_scene(scene, brief)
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
    if any(element.type in {"image", "annotated_image"} and element.url not in approved_images for element in elements):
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
        if any(element.type == "timeline" for element in elements) and not (cited & source_ids):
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

