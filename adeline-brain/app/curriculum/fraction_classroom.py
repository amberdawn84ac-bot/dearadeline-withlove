"""Hand-authored, checked reference lesson using the normal classroom player."""
from app.curriculum.classroom import Blueprint, Classroom, Scene, SceneBrief, TeachingDesign
from app.curriculum.classroom_quality import validate_teaching_plan, validate_teaching_scene
from app.curriculum.runtime_capabilities import authoring_capabilities
from app.schemas.api_models import Track

FRACTION_ITEM = "reference-visual-fractions"
FRACTION_TITLE = "Fractions: compare parts of the same whole"
FRACTION_TARGET = "MATHEM_G3_3.N.3.4"


def fraction_classroom() -> Classroom:
    scenes = [
        Scene(
            id="first-comparison", title="Which strip has more?", type="quiz",
            content="Two paper strips are exactly the same size. One shows one third shaded and the other shows two thirds shaded.",
            actions=[{"role_id": "adeline", "kind": "pause", "text": "Choose what you think. You can learn from your first attempt."}],
            learner_task="Choose the fraction with more shaded paper.",
            success_criteria=["Compare portions of the same-sized whole."],
            family_roles={
                "elementary": "Picture the two strips and choose a fraction.",
                "middle": "Choose and give a brief reason in your own words.",
                "high_school": "Choose and identify the assumption about the wholes.",
            },
            question={
                "prompt": "Which strip has more paper shaded?",
                "choices": [{"id": "one", "label": "1/3"}, {"id": "two", "label": "2/3"},
                            {"id": "same", "label": "They have equal shaded amounts"}],
                "answer": "two", "explanation": "The strips have equal thirds, so two of those equal parts cover more than one.",
            },
        ),
        Scene(
            id="same-size-wholes", title="See the fraction, then see its position", type="slide",
            content="A denominator tells how many equal parts make one whole. A numerator counts how many of those parts we have. When two equal-sized wholes are divided into the same number of parts, more parts means a greater fraction.",
            key_points=["Keep the whole the same size.", "Equal denominators mean equal-sized parts of that whole.", "A fraction is a number, not just a drawing."],
            visual={
                "reading": "Compare the shaded areas. Each strip is one equal-sized whole. On the number line, the same fractions are points between zero and one; the greater fraction is farther right.",
                "elements": [
                    {"id": "half", "type": "fraction_area", "text": "Two fourths (2/4)",
                     "alt": "Two of the four equal sections of the whole are shaded.",
                     "values": [2, 4]},
                    {"id": "three-fourths", "type": "fraction_area", "text": "Three fourths (3/4)",
                     "alt": "Three of the four equal sections of an equal-sized whole are shaded.",
                     "values": [3, 4]},
                    {"id": "fourths-line", "type": "number_line", "text": "Fourth marks between 0 and 1",
                     "alt": "The line has four equal intervals. Three fourths lies to the right of two fourths.",
                     "labels": ["Zero", "One fourth", "Two fourths", "Three fourths", "One whole"],
                     "values": [0, 0.25, 0.5, 0.75, 1]},
                ],
            },
            actions=[
                {"role_id": "adeline", "kind": "focus", "target_id": "half", "focus": "visual",
                 "text": "This whole is divided into four equally sized parts. Two are shaded."},
                {"role_id": "adeline", "kind": "focus", "target_id": "three-fourths", "focus": "visual",
                 "text": "The whole has not changed in size. Shade one more fourth and the amount increases."},
                {"role_id": "adeline", "kind": "focus", "target_id": "fourths-line", "focus": "visual",
                 "text": "Select two fourths, then three fourths. Notice which is farther right on the number line."},
            ],
            worked_example="Take two identical trays divided into six equal spaces. Filling four spaces covers more of one tray than filling three spaces of the other because every space has the same area. Four sixths is farther right than three sixths.",
            learner_task="Explain what stayed the same and what changed between the two shaded strips.",
            success_criteria=["Connect the number of equal pieces to the size of the represented fraction."],
            family_roles={
                "elementary": "Point to the two fractions and count their shaded parts.",
                "middle": "Use both the shaded area and the line to explain the comparison.",
                "high_school": "State why the comparison of physical amounts depends on equal-sized wholes.",
            },
        ),
        Scene(
            id="make-sixths", title="Make your own sixths", type="pbl",
            content="Use the same whole to test whether changing the count of shaded unit fractions changes the amount. You can draw instead of cutting paper.",
            actions=[{"role_id": "adeline", "focus": "task", "kind": "pause",
                      "text": "Construct the two strips yourself. Check that the parts are equal before you compare them."}],
            materials=["Paper", "Pencil", "Ruler (or a sheet of grid paper)"],
            steps=["Draw two identical rectangles, each six equal grid squares wide.",
                   "Shade one sixth in the first and five sixths in the second.",
                   "Draw a number line from 0 to 1 divided into six equal intervals. Mark both fractions.",
                   "Compare your drawings and explain how the positions on the line match the shaded areas."],
            learner_task="Save your comparison and how you checked that each sixth was equal.",
            success_criteria=["Show equal partitions and use both representations to support a comparison."],
            family_roles={
                "elementary": "Count the shaded squares and describe which strip has more.",
                "middle": "Explain how a unit fraction is represented by one interval on the line.",
                "high_school": "Explain why unequal partitions would invalidate the area comparison.",
            },
        ),
        Scene(
            id="new-eighths", title="Compare a new pair", type="quiz",
            content="Two garden plots have the same area. Each has eight equal sections. One plot has five eighths planted and the other has three eighths planted.",
            actions=[{"role_id": "adeline", "kind": "pause",
                      "text": "Use a comparison you can justify. Make your own sketch if it helps."}],
            learner_task="Choose independently, then explain how a drawing or number line could justify your choice.",
            success_criteria=["Compare fractions with the same whole in a new context."],
            family_roles={
                "elementary": "Choose the plot with more planted sections.",
                "middle": "Draw a number line to justify your choice.",
                "high_school": "State what would need checking if the plots were actually different sizes.",
            },
            question={
                "prompt": "Which plot has the greater fraction planted?",
                "choices": [{"id": "three", "label": "3/8"}, {"id": "five", "label": "5/8"},
                            {"id": "equal", "label": "The fractions are equal"}],
                "answer": "five", "explanation": "The unit fractions are equal eighths, so five eighths is greater than three eighths. It is farther right on a number line.",
            },
        ),
    ]
    purposes = ("independent_attempt", "explain", "practice", "independent_check")
    plan = Blueprint(
        title=FRACTION_TITLE,
        understanding="Fractions measure quantities of equal unit parts of a whole and can be represented by positions on a number line.",
        essential_question="How can two pictures and a number line show which fraction is greater?",
        demonstration="Represent and compare a fresh pair of fractions from equal-sized wholes.",
        integrated_tracks=[Track.APPLIED_MATHEMATICS],
        roster=[
            {"id": "adeline", "name": "Adeline", "role": "teacher", "persona": "Encourages reasoning from visible equal partitions."},
            {"id": "math-partner", "name": "Math partner", "role": "assistant", "persona": "Checks whether the wholes and unit parts match."},
        ],
        scenes=[
            SceneBrief(
                id=scene.id, title=scene.title, type=scene.type, purpose=purpose,
                objective=scene.success_criteria[0], brief=scene.content, evidence=scene.learner_task,
                visual_kind="fraction_area" if purpose == "explain" else None,
                visual_reason="Equal area partitions show why counting more equal unit fractions gives a greater fraction." if purpose == "explain" else None,
            )
            for scene, purpose in zip(scenes, purposes, strict=True)
        ],
        next_revisit="Compare fractions with unlike denominators by locating equivalent fractions on a number line.",
        teaching_design=TeachingDesign(
            approach="guided_practice",
            rationale="Move from initial comparison to connected area and length representations, then to independent transfer.",
            initial_attempt="Compare two equal strips without hints.",
            likely_difficulty="A learner might compare pieces without considering whether the parts are equal.",
            support="Show equal fourths, then connect the shaded parts to their number-line locations.",
            independent_check="Compare a different pair of eighths in an equal-size garden context.",
            learning_strategy="Check the whole, partition it equally, then compare the shaded quantity.",
            revisit_adds="Use equivalent partitions when denominators are different.",
        ),
    )
    validate_teaching_plan(plan, authoring_capabilities(), require_visual_plan=True, track=Track.APPLIED_MATHEMATICS.value)
    previous = []
    for brief, scene in zip(plan.scenes, scenes, strict=True):
        validate_teaching_scene(scene, brief.model_dump(), previous, [])
        previous.append(scene.model_dump())
    return Classroom(blueprint=plan, scenes=scenes)
