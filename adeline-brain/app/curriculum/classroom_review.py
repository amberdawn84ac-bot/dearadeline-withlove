"""Bounded teacher-side review of the complete generated classroom.

A model opinion is never proof of factual accuracy. Structural checks happen
separately in the classroom authoring contract. Only reviewed classrooms publish.
"""
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.curriculum.classroom import Blueprint, Classroom
from app.curriculum.adeline_teaching_standard import (
    MENTOR_VISUAL_POLICY, review_rubric, uses_teaching_standard,
)


# Only actual, editable learner-facing fields (or source/answer accuracy)
# can be targeted by a repair. The planned identity/mechanism is not editable.
RepairField = Literal[
    "title", "content", "key_points", "actions", "learner_task",
    "success_criteria", "family_roles", "question", "simulation", "sorting",
    "interaction", "visual", "worked_example", "source_uses",
    "materials", "steps",
]
GapType = Literal[
    "concept_explanation", "practice_feedback", "meaningful_practice",
    "independent_evidence", "task_clarity", "objective_alignment",
    "factual_accuracy", "source_or_delivery", "accessibility", "answer_leakage",
    "safety",
]

class QualityFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    criterion_id: str
    scene_id: str
    verdict: Literal["pass", "revise"]
    observation: str = Field(min_length=15, max_length=650)
    # Optional only when reading historical reviews; new provider drafts must
    # cite actual learner-facing scene text (validated before they can publish).
    scene_quote: str | None = Field(default=None, min_length=5, max_length=600)
    revision: str | None = Field(default=None, max_length=700)
    # Optional for stored/historical reviews. New provider revisions must
    # identify a required gap and the actual fields to change.
    gap_type: GapType | None = None
    required_gap: str | None = Field(default=None, min_length=15, max_length=400)
    repair_fields: list[RepairField] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def actionable(self):
        if self.verdict == "revise" and not (self.revision and self.revision.strip()):
            raise ValueError("Failed criteria require a concrete revision instruction.")
        return self


class ClassroomQualityPending(ValueError):
    """A draft remains unpublished after the bounded review/repair cycle."""


class QualityReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[QualityFinding] = Field(min_length=2, max_length=11)


POLICY = """Critically review this COMPLETE Dear Adeline class against its
own precommitted class_quality_rubric. You are an independent teaching reviewer,
not the lesson's author. Assess every criterion once, citing a real scene ID,
a specific observable strength or defect, and an actionable revision if deficient.
For each verdict choose a scene_evidence_ref from the supplied current
scene_evidence_catalog, from the SAME named scene. The referenced passage must
support your specific observation. If identifying an omission or a defect in
numeric values, select the nearest visible task, explanation or visual caption
and describe the absent requirement or actual numeric values from the full
supplied scene. Numeric arrays are included in that payload; evidence references
are verbatim textual anchors, not reconstructed quotations of rendered numbers.
The server resolves the reference to exact learner-facing text; do not
generate or paraphrase a quote. Do not repeat a prior review as scene evidence.
Flag generic exposition, unsupported scientific or historical claims, missing
concept explanations, false promises of visual or practical interactions, empty
activities, inaccessible steps, answer leakage, inadequate age differentiation,
and failures to teach before asking for an independent final check.
Use the provided request, learner context, exact curriculum targets and supplied
source metadata to evaluate task fit. For each scene with planned review_targets,
inspect the actual learner task and success criteria against the exact supplied
target descriptions. If an independent assignment cannot elicit the intended
reasoning, flag the necessary independent_evidence gap on that scene; do not
give away the answer or pretend unbound objectives are covered.
Source metadata establishes only what it
actually says, not proof that a linked page was read. Never invent source access
or student work. Flag unsupported specific claims that need verification; basic
established subject explanations do not require invented citations.
Inspect the COMPLETE class before evaluating any criterion. Decide whether
the exact objective and proficient descriptor are met by the class as a whole,
using the appropriate stage(s). Do not require a topic extension (for example
ecology, history, or a second representation) unless it is necessary for the
explicit objective or proficient descriptor. Never pass a substantive gap.
For a revision, required_gap must name the SPECIFIC necessary requirement not
met, not a desired enhancement, and gap_type identifies why it blocks learning.
Select the scene where that requirement properly belongs and one to five
repair_fields that must actually change. For concept_explanation select an
explain or practice scene; for practice_feedback or meaningful_practice select
a practice scene. For independent_evidence select the diagnostic, independent
check or application scene. For other real defects use the corresponding gap
type. An independent proposal does not need formative interventions before
submission: check whether practice elsewhere gives meaningful feedback.
For a planned visual_kind, inspect the exact values, labels, sequence, caption,
text alternative and narration. Check fractional partitions, numeric positions,
chart signs and units, chronology against available source evidence, and whether
this representation makes the targeted relationship understandable. Flag an
unrelated or misleading visual as a substantive teaching gap, not decoration.
A diagram or model embedded in interaction is real even if visual is null;
look at its actual data, prompts, narration and controls before judging delivery.
Rubric descriptions are fixed: never revise them to pass the class.
Each pass is a fresh judgment of the currently supplied material and criteria,
not a comparison to a previous reviewer verdict. Report concrete remaining
defects rather than preference for alternative wording.
TRUTH-FIRST REVIEW (independent of the author's rubric):
Flag predetermined political or religious conclusions, stereotypes, unsupported
claims presented as fact, invented historical voices, false source access,
misrepresented original material, misleading certainty, forced equivalence and
unsafe unsupported health claims as factual_accuracy or source_or_delivery gaps.
Check actual source provenance and evidence limits. In relevant disputes require
genuine comparison of participant records, not just two categories to sort.
Apply Biblical principles impartially; never require ideological agreement for
academic credit or a devotional slogan in a routine method lesson.
NONNEGOTIABLE PEDAGOGICAL BOUNDARIES (the rubric cannot override these):
- An independent_attempt is intentionally a low-stakes diagnostic BEFORE
  instruction. It may expose missing knowledge. Judge its clarity, accessibility
  and diagnostic usefulness, not whether a learner already knows the answer.
  Require the explanation and practice BETWEEN initial attempt and independent
  check. If instruction is deficient, identify the actual explain/practice scene,
  not the diagnostic; never request preteaching or answer leakage in the diagnostic.
- Judge the whole class's use of meaningful learning actions, not whether every
  scene is interactive. Individual work can be highly engaging; do not require
  peer collaboration or roleplay for an individual learner.
- Independent attempts, checks and evidence-producing applications must be
  independently answerable. Verify concrete task inputs actually delivered by
  the scene: real or illustrative data, named case, feasible materials and setup,
  or an accessible supplied source for inspection. "From the given problems or
  representations" without the actual problems or usable representations is a
  blocking independent_evidence gap, not proof of a complete task. Deliberately
  open-ended investigations are valid if the task specifies what to observe or
  produce, how to access the input, and a clear independently submitted output.
  Compare with earlier teaching: changing the wording alone cannot make the
  same solved example a fresh transfer case.
- Inspect every visible task input, including visual values, titles, labels,
  table cells, reading/caption, accessible text and annotation notes. A visual
  may provide observations and given quantities for learners to reason from,
  but an already matched or labelled conclusion, solved equation, or narration
  giving the solution is answer leakage. Never mistake inactive schema fields
  for usable task data: a fraction_area displays only one numeric pair
  [numerator, denominator], its title and alt text; its labels/rows/headers
  are not rendered. A table displays its headers and rows, not chart values.
  Require actual rendered problem inputs before passing an independent check.
- Distinguish mathematical fraction value from physical amount. When comparing
  fraction amounts or shaded lengths/areas, check that the instruction and task
  explicitly establish equal-sized wholes and equal parts within each whole,
  except in an intentional unequal-wholes investigation which makes that
  distinction explicit. Equivalent fraction numbers can describe different
  physical amounts when the wholes differ. Do not credit a misleading visual.
- Require clear deliverables and success criteria (not solutions). Do not
  request worked answers, peer correction, or step-by-step solution hints
  immediately before the learner's independently submitted evidence. Practice
  and family collaboration can occur earlier, or feedback after submission.
- A criterion passes when the applicable substantive teaching requirements are
  met, not only at the rubric's advanced/exemplary level. Do not demand optional
  enhancements as prerequisites for publishing. Do flag actual scientific errors,
  missing required explanations, answer leakage, inaccessible activities and
  inadequate task instructions. Ground each observation in actual scene details.
Never repeat a concern without concrete evidence that it remains. Inspect all
learner-facing fields, not just the selected quotation. The selected passage
anchors the judgment; it is not the entire evidence base.
Use only verdict "pass" or "revise" for each finding. A revise verdict requires
a nonempty concrete revision, required_gap, gap_type and nonempty repair_fields.
A pass has null revision, required_gap and gap_type, and empty repair_fields.
No other verdicts.
Output only JSON. This judgment is a draft quality review, not scientific
verification or evidence of actual student learning."""


def checked_review(review: QualityReview, blueprint: Blueprint, *, enforce_standard=False) -> dict[str, list[str]]:
    rubric = blueprint.class_quality_rubric
    if rubric is None:
        raise ValueError("A new classroom needs its precommitted quality rubric.")
    return checked_review_ids(
        review, {criterion["id"] for criterion in review_rubric(blueprint, enforce=enforce_standard)["criteria"]},
        {scene.id for scene in blueprint.scenes},
    )


def require_final_standard_review(blueprint: Blueprint, scenes: list, value: dict | None) -> None:
    """Recheck the exact saved review and current visible evidence before reuse."""
    if not value:
        raise ClassroomQualityPending("The permanent teaching review is missing.")
    review = QualityReview.model_validate(value)
    expected = review_rubric(blueprint, enforce=True)
    repairs = checked_review_ids(
        review, {c["id"] for c in expected["criteria"]},
        {brief.id for brief in blueprint.scenes},
        scenes=[scene.model_dump() for scene in scenes],
    )
    validate_review_decisions(review, [brief.model_dump() for brief in blueprint.scenes])
    if repairs:
        raise ClassroomQualityPending("The permanent teaching review still has required changes.")


def scene_evidence_text(scene: dict) -> list[str]:
    """Only visible teaching/task material, not ids, answer keys, or another review."""
    result = []

    def collect(value):
        if isinstance(value, str):
            result.append(value)
        elif isinstance(value, list):
            for item in value:
                collect(item)
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)

    for name in ("title", "content", "key_points", "learner_task", "worked_example",
                 "success_criteria", "steps", "materials", "family_roles"):
        collect(scene.get(name))
    for action in scene.get("actions") or []:
        collect(action.get("text"))
        if action.get("kind") == "annotate":
            collect(action.get("note"))
    question = scene.get("question") or {}
    collect(question.get("prompt"))
    for choice in question.get("choices", []):
        collect(choice.get("label"))
    visual = scene.get("visual") or {}
    collect(visual.get("reading"))
    for element in visual.get("elements", []):
        kind = element.get("type")
        # Match the currently installed SceneVisual renderer. Unused legacy
        # arrays are still available in the full scene payload for detecting a
        # missing input, but are not quotable as if a learner saw those fields.
        collect(element.get("text"))
        if kind in {"image", "chart", "number_line", "fraction_area", "process", "timeline"}:
            collect(element.get("alt"))
        if kind in {"chart", "number_line", "layer_stack", "process", "timeline"}:
            collect(element.get("labels"))
        if kind == "table":
            collect(element.get("headers"))
            collect(element.get("rows"))
    interaction = scene.get("interaction") or {}
    for name in ("prediction_prompt", "observation_prompt"):
        collect(interaction.get(name))
        collect((scene.get("simulation") or {}).get(name))
    # Include real installed activity text, not only separate visual objects.
    # Never collect solution positions, match IDs or server-only explanations.
    for name in ("series_a_label", "series_b_label"):
        collect(interaction.get(name))
    for node in interaction.get("nodes", []):
        collect(node.get("label"))
        collect(node.get("detail"))
    for edge in interaction.get("edges", []):
        collect(edge.get("label"))
    for collection, field in (("steps", "label"), ("choices", "label"), ("pairs", "prompt")):
        for item in interaction.get(collection, []):
            collect(item.get(field))
    for collection in ("categories", "items"):
        for item in (scene.get("sorting") or {}).get(collection, []):
            collect(item.get("label"))
    return result


def scene_evidence_catalog(scenes: list[dict]) -> list[dict[str, str]]:
    """Deterministic selectable references to CURRENT visible scene passages.

    References are scoped to this review only; the stored audit uses the
    actual text, never a model-generated quotation or a stale reference.
    """
    catalog = []
    for scene_index, scene in enumerate(scenes):
        index = 0
        for passage in scene_evidence_text(scene):
            # Long worked examples are still citeable without exceeding the
            # persisted quote limit. Slice exactly; do not rewrite whitespace.
            for offset in range(0, len(passage), 600):
                excerpt = passage[offset:offset + 600]
                if len(excerpt.strip()) < 5:
                    continue
                index += 1
                catalog.append({
                    "ref": f"s{scene_index + 1}p{index}",
                    "scene_id": scene["id"],
                    "text": excerpt,
                })
    return catalog


def resolve_quality_review(content: str, scenes: list[dict]) -> QualityReview:
    """Resolve the reviewer-selected reference to verbatim evidence, fail closed."""
    data = json.loads(content)
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise ValueError("Review must provide a findings array.")
    references = {entry["ref"]: entry for entry in scene_evidence_catalog(scenes)}
    for finding in data["findings"]:
        if not isinstance(finding, dict):
            raise ValueError("Review findings must be objects.")
        ref = finding.pop("scene_evidence_ref", None)
        if not isinstance(ref, str) or ref not in references or "scene_quote" in finding:
            raise ValueError("Review must select a supplied scene_evidence_ref, not invent a quote.")
        passage = references[ref]
        if finding.get("scene_id") != passage["scene_id"]:
            raise ValueError("Evidence reference must identify learner-facing text in the named real scene.")
        finding["scene_quote"] = passage["text"]
    return QualityReview.model_validate(data)


def validate_review_decisions(review: QualityReview, briefs: list[dict]) -> None:
    """Reject misdirected/underspecified new provider judgments, not real gaps."""
    by_id = {brief["id"]: brief for brief in briefs}
    stage_constraints = {
        "concept_explanation": {"explain", "practice"},
        "practice_feedback": {"practice"},
        "meaningful_practice": {"practice"},
        "independent_evidence": {"independent_attempt", "independent_check", "apply"},
    }
    for finding in review.findings:
        if finding.verdict == "pass":
            if finding.revision or finding.gap_type or finding.required_gap or finding.repair_fields:
                raise ValueError("A passing quality criterion must not contain a blocking gap or repair.")
            continue
        if not finding.gap_type or not finding.required_gap or not finding.repair_fields:
            raise ValueError("A revision needs gap_type, a specific required_gap and repair_fields.")
        if len(set(finding.repair_fields)) != len(finding.repair_fields):
            raise ValueError("Use distinct repair_fields.")
        brief = by_id.get(finding.scene_id)
        if brief is None:
            raise ValueError("Review must refer to a real scene.")
        allowed_stages = stage_constraints.get(finding.gap_type)
        if allowed_stages and brief.get("purpose") not in allowed_stages:
            raise ValueError(
                f"{finding.gap_type} belongs in {', '.join(sorted(allowed_stages))}; "
                "target the actual appropriate scene. Do not coach independent evidence."
            )
        forbidden = set()
        if brief.get("type") != "interactive":
            forbidden.update(("interaction", "simulation", "sorting"))
        if brief.get("type") != "quiz":
            forbidden.add("question")
        # Portfolio identity is precommitted on new plans, not a repair field.
        if forbidden.intersection(finding.repair_fields):
            raise ValueError("Repair fields must be supported by the named scene type and purpose.")


def changed_repair_fields(previous: dict, current: dict, fields) -> list[str]:
    """Ignore whitespace-only rewrites. Do not treat a no-op as a repair."""
    def normalized(value):
        if isinstance(value, str):
            return " ".join(value.split())
        if isinstance(value, list):
            return [normalized(item) for item in value]
        if isinstance(value, dict):
            return {key: normalized(item) for key, item in value.items()}
        return value

    return [field for field in fields
            if normalized(previous.get(field)) != normalized(current.get(field))]


def validate_repair_changes(previous: dict, current: dict, fields) -> None:
    if fields:
        changed = set(changed_repair_fields(previous, current, fields))
        missing = sorted(set(fields) - changed)
        if missing:
            raise ValueError("Repair did not materially change required field(s): " + ", ".join(missing))


def checked_review_ids(
    review: QualityReview, expected: set[str], scene_ids: set[str],
    *, scenes: list[dict] | None = None,
) -> dict[str, list[str]]:
    """Validate against the actual rubric and scenes, including during provider repair."""
    actual = [finding.criterion_id for finding in review.findings]
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("Review must address every class-quality criterion exactly once.")
    repairs = {}
    visible = {s["id"]: scene_evidence_text(s) for s in scenes} if scenes is not None else None
    for finding in review.findings:
        if finding.scene_id not in scene_ids:
            raise ValueError("Quality review must refer to a real scene.")
        if visible is not None and (
            not finding.scene_quote
            or not any(finding.scene_quote in passage for passage in visible.get(finding.scene_id, []))
        ):
            raise ValueError("Quality review must cite verbatim learner-facing text from the named current scene.")
        if finding.verdict == "revise":
            repairs.setdefault(finding.scene_id, []).append(
                f"{finding.criterion_id}: {finding.observation} "
                f"Revision: {finding.revision}"
            )
    return repairs


async def review_and_repair(
    blueprint: Blueprint,
    scenes: list,
    *,
    generate,
    make_scene_context,
    on_repair,
    review_context: dict | None = None,
    max_passes: int = 3,
):
    """Review, revise named scenes, then re-review; fail closed on remaining gaps.

    Repaired scenes are saved through on_repair before a second review. On a
    provider outage the caller can resume with its saved, still unpublished scenes.
    """
    from app.curriculum.classroom import Scene, SCENE_POLICY
    from app.curriculum.truth_policy import (
        cherokee_land_inquiry, participant_comparison, comparison_instruction,
        reviewed_archive_primary_ids,
    )
    request = (review_context or {}).get("request") or {}
    new_truth_policy = bool((review_context or {}).get("truth_policy_revision"))
    comparison_required = new_truth_policy and cherokee_land_inquiry(request.get("topic"))
    # A narrowly matched, reviewed primary record must be used in a source-driven
    # history/civics lesson. General search-result metadata is not sufficient.
    reviewed_primary_ids = reviewed_archive_primary_ids(
        (review_context or {}).get("supplied_resources", [])
    )
    source_required = new_truth_policy and request.get("track") in {"TRUTH_HISTORY", "JUSTICE_CHANGEMAKING", "GOVERNMENT_ECONOMICS"} and bool(reviewed_primary_ids)

    if blueprint.class_quality_rubric is None:
        return scenes, None  # Old saved classroom only.
    # This is not repairable by model prose. Do not spend provider requests
    # trying to repair a comparison when the actual records are unavailable.
    if comparison_required and not participant_comparison(reviewed_primary_ids):
        raise ClassroomQualityPending("Reviewed participant records are unavailable; comparison cannot publish.")
    standard = uses_teaching_standard(review_context or {})
    rubric = review_rubric(blueprint, enforce=standard)
    for attempt in range(max_passes):
        classroom = Classroom(blueprint=blueprint, scenes=scenes)
        review = await generate(
            POLICY + ("\n" + MENTOR_VISUAL_POLICY + "\nKeep each observation under 30 words and any revision under 25 words; still name the actual defect and field." if standard else ""), QualityReview,
            {
                "review_context": review_context or {},
                # No previous verdict or suggested wording to anchor the reviewer.
                # Each pass independently examines the complete current classroom.
                "class_quality_rubric": rubric,
                "mastery_rubric": blueprint.mastery_rubric.model_dump() if blueprint.mastery_rubric else None,
                "teaching_design": blueprint.teaching_design.model_dump() if blueprint.teaching_design else None,
                "understanding": blueprint.understanding,
                "essential_question": blueprint.essential_question,
                "scene_briefs": [brief.model_dump() for brief in blueprint.scenes],
                "scenes": [scene.model_dump() for scene in classroom.scenes],
                "instructions": "Assess teaching, not imagined student performance.",
            },
        )
        try:
            repairs = checked_review(review, blueprint, enforce_standard=standard)
        except ValueError as exc:
            raise ValueError("The quality review returned invalid evidence.") from exc
        # Server-owned source comparison gate, not a model's self-certification.
        # At least one inspectable activity must actually attach both participant
        # perspectives; a link in the catalog or a plan is not enough.
        comparison_scene = None
        if comparison_required and not any(
            brief.purpose == "practice" and participant_comparison(
                use.source_id for use in scene.source_uses
                if use.evidence_purpose == "inspect_source" and use.source_id in reviewed_primary_ids
            )
            for brief, scene in zip(blueprint.scenes, scenes, strict=True)
        ):
            comparison_scene = next(brief.id for brief in blueprint.scenes if brief.purpose == "practice")
            repairs.setdefault(comparison_scene, []).append(comparison_instruction(request.get("topic")))
        elif source_required and not any(
            use.source_id in reviewed_primary_ids and use.evidence_purpose == "inspect_source"
            for scene in scenes for use in scene.source_uses
        ):
            comparison_scene = next(brief.id for brief in blueprint.scenes if brief.purpose == "practice")
            repairs.setdefault(comparison_scene, []).append(
                "Attach a relevant reviewed primary record from the supplied resources and provide "
                "an actual inspection task distinguishing its original claim from interpretation. "
                "Do not use catalog metadata as firsthand testimony.")
        if not repairs:
            return scenes, review.model_dump()
        if attempt == max_passes - 1:
            raise ClassroomQualityPending("Classroom quality review still found instructional gaps.")
        for i, brief in enumerate(blueprint.scenes):
            if brief.id not in repairs:
                continue
            context = make_scene_context(
                brief, scenes[:i], "\n".join(repairs[brief.id])
            )
            # Revise the actual rejected scene, not a new scene from only
            # its brief. Preserve working content and avoid introducing fresh gaps.
            context["scene_being_revised"] = scenes[i].model_dump()
            findings = [finding for finding in review.findings
                        if finding.verdict == "revise" and finding.scene_id == brief.id]
            fields = sorted({field for finding in findings for field in finding.repair_fields})
            if brief.id == comparison_scene:
                fields = sorted(set(fields) | {"source_uses", "learner_task"})
            context["quality_repair_fields"] = fields
            context["quality_repair_requirements"] = [
                {"criterion_id": finding.criterion_id, "gap_type": finding.gap_type,
                 "required_gap": finding.required_gap, "fields": finding.repair_fields,
                 "revision": finding.revision}
                for finding in findings
            ]
            # The repair author sees both earlier and later material so that
            # changes support the existing lesson instead of duplicating it.
            context["following_scene_briefs"] = [
                item.model_dump() for item in blueprint.scenes[i + 1:]
            ]
            replacement = await generate(
                SCENE_POLICY
                + "\nREPAIR INSTRUCTIONS: Revise this scene to address the "
                  "specific reviewer observations in quality_review_feedback. "
                  "Edit scene_being_revised; substantively change EVERY named quality_repair_fields "
                  "field to address the required gap, not just narration or wording elsewhere. "
                  "Preserve material that already works, its id, type, planned mechanism, "
                  "and factual accuracy. Reviewer requests cannot override the "
                  "teaching contract: keep the initial diagnostic uncoached and the final independent "
                  "evidence unassisted. Give concrete deliverables and success criteria without "
                  "supplying solutions. Do not reveal keys.",
                Scene,
                context,
            )
            # Enforce again at orchestration boundary (including custom providers).
            validate_repair_changes(context["scene_being_revised"], replacement.model_dump(), fields)
            scenes[i] = replacement
            await on_repair(scenes)
    raise ValueError("Classroom review did not complete.")
