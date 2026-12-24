"""Bounded teacher-side review of the complete generated classroom.

A model opinion is never proof of factual accuracy. Structural checks happen
separately in the classroom authoring contract. Only reviewed classrooms publish.
"""
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.curriculum.classroom import Blueprint, Classroom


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

    @model_validator(mode="after")
    def actionable(self):
        if self.verdict == "revise" and not (self.revision and self.revision.strip()):
            raise ValueError("Failed criteria require a concrete revision instruction.")
        return self


class QualityReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[QualityFinding] = Field(min_length=2, max_length=5)


POLICY = """Critically review this COMPLETE Dear Adeline class against its
own precommitted class_quality_rubric. You are an independent teaching reviewer,
not the lesson's author. Assess every criterion once, citing a real scene ID,
a specific observable strength or defect, and an actionable revision if deficient.
For each verdict choose a scene_evidence_ref from the supplied current
scene_evidence_catalog, from the SAME named scene. The referenced passage must
support your specific observation. If identifying an omission, select the nearest
relevant task or explanation and explain what required element is absent.
The server resolves the reference to exact learner-facing text; do not
generate or paraphrase a quote. Do not repeat a prior review as scene evidence.
Flag generic exposition, unsupported scientific or historical claims, missing
concept explanations, false promises of visual or practical interactions, empty
activities, inaccessible steps, answer leakage, inadequate age differentiation,
and failures to teach before asking for an independent final check.
Use the provided request, learner context, exact curriculum targets and supplied
source metadata to evaluate task fit. Source metadata establishes only what it
actually says, not proof that a linked page was read. Never invent source access
or student work. Flag unsupported specific claims that need verification; basic
established subject explanations do not require invented citations.
On subsequent passes, independently recheck every criterion against the complete
revised class. Consider the preceding review, verify whether the named defects
were actually repaired, and report concrete remaining/new defects, not merely a
preference for alternative wording. Never pass a criterion with a substantive gap.
Rubric descriptions are fixed: never revise them to pass the class.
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
- Independent checks and evidence-producing applications must be independently
  answerable. Require clear deliverables and success criteria (not solutions).
  Do not request worked answers, peer correction, or step-by-step solution hints
  immediately before the learner's independently submitted evidence. Practice
  and family collaboration can occur earlier, or feedback after submission.
- A criterion passes when the applicable substantive teaching requirements are
  met, not only at the rubric's advanced/exemplary level. Do not demand optional
  enhancements as prerequisites for publishing. Do flag actual scientific errors,
  missing required explanations, answer leakage, inaccessible activities and
  inadequate task instructions. Ground each observation in actual scene details.
The previous review is a set of hypotheses, not authoritative findings: inspect
the current scenes before choosing a new verdict. Do not repeat an already
addressed concern without concrete evidence that it remains.
Use only verdict "pass" or "revise" for each finding; for "revise" give a
nonempty concrete revision instruction, otherwise use null. No other verdicts.
Output only JSON. This judgment is a draft quality review, not scientific
verification or evidence of actual student learning."""


def checked_review(review: QualityReview, blueprint: Blueprint) -> dict[str, list[str]]:
    rubric = blueprint.class_quality_rubric
    if rubric is None:
        raise ValueError("A new classroom needs its precommitted quality rubric.")
    return checked_review_ids(
        review, {criterion.id for criterion in rubric.criteria},
        {scene.id for scene in blueprint.scenes},
    )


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

    for name in ("title", "content", "learner_task", "worked_example", "success_criteria",
                 "steps", "family_roles"):
        collect(scene.get(name))
    for action in scene.get("actions") or []:
        collect(action.get("text"))
    question = scene.get("question") or {}
    collect(question.get("prompt"))
    for choice in question.get("choices", []):
        collect(choice.get("label"))
    for element in (scene.get("visual") or {}).get("elements", []):
        for name in ("text", "alt", "labels", "headers", "rows"):
            collect(element.get(name))
    for name in ("prediction_prompt", "observation_prompt"):
        collect((scene.get("interaction") or {}).get(name))
        collect((scene.get("simulation") or {}).get(name))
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

    if blueprint.class_quality_rubric is None:
        return scenes, None  # Old saved classroom only.
    previous_review = None
    for attempt in range(max_passes):
        classroom = Classroom(blueprint=blueprint, scenes=scenes)
        review = await generate(
            POLICY, QualityReview,
            {
                "review_context": review_context or {},
                "previous_review": previous_review,
                "class_quality_rubric": blueprint.class_quality_rubric.model_dump(),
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
            repairs = checked_review(review, blueprint)
        except ValueError as exc:
            raise ValueError("The quality review returned invalid evidence.") from exc
        if not repairs:
            return scenes, review.model_dump()
        previous_review = review.model_dump()
        if attempt == max_passes - 1:
            raise ValueError("Classroom quality review still found instructional gaps.")
        for i, brief in enumerate(blueprint.scenes):
            if brief.id not in repairs:
                continue
            context = make_scene_context(
                brief, scenes[:i], "\n".join(repairs[brief.id])
            )
            # Revise the actual rejected scene, not a new scene from only
            # its brief. Preserve working content and avoid introducing fresh gaps.
            context["scene_being_revised"] = scenes[i].model_dump()
            replacement = await generate(
                SCENE_POLICY
                + "\nREPAIR INSTRUCTIONS: Revise this scene to address the "
                  "specific reviewer observations in quality_review_feedback. "
                  "Edit scene_being_revised; preserve material that already works, its id, type, "
                  "planned mechanism, and factual accuracy. Reviewer requests cannot override the "
                  "teaching contract: keep the initial diagnostic uncoached and the final independent "
                  "evidence unassisted. Give concrete deliverables and success criteria without "
                  "supplying solutions. Do not reveal keys.",
                Scene,
                context,
            )
            scenes[i] = replacement
            await on_repair(scenes)
    raise ValueError("Classroom review did not complete.")
