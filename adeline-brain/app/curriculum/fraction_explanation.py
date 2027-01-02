"""Verified explanation for the narrow equivalent-fraction teaching objective.

The planner still chooses the sequence and the existing independent evidence
allocator owns assessment. Only the first quantitative explanation is composed
from checked mathematical statements and renderer data, never free-form prose.
"""
from app.curriculum.classroom import VISUAL_CONTRACT_REVISION
from app.curriculum.fraction_evidence import fraction_lesson


def verified_fraction_explanation(context):
    if context.get("visual_contract") != VISUAL_CONTRACT_REVISION or not fraction_lesson(context):
        return None
    brief = context.get("requested_scene", {})
    plan = context.get("blueprint", {})
    first = next((item for item in plan.get("scenes", []) if item["purpose"] == "explain"), None)
    if first is None or brief.get("id") != first["id"]:
        return None
    native = brief["type"] == "interactive" and brief.get("mechanism") == "fraction_compare"
    if not native and (brief["type"] != "slide" or brief.get("visual_kind") != "fraction_area"):
        return None
    teacher = next(role["id"] for role in plan["roster"] if role["role"] == "teacher")

    def reveal(target, words):
        return {"role_id": teacher, "kind": "reveal", "focus": "visual",
                "target_id": target, "text": words}

    actions = [
        {"role_id": teacher, "kind": "focus", "focus": "visual", "target_id": "equal-half",
         "text": "Start with one whole strip divided into two equal parts. One part is shaded: 1/2."},
        reveal("equal-fourths", "On an identical strip, subdivide BOTH halves into two equal parts each. Now there are four equal parts, two shaded: 2/4. The shaded length has not changed."),
        reveal("equivalent-point", "Both fractions reach the same point, halfway from zero to one. Different names, same number."),
        {"role_id": teacher, "kind": "speak", "focus": "content",
         "text": "Multiplying both the numerator and denominator by the same positive whole number preserves the fraction's value. Here, multiply both by two."},
    ]
    if native:
        actions.append({"role_id": teacher, "kind": "pause", "focus": "activity",
                        "text": "Predict what will happen if you change the second strip from two fourths to three fourths. Run the comparison and explain what changed."})
    else:
        actions.append({"role_id": teacher, "kind": "pause", "focus": "task",
                        "text": "Now sketch equal-length strips to test the same idea with three fourths and six eighths."})
    interaction = ({"kind": "fraction_compare",
                    "prediction_prompt": "Predict whether the shaded amounts are still equal when you change the second strip from two fourths to three fourths.",
                    "observation_prompt": "Compare the two shaded lengths and explain how the numerical result agrees with the picture. Restore two fourths and check again."}
                   if native else None)
    return {
        "id": brief["id"], "type": brief["type"],
        "title": "Different partitions, same amount",
        "content": ("The denominator counts all equal parts of one whole; the numerator counts the selected parts. "
                    "Equivalent fractions name the same number. Subdividing every equal part into the same number "
                    "of smaller equal parts changes the count, not the amount shaded. Both strips must represent "
                    "equal-sized wholes when comparing physical amounts."),
        "key_points": ["Equal-sized wholes", "Equal partitions within each whole",
                       "Same shaded amount, same position on the number line",
                       "Multiply numerator and denominator by the same positive whole number."],
        "actions": actions,
        "visual": {
            "reading": "The strips have equal total lengths. Their shaded lengths end at the same halfway point on the number line.",
            "elements": [
                {"id": "equal-half", "type": "fraction_area", "text": "1/2",
                 "alt": "One of two equal parts shaded on a whole strip.", "values": [1, 2]},
                {"id": "equal-fourths", "type": "fraction_area", "text": "2/4",
                 "alt": "Two of four equal parts shaded on a strip of the same length; the shading ends halfway.", "values": [2, 4]},
                {"id": "equivalent-point", "type": "number_line", "text": "Same point between zero and one",
                 "alt": "One half and two fourths are the same point halfway between zero and one.",
                 "labels": ["0", "1/2 = 2/4", "1"],
                 "values": [0, 0.5, 1]},
            ],
        },
        "worked_example": ("Draw two identical rectangles. Divide the first into three equal parts and shade one. "
                           "Divide each of its three parts into two equal smaller parts on the second rectangle "
                           "and keep the original shaded region. There are now six equal parts, two shaded. "
                           "The equal area shows 1/3 = 2/6. Numerator and denominator were each multiplied by two."),
        "learner_task": ("Sketch two identical strips showing three fourths and six eighths, mark their shared endpoint, "
                         "and explain why subdivision preserves the value."
                         + (" Use the interactive comparison to test what happens when only the shaded count changes." if native else "")),
        "success_criteria": ["Use identical wholes and equal parts within each whole.",
                             "Explain the unchanged shaded amount and same multiplication factor."],
        "family_roles": {
            "elementary": "Draw or fold two equal-length strips into fourths and eighths. Shade equal lengths and point to their common endpoint.",
            "middle": "Label fourths and eighths on equal strips; write the multiplication of both numerator and denominator and explain why the value stays unchanged.",
            "high_school": "Using a/b with a positive denominator, prove that multiplying numerator and denominator by the same positive integer preserves the quotient. Explain why equal fraction values need not mean equal physical amounts if wholes differ.",
        },
        "interaction": interaction,
    }
