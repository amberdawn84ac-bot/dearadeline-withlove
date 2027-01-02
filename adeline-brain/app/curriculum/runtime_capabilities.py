"""Authoring boundary for the native teaching player, not a roadmap of promises.

The schemas still validate documents and the server still validates learner work.
This catalog tells authoring calls what delivery can actually do and versions
new canonical reuse when that boundary changes. Saved plan-item IDs stay stable.
"""

import hashlib
import json
from typing import get_args

from app.curriculum.classroom import Scene, Simulation, Speech
from app.curriculum.interactive_models import Interaction

CAPABILITY_REVISION = "native-teaching-v8"

_MECHANISMS = {
    "proportional": ("simulation", "Two nonnegative inputs; output is x*y."),
    "rectangle_area": ("simulation", "Side controls and a rectangle; area is x*y."),
    "mixture_fraction": (
        "simulation",
        "Two nonnegative amounts; fraction x/(x+y), nonzero total.",
    ),
    "sorting": (
        "sorting",
        "One category per item, 2–6 categories and 2–12 items; server-checked answers.",
    ),
    "water_heating": (
        "interaction",
        "100 g pure water, ice initially at -20 C at 1 atm; added energy 0–330 kJ, phase fractions and conserved mass. No pressure or substance control.",
    ),
    "energy_ramp": (
        "interaction",
        "Sled released from rest; mass 0.5–10 kg, height 0.5–5 m, descent 0–100%, and 0–80% of released gravitational energy transferred to thermal energy. Shows potential, kinetic, thermal, total energy (J) and speed (m/s). Fixed g=9.8 m/s²; prescribed thermal share, not a friction coefficient or time simulation.",
    ),
    "dc_circuit": (
        "interaction",
        "Two ideal resistors, each 10–100 ohms; ideal 1–12 V DC source; series/parallel wiring and one source-path open/closed switch. Shows equivalent load resistance, source/branch currents, resistor voltage drops and power. Virtual model; no short circuit, real wiring, transients, batteries' internal resistance, or component ratings.",
    ),
    "fraction_compare": (
        "interaction",
        "Two equal-sized wholes, each partitioned into 1–12 equal parts with 0 to denominator shaded; learners adjust both fractions, compare strips and exact equivalent numerators using a common denominator. Only fractions between zero and one.",
    ),
    "mass_balance": (
        "interaction",
        "Baking soda, 5%-by-mass vinegar, reaction progress and open/closed boundary; stoichiometric CO2 and mass accounting. No other reactants.",
    ),
    "diagram": (
        "interaction",
        "2–10 linked nodes with details and labelled edges. Inspect existing nodes; no graph editing or 3D.",
    ),
    "molecule_builder": (
        "interaction",
        "Whole H/O/C counts 0–10 for H2O, CO2 or CH4; composition and remaining atoms, not chemical synthesis.",
    ),
    "air_volume": (
        "interaction",
        "Sealed air, volume 20–100 mL, fixed amount and temperature. Pressure times volume stays constant at 5066.25 kPa·mL. Not a proof of a gas law.",
    ),
    "graph_compare": (
        "interaction",
        "Two labelled series of 2–8 finite numbers. Learner compares one plotted position: A greater, B greater, or the same.",
    ),
    "sequence": (
        "interaction",
        "Order 3–8 steps. Correct positions and reasons stay on the server.",
    ),
    "matching": (
        "interaction",
        "Match 2–6 prompts to existing choices. Correct pairs and reasons stay on the server.",
    ),
    "matter_properties": (
        "interaction",
        "Observable properties for ice_cube, liquid_water, sealed_air, or dry_sand. The menu and answers are code-owned.",
    ),
}


# Decisions are tied to the reasoning the learner must do, not to a subject
# keyword. These are examples for authoring, not a mandatory visual per track.
REPRESENTATION_RECIPES = {
    "CREATION_SCIENCE": {
        "illustration": "A mechanism map linking conditions, processes and effects; a cited field photograph or cross-section for real structures.",
        "reasoning": "Explain a mechanism and distinguish observations from inferred causes.",
        "representations": ["annotated_image", "concept_map", "native_activity", "process", "layer_stack", "table"],
        "task": "Predict, vary one factor in a supported model or real observation, compare results and explain the model's limits.",
        "avoid": "Do not offer a supposed simulation outside a model's actual domain.",
    },
    "HEALTH_NATUROPATHY": {
        "illustration": "A body-system relationship map or cited anatomical plate; label observed structures, distinguish model from clinical evidence.",
        "reasoning": "Compare evidence quality and explain a biological relationship safely.",
        "representations": ["annotated_image", "concept_map", "table", "process", "native_activity", "worked_example"],
        "task": "Compare two supplied claims and their evidence, explain an uncertainty and choose a safe general action in a fictional scenario.",
        "avoid": "No personal diagnosis, dosing, invented trial data or unsupported cure claims.",
    },
    "HOMESTEADING": {
        "illustration": "A schematic soil or seed cross-section, cited plant plate, or map connecting resources, maintenance and outcomes.",
        "reasoning": "Plan a feasible procedure or layout within materials and measurable constraints.",
        "representations": ["annotated_image", "concept_map", "process", "layer_stack", "table", "chart"],
        "task": "Draw or build a feasible plan, measure one result, explain a trade-off and check safety.",
        "avoid": "No dangerous practical procedure, unsafe real wiring or invented equipment.",
    },
    "GOVERNMENT_ECONOMICS": {
        "illustration": "A decision map with explicit actors, incentives, constraints and trade-offs; use declared fictional quantities if needed.",
        "reasoning": "Compare options, trace incentives and evaluate consequences.",
        "representations": ["concept_map", "table", "chart", "process", "worked_example"],
        "task": "Allocate a fixed fictional budget or compare sourced rules, justify a decision and account for the opportunity cost.",
        "avoid": "Label fictional figures as illustrative; do not present them as actual public statistics.",
    },
    "JUSTICE_CHANGEMAKING": {
        "illustration": "An evidence map distinguishing claims, sources, limits and affected perspectives; no invented case records.",
        "reasoning": "Distinguish a claim, supporting evidence, affected perspectives and inference.",
        "representations": ["concept_map", "table", "timeline", "native_activity", "worked_example"],
        "task": "Compare attributed excerpts or a clearly fictional case, make a reasoned recommendation and identify missing evidence.",
        "avoid": "No fabricated testimony, forced agreement or decorative imagery in place of evidence.",
    },
    "DISCIPLESHIP": {
        "illustration": "A map of textual structure distinguishing original text, translation, interpretation and practical application; cite the supplied passage.",
        "reasoning": "Follow textual structure, compare translation choices and separate text from interpretation.",
        "representations": ["concept_map", "table", "process", "native_activity", "worked_example"],
        "task": "Use the supplied passage to justify an interpretation, then explain an application to a different situation.",
        "avoid": "Do not invent original-language quotations or present interpretive traditions as the text itself.",
    },
    "TRUTH_HISTORY": {
        "illustration": "A sourced chronological or evidence map; use an actual supplied historical map or document plate when available, never invented borders.",
        "reasoning": "Establish sequence, source provenance and competing explanations.",
        "representations": ["annotated_image", "concept_map", "timeline", "table", "native_activity", "image"],
        "task": "Compare two sourced accounts, identify agreement and uncertainty, then explain a causal claim using evidence.",
        "avoid": "No uncited dates on timelines; chronological order alone does not establish cause.",
    },
    "ENGLISH_LITERATURE": {
        "illustration": "An argument or story-structure map with relationships supported by an authorized excerpt; do not replace the original reading.",
        "reasoning": "Analyze structure, language, argument or a character's development.",
        "representations": ["concept_map", "table", "process", "native_activity", "worked_example"],
        "task": "Mark features in an authorized excerpt, explain their effect, then compose or analyze a new example independently.",
        "avoid": "Do not invent quotes or use a generic diagram instead of reading the passage.",
    },
    "APPLIED_MATHEMATICS": {
        "illustration": "Equal-whole fraction strips, number lines, or diagrams linking quantities and units; a concept map may support but not replace exact quantitative models.",
        "reasoning": "Connect concrete quantities, visual relationships and symbolic reasoning.",
        "representations": ["concept_map", "number_line", "fraction_area", "native_activity", "chart", "table"],
        "task": "Predict a result, make a representation, justify the invariant or calculation, then solve a fresh case.",
        "avoid": "Do not imply equal partitions when the wholes differ, or omit units and constraints.",
    },
    "CREATIVE_ECONOMY": {
        "illustration": "A design map connecting user needs, prototype decisions, cost and validation; compare measurable alternatives.",
        "reasoning": "Design, evaluate and revise a product under real constraints.",
        "representations": ["concept_map", "table", "process", "chart", "worked_example"],
        "task": "Prototype an original product or pitch, compare alternatives with a rubric or budget and justify a revision.",
        "avoid": "No copied designs or fictitious market research passed off as real.",
    },
}


def authoring_capabilities() -> dict:
    """Return a fresh, JSON-safe description of the installed delivery contract."""
    numeric = set(get_args(Simulation.model_fields["model"].annotation))
    interactions = set(get_args(Interaction.model_fields["kind"].annotation))
    if set(_MECHANISMS) != numeric | interactions | {"sorting"}:
        raise ValueError(
            "Update teaching capability guidance for the schema's mechanisms"
        )
    data = {
        "revision": CAPABILITY_REVISION,
        "representation_selection": {
            "decision_rule": (
                "Choose by the relationship or decision the learner must reason about. Use these "
                "examples across tracks, not a checklist. An alternative worked example is appropriate "
                "when text is the actual object of study, but every track plan needs a meaningful visual explanation. Show labels, units, provenance and a usable "
                "text equivalent; after supported practice require a new independent demonstration."
            ),
            "track_recipes": REPRESENTATION_RECIPES,
        },
        "scene_types": list(get_args(Scene.model_fields["type"].annotation)),
        "mechanisms": [
            {"id": name, "scene_field": field, "behavior": behavior}
            for name, (field, behavior) in _MECHANISMS.items()
        ],
        "delivery": {
            "slide": "Responsive prose and key points with a visual-first reading view when a representation is present. No fixed visual canvas or arbitrary HTML.",
            "representations": {
                "chart": "Signed bars with exact values, full labels, zero baseline and caption units.",
                "table": "Labelled rows and columns with numeric or source comparisons.",
                "layer_stack": "Ordered schematic cross-section, 2–8 layers, thickness not to scale.",
                "number_line": "2–8 named strictly increasing numeric positions, proportionally located; learner can select a marked position.",
                "fraction_area": "Equal-area strip, numerator and denominator 0–12 (denominator >= 1).",
                "process": "2–6 named ordered stages with directional connectors.",
                "timeline": "2–8 chronological source-cited events using integer BCE/CE years; spacing not to scale.",
                "image": "Supplied cited image and meaningful alternative text only.",
                "concept_map": "Central concept with 2–6 authored directional relation, related concept and detail rows; interactive focus and exact accessible labels.",
                "annotated_image": "Exact supplied cited image, with 2–6 feature/observation rows, caption and alt text. Not a coordinate-based overlay or fabricated scientific plate.",
            },
            "project": "Materials, ordered steps and saved text work; no file/audio upload is provided by this player.",
            "quiz": "One single-choice question per scene, with server-side answer and explanation.",
            "sources": "Attached texts, source links and images; distinguish an invitation to inspect the source from exact metadata evidence. A metadata excerpt is never proof the full original was read.",
        },
        "narration": {
            "fields": list(Speech.model_fields),
            "behavior": "Device speech, one part at a time, or the same parts stepped through as text. Pause, resume, stop, and manual continuation. Text remains available.",
            "targets": "speak, focus, annotate, pause, clear, and reveal. Reveal shows a previously hidden visual element by ID. Optional content/activity/task/visual focus. Other target IDs may refer to existing visual elements or diagram nodes. No widget writes into learner trials.",
        },
        "evidence": {
            "activity": "Save prediction before exploration; observations include recorded trials. Server recomputes model outputs.",
            "assessment": "Saved work may be reviewed against supplied curriculum targets. Provider failure must not lose work.",
            "credit": "Existing parent-reviewed course approval only; no automatic credit from generation, scores, clicks or narration.",
        },
        "not_available": [
            "generated_html_or_javascript_execution",
            "fixed_canvas_slide_rendering",
            "generic_game_engine",
            "code_execution",
            "3d_scene_renderer",
            "pre_generated_audio_or_video",
        ],
    }
    # Include shapes as well as prose, so changing supported fields cannot reuse
    # a previously authored canonical under an incompatible new runtime boundary.
    fingerprint_input = {
        "capabilities": data,
        "scene_schema": Scene.model_json_schema(),
    }
    data["fingerprint"] = hashlib.sha256(
        json.dumps(fingerprint_input, sort_keys=True).encode()
    ).hexdigest()[:20]
    return data
