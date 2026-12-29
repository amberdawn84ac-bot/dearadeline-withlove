"""Ready-to-open, multi-age reference labs using the native mechanisms."""
from app.curriculum.classroom import Blueprint, Classroom, Scene, SceneBrief, TeachingDesign
from app.curriculum.classroom_quality import validate_teaching_plan, validate_teaching_scene
from app.curriculum.runtime_capabilities import authoring_capabilities
from app.schemas.api_models import Track

CIRCUIT_ITEM = "reference-electric-circuit"
CIRCUIT_TITLE = "Electric circuits: one path or two?"
EQUIVALENCE_ITEM = "reference-fraction-equivalence"
EQUIVALENCE_TITLE = "Fraction lab: different names, same amount"


def reference_lesson(title, track, tracks, understanding, question, demonstration,
                     revisit, design, scenes):
    purposes = ("independent_attempt", "explain", "practice", "independent_check")
    plan = Blueprint(
        title=title, understanding=understanding, essential_question=question,
        demonstration=demonstration, integrated_tracks=tracks,
        roster=[
            {"id": "adeline", "name": "Adeline", "role": "teacher",
             "persona": "Guides predictions, visual reasoning and careful explanations."},
            {"id": "partner", "name": "Investigation partner", "role": "assistant",
             "persona": "Helps learners compare one controlled change and check the result."},
        ],
        scenes=[
            SceneBrief(
                id=s.id, title=s.title, type=s.type, purpose=purpose,
                objective=s.success_criteria[0], brief=s.content, evidence=s.learner_task,
                mechanism=s.interaction.kind if s.interaction else None,
                visual_kind=s.visual.elements[0].type if purpose == "explain" else None,
                visual_reason="The paired visual representations make the changing quantities and conserved relationships directly comparable." if purpose == "explain" else None,
            )
            for s, purpose in zip(scenes, purposes, strict=True)
        ],
        next_revisit=revisit, teaching_design=TeachingDesign(**design),
    )
    validate_teaching_plan(plan, authoring_capabilities(), require_visual_plan=True, track=track.value)
    previous = []
    for brief, scene in zip(plan.scenes, scenes, strict=True):
        validate_teaching_scene(scene, brief.model_dump(), previous, [])
        previous.append(scene.model_dump())
    return Classroom(blueprint=plan, scenes=scenes)


def quiz(scene_id, title, content, task, criterion, roles, prompt, choices, answer, explanation):
    return Scene(
        id=scene_id, title=title, type="quiz", content=content,
        actions=[{"role_id": "adeline", "kind": "pause",
                  "text": "Choose independently, then explain your reasoning in your own words."}],
        learner_task=task, success_criteria=[criterion], family_roles=roles,
        question={"prompt": prompt, "choices": [{"id": key, "label": label} for key, label in choices],
                  "answer": answer, "explanation": explanation},
    )


def circuit_classroom():
    scenes = [
        quiz(
            "circuit-predict", "Predict what happens when a path opens",
            "Two resistors are connected in a single closed path to an ideal DC source. Imagine the source switch opening.",
            "Predict what happens to current in the resistors.",
            "Connect a complete conducting path with electric current.",
            {"elementary": "Explain whether electricity can flow when the path is broken.",
             "middle": "Predict current in both resistors after the switch opens.",
             "high_school": "Describe the source potential difference and the interrupted current path."},
            "What happens to current in the two resistors when the source switch opens?",
            [("both", "Current stops in both"), ("one", "Current continues in one"), ("same", "Both currents stay the same")],
            "both", "An open source switch interrupts the complete circuit. In this ideal steady-state model neither resistor carries current.",
        ),
        Scene(
            id="circuit-explain", title="One loop or separate branches?", type="slide",
            content="Electric current is the rate of charge flow, voltage is energy transferred per unit charge, and resistance relates voltage to current. In a series loop the same current passes through each resistor. In parallel each branch has the same voltage across it; the branch currents add at the source.",
            key_points=["Ohm's law for an ideal resistor: V = I × R.", "Series resistances add; parallel paths increase total conductance.", "Power transferred is voltage × current."],
            visual={
                "reading": "Both examples use a 6 V ideal source and two 30 Ω resistors. The source current is 100 mA in series, but 400 mA in parallel. The source delivers the same voltage; the arrangement changes equivalent resistance.",
                "elements": [
                    {"id": "circuit-current", "type": "chart", "text": "Series and parallel currents on the same scale (mA)",
                     "alt": "In series the source and each resistor carry 100 milliamps. In parallel both branches carry 200 milliamps; the source carries their sum, 400.",
                     "labels": ["Series: source", "Series: resistor A", "Series: resistor B",
                                "Parallel: source", "Parallel: resistor A", "Parallel: resistor B"],
                     "values": [100, 100, 100, 400, 200, 200]},
                ],
            },
            actions=[
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "circuit-current",
                 "text": "In series the charge flow has just one path. All three currents are equal."},
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "circuit-current",
                 "text": "In parallel the branch currents add at the source. Compare the values on the shared scale."},
            ],
            learner_task="Use the current values to explain the difference between the two arrangements.",
            success_criteria=["Distinguish the series current rule from the parallel branch-current rule."],
            family_roles={
                "elementary": "Point to where the current is the same and where the branches add together.",
                "middle": "Calculate the source current from the values shown in each arrangement.",
                "high_school": "Use Ohm's law to find each equivalent resistance and source power.",
            },
        ),
        Scene(
            id="circuit-lab", title="Change the arrangement", type="interactive",
            content="This virtual investigation uses an ideal source, two fixed resistors and a source switch. No actual wiring is required. Hold the voltage and resistances constant while comparing series and parallel arrangements, then explore the open switch.",
            actions=[{"role_id": "adeline", "kind": "pause", "focus": "activity",
                      "text": "Record your prediction, then compare a series trial with a parallel trial. Only change the arrangement for that comparison."}],
            interaction={
                "kind": "dc_circuit",
                "prediction_prompt": "With voltage and both resistances held constant, what will happen to the current from the source when you change from series to parallel?",
                "observation_prompt": "Compare two trials with identical voltage and resistances in series and parallel. Record the current and power differences. Explain what happens if the source switch opens.",
            },
            learner_task="Save two controlled trials and explain the current and energy-transfer changes.",
            success_criteria=["Use recorded current, voltage or power to justify a comparison."],
            family_roles={
                "elementary": "Switch between the two arrangements and describe where the paths go.",
                "middle": "Record source and branch currents for each arrangement and check the sums.",
                "high_school": "Calculate equivalent resistance and compare calculated source power with resistor power.",
            },
        ),
        quiz(
            "circuit-check", "Transfer the idea to a new circuit",
            "A new ideal 9 V source powers a 30 Ω resistor and a 60 Ω resistor on separate parallel branches. The source switch is closed.",
            "Choose the total source current and justify it from the branches.",
            "Apply the parallel current rule in a different example.",
            {"elementary": "Explain why the current at the source includes both branch currents.",
             "middle": "Add the two branch currents after dividing voltage by resistance.",
             "high_school": "Calculate equivalent resistance and total power as an independent check."},
            "With branch currents of 300 mA and 150 mA, what is the source current?",
            [("300", "300 mA"), ("150", "150 mA"), ("450", "450 mA")],
            "450", "The total source current equals the sum of the two parallel branch currents: 300 mA + 150 mA = 450 mA.",
        ),
    ]
    return reference_lesson(
        CIRCUIT_TITLE, Track.CREATION_SCIENCE, [Track.CREATION_SCIENCE, Track.APPLIED_MATHEMATICS],
        "A complete current path and circuit topology determine how current and energy transfer are distributed.",
        "How does changing the path affect the current?", "Use controlled trials and reason about a new circuit.",
        "Investigate electrical energy transferred over time using power and duration.",
        {"approach": "workshop", "rationale": "Move from path predictions to circuit comparisons, controlled tests and independent transfer.",
         "initial_attempt": "Predict the current after a source switch opens.",
         "likely_difficulty": "Confusing the source current with every branch current, or treating voltage as current.",
         "support": "Compare numerical current accounts and an actual selectable schematic.",
         "independent_check": "Calculate current in a fresh parallel circuit.",
         "learning_strategy": "Identify the paths, hold other inputs constant and check current and power.",
         "revisit_adds": "Use time to calculate energy transferred at a given power."},
        scenes,
    )


def equivalence_classroom():
    scenes = [
        quiz(
            "fraction-predict", "Can different names mean the same amount?",
            "Two identical sheets of paper are folded into equal parts. One is divided into halves, and the other into fourths.",
            "Predict how one half compares with two fourths.",
            "Recognize that partition size matters as well as the number of parts.",
            {"elementary": "Imagine folding each sheet and comparing the shaded paper.",
             "middle": "Explain a prediction without comparing numerators alone.",
             "high_school": "Describe the requirement that the wholes be equal for area comparisons."},
            "Which amount is greater: one half or two fourths?",
            [("half", "1/2"), ("fourths", "2/4"), ("equal", "The same amount")],
            "equal", "One half can be split into two fourths without changing the amount of the whole shaded.",
        ),
        Scene(
            id="fraction-explain", title="Change the partitions, not the amount", type="slide",
            content="Equivalent fractions name the same portion of a whole. Splitting every equal part into the same number of smaller equal parts multiplies the numerator and denominator by the same number; the shaded area stays the same.",
            key_points=["Compare equal-sized wholes.", "Use equal partitions within each whole.", "Equivalent fractions occupy the same position on a number line."],
            visual={
                "reading": "The three strips are equal in total size. One third, two sixths and four twelfths cover the same length because each original third was divided into two, then four, equal smaller parts.",
                "elements": [
                    {"id": "third", "type": "fraction_area", "text": "One third", "alt": "One of three equal parts shaded.", "values": [1, 3]},
                    {"id": "sixths", "type": "fraction_area", "text": "Two sixths", "alt": "Two of six equal parts shaded, extending the same distance as one third.", "values": [2, 6]},
                    {"id": "twelfths", "type": "fraction_area", "text": "Four twelfths", "alt": "Four of twelve equal parts shaded, extending the same distance as one third.", "values": [4, 12]},
                ],
            },
            actions=[
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "third", "text": "Count one of three equal parts."},
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "sixths", "text": "Split each third in two. Two sixths occupy exactly the same amount."},
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "twelfths", "text": "Split each third into four instead. Four twelfths still cover the same amount."},
            ],
            learner_task="Explain why the denominators and numerators change together without changing the fraction.",
            success_criteria=["Justify an equivalent fraction using equal partitions."],
            family_roles={
                "elementary": "Point to the ends of the shaded strips and compare their lengths.",
                "middle": "Write the multiplication that turns 1/3 into 4/12.",
                "high_school": "Explain the multiplicative identity behind multiplying numerator and denominator by the same nonzero integer.",
            },
        ),
        Scene(
            id="fraction-lab", title="Build and compare your own fractions", type="interactive",
            content="Use two equal-sized strips and choose how many parts each whole has, then change how many parts are shaded. The model uses exact common denominators to compare them.",
            actions=[{"role_id": "adeline", "kind": "pause", "focus": "activity",
                      "text": "Make a prediction first. Then build and record an equal pair, followed by a pair with different amounts."}],
            interaction={
                "kind": "fraction_compare",
                "prediction_prompt": "Can you make a fraction with more shaded parts but a smaller total shaded amount? Predict an example.",
                "observation_prompt": "Record an equal pair and an unequal pair. Use the strips or equivalent numerators with the same denominator to explain each comparison.",
            },
            learner_task="Record and explain two comparisons with unequal denominators.",
            success_criteria=["Use exact equivalent fractions or equal-area reasoning to support comparison."],
            family_roles={
                "elementary": "Create two equal amounts with different partitions, then make one bigger.",
                "middle": "Create an equal pair, then compare a different pair using a common denominator.",
                "high_school": "Explain why cross multiplication and equivalent numerators produce the same comparison for positive denominators.",
            },
        ),
        quiz(
            "fraction-check", "Compare a fresh pair",
            "Two equally sized garden beds have different partitions. Three of four equal sections of the first bed are planted. Five of eight equal sections of the second bed are planted.",
            "Choose the greater planted fraction and justify with equivalent eighths.",
            "Compare unlike denominators in a new setting.",
            {"elementary": "Draw two equal-sized strips in fourths and eighths.",
             "middle": "Convert three fourths to eighths and compare.",
             "high_school": "Justify the result with the cross products and the common denominator."},
            "Which fraction is greater?",
            [("a", "3/4"), ("b", "5/8"), ("equal", "They are equal")],
            "a", "Three fourths equals six eighths, so it is greater than five eighths.",
        ),
    ]
    return reference_lesson(
        EQUIVALENCE_TITLE, Track.APPLIED_MATHEMATICS, [Track.APPLIED_MATHEMATICS],
        "Different numerator and denominator pairs can name the same rational quantity.",
        "How do fractions with different partitions compare?", "Build equivalent fractions and compare a new pair exactly.",
        "Extend the same reasoning to addition of fractions with unlike denominators.",
        {"approach": "workshop", "rationale": "Elicit comparison intuitions, teach equivalent partitions, build examples and independently transfer.",
         "initial_attempt": "Compare a familiar half and two fourths.",
         "likely_difficulty": "Assuming a greater numerator always means a greater fraction.",
         "support": "Align two equal-sized strips and compute exact common denominators.",
         "independent_check": "Compare three fourths and five eighths using equivalent fractions.",
         "learning_strategy": "Check equal wholes and common units before comparing counts.",
         "revisit_adds": "Combine fractions after expressing them with equal-sized units."},
        scenes,
    )
