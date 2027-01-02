"""Versioned owner-approved teaching requirements, not a new lesson generator.

The author cannot choose these review criteria or grant its own release.
Structural checks are deliberately separate from semantic/provider review.
"""
from copy import deepcopy

TEACHING_STANDARD_REVISION = "adeline-mentor-visual-v1"
_RESERVED_PREFIX = "adeline-required-"

MENTOR_VISUAL_POLICY = """DEAR ADELINE PERMANENT TEACHING STANDARD (all ten tracks):
- Begin with a real question, object, observation, story moment or consequential
  problem. Talk like a warm, discerning mentor, not a worksheet or auditor.
  A low-stakes diagnostic may be the invitation; do not solve it beforehand.
- Teach the actual concept, not just its task. Model reasoning with a concrete
  worked example before practice, then invite a fresh independent application.
  Explain why it matters in real life. Revisit for delayed transfer.
- Teach with a substantive illustrated sketchnote, process, timeline, number
  line, model, annotated supplied artifact or other installed native visual.
  Use an actual relationship, scale, comparison or mechanism, not a decorative
  icon or text card. Use code-owned numeric values/labels and verified sources;
  never fabricate an image, label, date or result. Match narration to the
  visual's real targets; reveal meaningful parts in sequence when supported.
  Keep labels short, readable on a narrow phone, and provide an equivalent
  text alternative. Allow printable notes and a supported alternative response
  mode without weakening what independent evidence must show.
- Biblical discernment informs every track's truth-seeking, dignity, honest
  measures, justice, mercy, stewardship or love of neighbor. Make a brief real
  connection to the subject; do not force proof-texts. Distinguish Scripture,
  its historical context, application and empirical evidence. Follow original
  language/name and source policies; no ideological agreement for academic score.
- Primary evidence before conclusions: use actual accessible supplied records,
  original texts, direct observation or mathematical demonstration as relevant.
  Clearly label models, hypotheses, paraphrases, limited source access and
  uncertainty; do not use authority or suspicion as proof.
- Make family work affordable, safe, meaningful and differentiated by readiness.
  Keep directly necessary child safety instructions visible before the action.
  Put adult preparation, private rubric and assessment keys on the teacher side;
  never hide necessary safety. Give a realistic pause/resume option if time is
  short. Avoid busywork and never count an assisted or unfinished task as mastery.
- Preserve exact supplied standard and concept IDs and prerequisite meanings.
  Teach the objective's actual scope; bind only independently demonstrated IDs.
  Unbound or partially taught objectives remain pending. Never award mastery or
  credit simply because an activity was viewed, completed, or agreed with.
"""

# Fixed criteria deliberately coexist with the topic-specific rubric. A model
# cannot omit a requirement just by selecting other criteria.
_FIXED = (
    ("voice", "Mentor voice and genuine curiosity",
     "Inspect the learner's actual opening, explanations and instructions for a real invitation and warm, non-patronizing mentor voice."),
    ("instruction", "Concept teaching and meaningful practice",
     "Check accurate concept explanation and a concrete worked example/model before supported practice, real-life purpose, and useful feedback."),
    ("visuals", "Instructional visuals and accessible narration",
     "Inspect actual relationships, labels, units, ordering, reading alternative and targeted narration; check supported reveal and likely narrow-screen legibility, not decorative cards."),
    ("truth", "Truth, primary evidence and biblical discernment",
     "Check evidence provenance, uncertainty, contextual and natural biblical application, original-language policy and impartiality; do not require belief assent."),
    ("family", "Safe, feasible, differentiated family use",
     "Inspect child-visible safety, real setup/materials, age/readiness fit, feasible pacing or pause/resume and alternative access; no busywork or private disclosures."),
    ("mastery", "Standards, independence and delayed transfer",
     "Check exact target evidence and scope, fresh task inputs without leaked answers (including alt text), private keys, deliverables and delayed transfer; no credit for assisted work."),
)


def required_criteria() -> list[dict]:
    return [
        {
            "id": _RESERVED_PREFIX + code,
            "focus": focus,
            "evidence": evidence,
            "emerging": "A necessary aspect is absent or actively misleading.",
            "developing": "Some evidence exists but a necessary teaching requirement is not met.",
            "proficient": "Every applicable necessary requirement in the evidence description is substantively met.",
            "advanced": "The necessary requirements are met with particularly clear, purposeful and accessible execution.",
        }
        for code, focus, evidence in _FIXED
    ]


def uses_teaching_standard(context: dict) -> bool:
    return context.get("teaching_standard_revision") == TEACHING_STANDARD_REVISION


def review_rubric(blueprint, *, enforce: bool) -> dict:
    """Review-only projection; original topic and mastery rubrics stay unchanged."""
    if blueprint.class_quality_rubric is None:
        raise ValueError("A new lesson must supply its topic-specific quality rubric.")
    rubric = deepcopy(blueprint.class_quality_rubric.model_dump())
    if enforce:
        if any(c["id"].startswith(_RESERVED_PREFIX) for c in rubric["criteria"]):
            raise ValueError("Topic rubric must not use reserved Adeline criterion IDs.")
        rubric["criteria"].extend(required_criteria())
    return rubric


def validate_standard_plan(blueprint, *, visual_kinds: set[str], visual_models: set[str]) -> None:
    """At least one delivered type of substantive representation in each track.

    Semantic accuracy and warmth still need the independent review, not a regex.
    """
    review_rubric(blueprint, enforce=True)
    explanations = [b for b in blueprint.scenes if b.purpose == "explain"]
    if not any(
        b.visual_kind in visual_kinds or
        (b.visual_kind == "native_activity" and b.mechanism in visual_models)
        for b in explanations
    ):
        raise ValueError("Every track needs at least one substantive visual explanation, not worked prose alone.")


def validate_standard_scene(scene, brief: dict, *, visual_kinds: set[str]) -> None:
    if brief.get("purpose") != "explain":
        return
    if brief.get("visual_kind") in visual_kinds:
        elements = [e for e in (scene.visual.elements if scene.visual else []) if e.type == brief["visual_kind"]]
        if not elements:
            raise ValueError("Deliver the planned visual explanation.")
        if any((not e.alt.strip() or len(e.alt) > 600) for e in elements
               if e.type not in {"table", "layer_stack"}):
            raise ValueError("Give each teaching visual a concise, meaningful text alternative.")
        ids = {e.id for e in elements}
        if not any(a.target_id in ids for a in scene.actions):
            raise ValueError("Narrate the planned teaching visual using its actual element ID.")
    elif brief.get("visual_kind") == "native_activity":
        if not any(a.focus == "activity" or a.node_id or a.target_id for a in scene.actions):
            raise ValueError("Narrate how to inspect or manipulate the planned model.")
