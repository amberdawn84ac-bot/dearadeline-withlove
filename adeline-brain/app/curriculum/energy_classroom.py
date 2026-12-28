"""Original multi-age energy reference lesson; no provider generation required."""
from app.curriculum.classroom import Blueprint, Classroom, Scene, SceneBrief, TeachingDesign
from app.curriculum.classroom_quality import validate_teaching_plan, validate_teaching_scene
from app.curriculum.runtime_capabilities import authoring_capabilities
from app.schemas.api_models import Track

ENERGY_ITEM = "reference-energy-ramp"
ENERGY_TITLE = "Energy lab: where does the energy go?"


def energy_classroom() -> Classroom:
    scenes = [
        Scene(
            id="predict-energy", title="Where does the motion come from?", type="quiz",
            content="A sled sits at the top of a hill, then slides down from rest. Imagine the sled moving faster as it descends.",
            actions=[{"role_id": "adeline", "kind": "pause", "text": "Make your first prediction. We will test the idea next."}],
            learner_task="Choose an explanation for the sled's motion.",
            success_criteria=["Connect the change in height with a change in motion."],
            family_roles={
                "elementary": "Describe what the sled does as it moves downhill.",
                "middle": "Predict how the sled gets energy of motion.",
                "high_school": "Identify an energy store that changes with height.",
            },
            question={
                "prompt": "Which explanation best accounts for the sled speeding up downhill?",
                "choices": [{"id": "new", "label": "Motion creates brand-new energy."},
                            {"id": "transfer", "label": "Gravitational potential energy is transferred into kinetic energy."},
                            {"id": "gone", "label": "Energy disappears as the sled travels."}],
                "answer": "transfer",
                "explanation": "As the sled and Earth move closer, gravitational potential energy decreases. Some becomes energy of motion; some may be transferred to thermal energy.",
            },
        ),
        Scene(
            id="energy-account", title="Account for the same energy", type="slide",
            content="Gravitational potential energy depends on mass and height above a chosen zero. Kinetic energy depends on mass and speed. A sliding sled and track may warm as energy is transferred to thermal energy. Count all three in the sled–Earth–track system.",
            key_points=["Potential energy = mass × gravity × height.", "Kinetic energy = half the mass × speed squared.", "Energy can change form without being created or destroyed."],
            visual={
                "reading": "Each chart accounts for the same 39.2 J. The 2 kg sled starts 2 m above the bottom, at rest. Halfway down, with no thermal transfer, half its initial energy is potential and half is kinetic.",
                "elements": [
                    {"id": "top", "type": "chart", "text": "At the top (J)",
                     "alt": "All 39.2 joules are gravitational potential; kinetic and thermal are zero.",
                     "labels": ["Potential", "Kinetic", "Thermal", "Total"], "values": [39.2, 0, 0, 39.2]},
                    {"id": "halfway", "type": "chart", "text": "Halfway down, no thermal transfer (J)",
                     "alt": "Potential and kinetic each hold 19.6 joules; thermal is zero and total remains 39.2 joules.",
                     "labels": ["Potential", "Kinetic", "Thermal", "Total"], "values": [19.6, 19.6, 0, 39.2]},
                ],
            },
            actions=[
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "top",
                 "text": "At release the sled is at rest. There is no kinetic energy yet."},
                {"role_id": "adeline", "kind": "focus", "focus": "visual", "target_id": "halfway",
                 "text": "Compare the potential and kinetic bars. Their sum has not changed."},
            ],
            learner_task="Explain which store decreases, which increases, and what stays constant.",
            success_criteria=["Explain conservation using the visible quantities."],
            family_roles={
                "elementary": "Point to the energy bars that changed and the total that stayed the same.",
                "middle": "Add the potential, kinetic and thermal values at each position.",
                "high_school": "Calculate the initial energy from mgh and explain the system boundary.",
            },
        ),
        Scene(
            id="sled-lab", title="Investigate the energy budget", type="interactive",
            content="Test how descent and thermal transfer change the energy budget. The model assumes a sled released from rest and assigns a chosen share of released gravitational energy to heating the sled and track.",
            interaction={
                "kind": "energy_ramp",
                "prediction_prompt": "With the same mass and starting height, what will change if more released energy becomes thermal instead of kinetic?",
                "observation_prompt": "Compare two trials at the same descent, mass and release height, changing only the thermal share. Explain what changed and what remained constant.",
            },
            actions=[{"role_id": "adeline", "focus": "activity", "kind": "pause",
                      "text": "Save a prediction first. Then record two results so you can compare the same conditions."}],
            learner_task="Record two controlled trials and explain the difference in kinetic and thermal energy.",
            success_criteria=["Use saved trial values to explain the energy transfers."],
            family_roles={
                "elementary": "Move the sled and describe which energy bars grow or shrink.",
                "middle": "Hold mass and height constant and compare two thermal share settings.",
                "high_school": "Use the energy values to calculate speed and critique the prescribed thermal share assumption.",
            },
        ),
        Scene(
            id="transfer-check", title="A different downhill journey", type="quiz",
            content="Two identical sleds descend from the same height. Both reach the bottom. Sled A transfers more of its released energy to thermal energy than sled B. There are no other energy transfers.",
            actions=[{"role_id": "adeline", "kind": "pause",
                      "text": "Think about the energy budget in this new situation before answering."}],
            learner_task="Choose which sled is moving faster just before the bottom, then justify the difference.",
            success_criteria=["Use conservation to explain a new case with thermal transfer."],
            family_roles={
                "elementary": "Choose the faster sled and explain in your own words.",
                "middle": "Describe how different thermal shares affect kinetic energy.",
                "high_school": "Relate kinetic energy to squared speed and state the assumptions.",
            },
            question={
                "prompt": "Which sled has the greater speed just before reaching the bottom?",
                "choices": [{"id": "a", "label": "Sled A"}, {"id": "b", "label": "Sled B"},
                            {"id": "same", "label": "Both have the same speed"}],
                "answer": "b",
                "explanation": "Both start with the same energy and lose the same gravitational potential energy. B transfers less to thermal energy, leaving more kinetic energy and a greater speed for the same mass.",
            },
        ),
    ]
    purposes = ("independent_attempt", "explain", "practice", "independent_check")
    plan = Blueprint(
        title=ENERGY_TITLE,
        understanding="Energy transfers between stores while the total remains constant for the isolated model system.",
        essential_question="How can we account for energy as a sled descends?",
        demonstration="Compare controlled trials and explain a new downhill situation.",
        integrated_tracks=[Track.CREATION_SCIENCE, Track.APPLIED_MATHEMATICS],
        roster=[
            {"id": "adeline", "name": "Adeline", "role": "teacher", "persona": "Guides prediction and energy accounting."},
            {"id": "lab-partner", "name": "Lab partner", "role": "assistant", "persona": "Encourages controlled comparisons and checks units."},
        ],
        scenes=[
            SceneBrief(
                id=s.id, title=s.title, type=s.type, purpose=purpose,
                objective=s.success_criteria[0], brief=s.content, evidence=s.learner_task,
                mechanism="energy_ramp" if s.interaction else None,
                visual_kind="chart" if purpose == "explain" else None,
                visual_reason="Paired energy accounts make changes in stored energy and the unchanged system total visible." if purpose == "explain" else None,
            )
            for s, purpose in zip(scenes, purposes, strict=True)
        ],
        next_revisit="Investigate power as the rate of energy transfer and compare systems with different time intervals.",
        teaching_design=TeachingDesign(
            approach="workshop",
            rationale="Elicit an initial idea, teach from an energy account, test a controlled change and independently transfer the reasoning.",
            initial_attempt="Explain the increase in motion of a sliding sled.",
            likely_difficulty="A learner might believe thermal energy has disappeared from the system.",
            support="Compare numerical energy stores and then change the thermal share in the native model.",
            independent_check="Compare two sleds at the bottom with different thermal shares.",
            learning_strategy="Define the system, identify its energy stores, and test one change at a time.",
            revisit_adds="Connect energy transferred to the time taken using power.",
        ),
    )
    validate_teaching_plan(plan, authoring_capabilities(), require_visual_plan=True, track=Track.CREATION_SCIENCE.value)
    previous = []
    for brief, scene in zip(plan.scenes, scenes, strict=True):
        validate_teaching_scene(scene, brief.model_dump(), previous, [])
        previous.append(scene.model_dump())
    return Classroom(blueprint=plan, scenes=scenes)
