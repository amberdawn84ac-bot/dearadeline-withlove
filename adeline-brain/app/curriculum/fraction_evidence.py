"""Server-allocated independent equivalent-fraction evidence (fresh v6 only).

Reserve concrete, unsolved cases before any Scene call; all reservations derive
from the exact Blueprint and must survive retries, resume and quality repair.
The provider still authors the general classroom, but cannot choose the
assessment data or write a learner-visible solution into a reserved task.
No saved-scene schema or historical authored artifact is rewritten.
"""
from hashlib import sha256
from itertools import combinations
import re

from app.curriculum.classroom import CLASSROOM_AUTHORING_REVISION, VISUAL_CONTRACT_REVISION
from app.curriculum.classroom_quality import (
    _equivalent_fraction_inquiry,
    _fraction_operands,
    _visible_fraction_fields,
    _visible_text,
    independent_evidence_scene,
)


FRACTION_EVIDENCE_REVISION = "visual-first-v6"
FRACTION_CHECK_PORTFOLIO_TITLE = "Equivalent Fractions Comparison Document"
FRACTION_APPLY_PORTFOLIO_TITLE = "Equivalent Fractions Application Document"

# Leave ordinary teaching examples and default native fraction comparisons
# available to the model. Other proper fractions are candidates for assessment.
_TEACHING_OPERANDS = {
    (1, 2), (2, 4), (3, 6), (4, 8), (5, 10), (6, 12),
    (1, 3), (2, 6), (3, 9), (4, 12), (3, 4), (6, 8),
}
# Additional literal representations which the narrow v5 slash grammar did not
# cover. Used ONLY for the new reserved-operand contract, not saved v5 drafts.
_VULGAR = {
    "½": (1, 2), "⅓": (1, 3), "⅔": (2, 3), "¼": (1, 4), "¾": (3, 4),
    "⅕": (1, 5), "⅖": (2, 5), "⅗": (3, 5), "⅘": (4, 5), "⅙": (1, 6),
    "⅚": (5, 6), "⅐": (1, 7), "⅛": (1, 8), "⅜": (3, 8), "⅝": (5, 8),
    "⅞": (7, 8), "⅑": (1, 9), "⅒": (1, 10),
}
_NUMBERS = dict(zip(
    ("one", "two", "three", "four", "five", "six", "seven", "eight",
     "nine", "ten", "eleven", "twelve"), range(1, 13),
))
_DENOMINATORS = dict(zip(
    ("half", "third", "fourth", "fifth", "sixth", "seventh", "eighth",
     "ninth", "tenth", "eleventh", "twelfth"), range(2, 13),
))
_DENOMINATORS.update({"halves": 2, "quarters": 4, "quarter": 4})
_DENOMINATORS.update({name + "s": value for name, value in list(_DENOMINATORS.items())
                      if name not in {"half", "halves", "quarters"}})
_NAMED = re.compile(
    r"\b(" + "|".join(_NUMBERS) + r"|\d{1,2})[\s-]+("
    + "|".join(sorted(_DENOMINATORS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def _operands(value):
    result = _fraction_operands(value)
    for text in _visible_text(value):
        result.update(pair for character, pair in _VULGAR.items() if character in text)
        for numerator, denominator in _NAMED.findall(text):
            numerator, denominator = numerator.casefold(), denominator.casefold()
            n = int(numerator) if numerator.isdigit() else _NUMBERS[numerator]
            result.add((n, _DENOMINATORS[denominator]))
    return result


def _visible(scene, sources=()):
    visible = _visible_fraction_fields(scene)
    # Practice feedback and the activity itself can expose a later answer.
    # Include the full rendered activity and question feedback, not only
    # initial question prompts. No student responses are used.
    for key in ("question", "interaction", "simulation", "sorting", "portfolio_title", "source_uses"):
        visible[key] = scene.get(key)
    # The player also renders exact catalog metadata for a source attached to
    # the scene, not just the provider's supports/excerpt fields. Inspect only
    # these supplied records; linked originals are not fetched or presumed read.
    attached = {use.get("source_id") for use in scene.get("source_uses", [])}
    visible["attached_source_metadata"] = [
        {key: source.get(key) for key in ("title", "content", "description",
                                         "source_claim_boundary", "reviewed_excerpt")}
        for source in sources if source.get("id") in attached
    ]
    return visible


def _active(context):
    return (context.get("authoring_revision") == CLASSROOM_AUTHORING_REVISION
            and context.get("visual_contract") in {FRACTION_EVIDENCE_REVISION, VISUAL_CONTRACT_REVISION})


def fraction_lesson(context):
    """Recognize the explicitly requested math objective, not a generic mention."""
    if not _active(context):
        return False
    request = context.get("request") or context
    if request.get("track") != "APPLIED_MATHEMATICS":
        return False
    objective = {"title": request.get("topic"), "objective": request.get("learning_need")}
    if _equivalent_fraction_inquiry(objective):
        return True
    targets = context.get("curriculum_targets", [])
    # Also recognize a single explicit equivalent-fractions curriculum target.
    # Do not commandeer a broad or mixed-target lesson simply because one
    # of its many potential objectives mentions equivalent fractions.
    return len(targets) == 1 and _equivalent_fraction_inquiry({
        "title": targets[0].get("title"), "objective": targets[0].get("description"),
    })


def _reserved_stage(brief):
    # The caller already established this narrow lesson objective. Do not let
    # a generic application title evade reservation when it binds evidence.
    return independent_evidence_scene(brief)


def neutral_fraction_portfolio_title(brief):
    """An optional planned title must be neutral and identical in the scene."""
    title = brief.get("portfolio_title")
    if title is None:
        return None
    expected = {
        "independent_check": FRACTION_CHECK_PORTFOLIO_TITLE,
        "apply": FRACTION_APPLY_PORTFOLIO_TITLE,
    }.get(brief.get("purpose"))
    if expected is None or title != expected:
        raise ValueError("Reserved fraction evidence requires the neutral portfolio title "
                         "for its stage; do not encode an answer or a hint in the title.")
    return expected


def _equivalent(a, b):
    return a[0] * b[1] == b[0] * a[1]


def _priority(seed, item):
    return sha256(f"{seed}:{item}".encode()).digest()


def _pair_text(pair):
    return f"{pair[0][0]}/{pair[0][1]} and {pair[1][0]}/{pair[1][1]}"


def _reserve_pairs(blueprint, briefs):
    """Deterministic disjoint pairs, each stage has one equal and one unequal.

    Blueprint content is excluded too, because titles and instructional plans
    can already mention operands. Denominators stay within the native visual
    renderer's 1–12 bound; all examples are proper fractions of equal wholes.
    Exhaustion is explicitly fail-closed, never a previously exposed fallback.
    """
    used = _TEACHING_OPERANDS | _operands(blueprint)
    candidates = {(n, d) for d in range(2, 13) for n in range(1, d)}
    reservations = {}
    for index, brief in enumerate(briefs, 1):
        seed = f"{brief['id']}:{index}"
        available = sorted(candidates - used)
        equal = sorted((pair for pair in combinations(available, 2) if _equivalent(*pair)),
                       key=lambda pair: _priority(seed, pair))
        for pair in equal:
            remaining = sorted(set(available) - set(pair))
            unequal = sorted((p for p in combinations(remaining, 2) if not _equivalent(*p)),
                             key=lambda p: _priority(seed + ":different", p))
            if unequal:
                pairs = (pair, unequal[0])
                if _priority(seed, "order")[0] % 2:
                    pairs = tuple(reversed(pairs))
                reservations[brief["id"]] = pairs
                used.update(operand for comparison in pairs for operand in comparison)
                break
        else:
            raise ValueError("Cannot reserve distinct fresh fraction comparisons for this blueprint. "
                             "Use fewer assessment stages or omit numerical examples from the plan.")
    return reservations


def fraction_reservations(context, blueprint=None):
    if not fraction_lesson(context):
        return {}
    blueprint = blueprint if blueprint is not None else context.get("blueprint", {})
    briefs = [brief for brief in blueprint.get("scenes", []) if _reserved_stage(brief)]
    return _reserve_pairs(blueprint, briefs)


def validate_fraction_plan(plan, context):
    if not fraction_lesson(context):
        return
    doc = plan.model_dump()
    # The required first explanation must actually show a partition model,
    # not merely map vocabulary. Supplemental concept maps remain available.
    if context.get("visual_contract") == VISUAL_CONTRACT_REVISION:
        explanation = next((brief for brief in doc["scenes"] if brief["purpose"] == "explain"), None)
        if explanation is None or not (
            (explanation["type"] == "slide" and explanation.get("visual_kind") == "fraction_area")
            or (explanation.get("visual_kind") == "native_activity"
                and explanation["type"] == "interactive"
                and explanation.get("mechanism") == "fraction_compare")
        ):
            raise ValueError("The first equivalent-fraction explanation needs paired fraction_area strips of "
                             "equal-sized wholes or the native fraction_compare interaction; a concept map "
                             "may supplement but may not replace the quantitative model.")
    for brief in doc["scenes"]:
        if not _reserved_stage(brief):
            continue
        if brief["type"] != "pbl" or brief.get("mechanism") or brief.get("visual_kind"):
            raise ValueError("Equivalent-fraction evidence needs a written PBL response with no "
                             "pre-solved visual or activity; learners create their own representation.")
        neutral_fraction_portfolio_title(brief)
        if _operands({key: brief.get(key) for key in ("title", "objective", "brief", "evidence",
                                                      "portfolio_title")}):
            raise ValueError("Do not choose numbers for a reserved independent fraction stage. "
                             "The server allocates the two fresh comparisons.")
    fraction_reservations(context, doc)


def _scaffold(context, pairs):
    """Every learner-visible field for a reserved stage is server-owned.

    Fix neutral directions as well as data: copying numerators into a free
    field is not the only way a provider can give away a solution.
    """
    brief = context["requested_scene"]
    purpose = brief["purpose"]
    phase = {"independent_attempt": "First independent comparison",
             "independent_check": "Final independent comparison"}.get(purpose, "Independent application")
    if purpose == "apply":
        # Distinct body for additional application projects; stage IDs are not
        # exposed in prose, so use the planned index instead.
        phase += f" {next(i for i, b in enumerate(context['blueprint']['scenes'], 1) if b['id'] == brief['id'])}"
    teacher = next(role["id"] for role in context["blueprint"]["roster"] if role["role"] == "teacher")
    directions = ("Decide whether each pair represents the same amount of two equal-sized wholes. "
                  "Explain each decision in your own words without help.")
    return {
        "title": phase,
        "content": f"{phase}: work on your own. Use equal-sized wholes for your representation and explain your thinking.",
        "key_points": [],
        "actions": [{"role_id": teacher, "text": "Read both comparisons. Work independently and record your own reasoning.",
                     "focus": "task", "node_id": None, "kind": "speak", "target_id": None, "note": None}],
        "learner_task": f"Pair A: {_pair_text(pairs[0])}. Pair B: {_pair_text(pairs[1])}. {directions}",
        "success_criteria": ["State a decision for each pair.",
                             "Justify both decisions with a labelled representation or valid numerical reasoning."],
        "family_roles": {
            "elementary": "Independently draw or describe equal-length fraction strips and explain your decisions. An adult may read the directions or provide materials only.",
            "middle": "Independently show a diagram or numerical method and explain why it supports each decision. Family help is limited to access or materials.",
            "high_school": "Independently justify each decision and explain why your comparison method is valid. Family help is limited to access or materials.",
        },
        "question": None, "simulation": None, "sorting": None, "interaction": None,
        "visual": None, "worked_example": None, "source_uses": [],
        "portfolio_title": neutral_fraction_portfolio_title(brief),
        "materials": ["Paper or notes app", "Pencil if drawing on paper"],
        "steps": ["Read both comparisons in the task below.",
                  "Solve each separately using a representation or arithmetic.",
                  "Enter your decisions and reasoning in the response box. If you drew on paper, label and describe your drawing in words."],
    }


def allocated_scene(context):
    """Return the authoritative scene fields or None for unreserved scenes."""
    reservations = fraction_reservations(context)
    pairs = reservations.get(context.get("requested_scene", {}).get("id"))
    if pairs is None:
        return None
    return _scaffold(context, pairs)


def _reserved_operands(reservations):
    return {operand for pairs in reservations.values() for pair in pairs for operand in pair}


def fraction_delivery_context(context):
    """Expose the exact fixed fields only to the stage that owns them.

    Other stages see a reserved list, not classifications or answers. The
    invariant also runs against actual output; this is not prompt-only.
    """
    reservations = fraction_reservations(context)
    if not reservations:
        return context
    fixed = allocated_scene(context)
    reserved = _reserved_operands(reservations)
    if fixed is not None:
        return {**context, "server_owned_fraction_stage": fixed}
    return {**context, "reserved_fraction_operands": [
        f"{n}/{d}" for n, d in sorted(reserved)
    ]}


def fraction_delivery_rules(context):
    reservations = fraction_reservations(context)
    if not reservations:
        return ""
    fixed = allocated_scene(context)
    if fixed is not None:
        return ("\nThis independent fraction stage is server-owned. Return every field in "
                "server_owned_fraction_stage exactly as supplied. Do not add commentary, examples, "
                "coaching, hints, visuals or answers. Preserve the planned id and type.")
    return ("\nThis lesson has server-reserved assessment operands. Do not display, speak, name or "
            "use any reserved_fraction_operands in this scene, including practice feedback, "
            "worked examples or visuals. Use other concrete examples; 1/2 and 2/4, or 1/3 and 2/6, "
            "are available teaching examples unless the plan says otherwise.")


def validate_fraction_scene(scene, context):
    reservations = fraction_reservations(context)
    if not reservations:
        return
    draft = scene.model_dump()
    sources = context.get("supplied_resources", [])
    fixed = allocated_scene(context)
    if fixed is not None:
        if scene.type != "pbl":
            raise ValueError("Reserved fraction evidence requires a written PBL response.")
        for key, value in fixed.items():
            if draft.get(key) != value:
                raise ValueError(f"Reserved fraction evidence changed server-owned {key}. "
                                 "Return the exact supplied unsolved task and neutral directions.")
        owned = {operand for pair in reservations[scene.id] for operand in pair}
        for earlier in context.get("previous_scenes", []):
            if _operands(_visible(earlier, sources)) & owned:
                raise ValueError("Reserved independent fraction inputs were already exposed in an earlier scene.")
    elif _operands(_visible(draft, sources)) & _reserved_operands(reservations):
        raise ValueError("This scene exposes a reserved independent fraction operand. "
                         "Use a different teaching or practice example.")


def constrain_fraction_scene_schema(contract, context):
    """A strict provider cannot substitute a different task or answer text."""
    fixed = allocated_scene(context)
    if fixed is None:
        return
    properties = contract["properties"]
    for key, value in fixed.items():
        if key == "actions":
            action = value[0]
            properties[key].update(minItems=1, maxItems=1)
            fields = contract["$defs"]["Speech"]["properties"]
            for name, item in action.items():
                fields[name] = ({"type": "null"} if item is None else
                                {"type": "string", "enum": [item]})
        elif key == "family_roles":
            for name, item in value.items():
                properties[key]["properties"][name] = {"type": "string", "enum": [item]}
        elif value is None:
            properties[key] = {"type": "null"}
        elif isinstance(value, str):
            properties[key] = {"type": "string", "enum": [value]}
        elif isinstance(value, list):
            properties[key]["minItems"] = len(value)
            properties[key]["maxItems"] = len(value)
            if value:
                properties[key]["items"] = {"type": "string", "enum": value}
