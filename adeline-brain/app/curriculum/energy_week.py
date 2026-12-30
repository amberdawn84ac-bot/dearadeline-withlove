"""Original open-and-go energy and winter teaching pack.

The readings are original explanations, not quotations from unavailable books.
Experiments produce their own data; sample numbers are labeled examples.
"""
import re


def grade_number(label):
    match = re.fullmatch(r"(?:grade\s*)?(\d{1,2})(?:st|nd|rd|th)?(?:\s+grade)?", label.strip().lower())
    if match:
        return max(0, min(12, int(match[1])))
    return 0


def build_energy_week(grades):
    from app.services.weekly_planning import TeachingDay, WeekDraft
    from app.api.unit_maps import Lane, OpenGoGuide

    days = []
    def make(number, title, question, understanding, evidence, reference, faith, opening,
             reading, materials, steps, together):
        lanes, keys = [], []
        for grade in grades:
            g = grade_number(grade)
            if number == 1:
                check = "Name something that moves, something that gets warm, and something that gives light."
                if g <= 5:
                    teach = "Energy can be stored or transferred. A moving ball has kinetic energy, sunlight carries energy, and food stores chemical energy. Grass uses the energy in sunlight to make sugars; a horse can use energy in food to move and stay warm."
                    task = f"Draw a four-step sun-to-horse energy journey; label the arrows and add {g+1} household examples of energy transfers."
                    key = "Sunlight → photosynthesis in grass → chemical energy in food → movement and thermal energy in the horse. Energy is transferred, not made by the horse. Household examples must name an input and output."
                elif g <= 8:
                    teach = "Photosynthesis uses energy from sunlight to build sugar from carbon dioxide and water. Cellular respiration transfers chemical energy to ATP and releases heat. A flashlight transfers chemical energy in a battery to electrical energy, light and heat."
                    task = f"Make a system diagram tracing energy through grass, a horse, and a battery-powered flashlight. Explain {g-3} transformations or transfers, naming the source, receiver and useful output."
                    key = "Grass stores chemical energy from sunlight; a horse uses chemical energy in food through cellular respiration, with motion and thermal outputs. Battery chemical → electrical → light/heat. Distinguish transfer from transformation."
                else:
                    teach = "Energy is conserved within an isolated system. Chemical energy released in metabolism can support muscular work, cellular maintenance and thermal transfer. A system boundary matters: energy that leaves as infrared radiation or heat has not vanished."
                    task = f"Analyze a hypothetical horse-and-environment system receiving {g*100} energy units from food, of which {g*25} become mechanical work and {g*15} are retained in stored chemical energy. Account for the remaining energy and explain why real physiology is more complex."
                    key = f"Remaining {g*60} units account for thermal transfer and other energy outputs under the simplified assumption; this is not a measured horse metabolism. A correct boundary includes all outputs and storage changes."
                hint = "Trace the energy across the boundary rather than saying the object makes energy."
                proof = "Explain a new device or living example independently, naming an energy source, pathway and destination."
            elif number == 2:
                check = "Why does a blanket feel warm even though it contains no heater?"
                if g <= 5:
                    teach = "Heat moves from warmer objects toward cooler surroundings. Insulation slows that movement. If a cup starts at 100°F and ends at 80°F, it lost 20°F in temperature; a cup with a smaller drop cooled less."
                    start, end = 100+g, 80+g//2
                    task = f"Record two actual temperature readings for each cup and compare the drops. Practice: a cup starts at {start}°F and ends at {end}°F. Calculate its temperature change and explain which measured cup retained warmth best."
                    key = f"Example drop = {start-end}°F. For measured cups use initial minus final; smallest loss suggests strongest insulation under those conditions, not a universal winner."
                elif g <= 8:
                    teach = "A time-temperature graph shows how quickly a cup cools. Average cooling rate equals temperature decrease divided by elapsed minutes; a 12°C drop over 30 minutes is 0.4°C per minute. Compare only trials with similar starting conditions."
                    drop = g+6
                    task = f"Graph all four actual trials, label axes and compare average cooling rates. Calculate the example rate when a cup loses {drop}°C in 30 minutes; explain one controlled variable."
                    key = f"Example {drop}/30 = {drop/30:.2f}°C/min, approximately. The graph uses actual measurements; time on x-axis, temperature on y-axis, separate labeled curves. Equal volume or starting temperature is a valid control."
                else:
                    teach = "Conduction transfers energy through contact; convection transports energy through moving fluids; radiation transfers energy electromagnetically. Cooling rate depends on temperature difference and conditions. A constant rate is only a local approximation."
                    start = 40+g
                    task = f"Graph actual temperature curves, calculate average rates for early and late intervals, and critique the design. For an illustrative cup cooling from {start}°C to 30°C over 30 minutes, calculate the average and explain whether it predicts later cooling."
                    key = f"Example ({start}−30)/30 = {(start-30)/30:.2f}°C/min. Rates may slow as the cup approaches room temperature. A valid critique notes leaks, changing ambient temperature, coverage, instrument uncertainty or repetitions."
                hint = "Subtract in the same direction and preserve units. Do not invent missing observations."
                proof = "Use the actual graph or readings to support a conclusion and name a limitation."
            elif number == 3:
                check = "How might wind and rain change the heat loss of a dry animal?"
                if g <= 5:
                    teach = "Wind replaces warmed air near a surface; wet hair can lose insulation and evaporation can carry energy away. A dry, ventilated shelter with a windbreak reduces exposure. A horse still needs safe access to forage and unfrozen water."
                    task = f"Sketch a horse shelter from a safe observation point; label {g+2} useful features, and tell how each protects the animal."
                    key = "Features can include dry footing, roof, windbreak, ventilation, drainage, safe entrance and water access. Accept accurate reasoning about warmth, moisture and safe movement."
                elif g <= 8:
                    teach = "Area equals length times width for a rectangular wall. To compare a design, calculate square footage and estimate material cost. A 10 ft by 6 ft windbreak uses 60 square feet before waste. The family must confirm adult-safe construction requirements."
                    width, height = g+6, 6
                    task = f"Measure or estimate a windbreak area. On paper model a {width} ft × {height} ft wall at $3 per square foot, calculate area and cost, then compare with another design."
                    key = f"Model area {width*height} ft²; base cost ${width*height*3}, excluding labor, fasteners, waste and structural requirements. Real estimates must label measurements and assumptions."
                else:
                    teach = "Energy expenditure in cold conditions varies with coat, acclimation, body condition, wind, moisture and health. Forage digestion contributes heat, but an animal's needs require individualized feeding advice. Engineering designs balance durability, drainage, ventilation, access, cost and animal safety."
                    area, price = 60+g*5, 4
                    task = f"Create two costed paper designs for a dry windbreak. As a worked comparison, use {area} ft² of panel at ${price}/ft² plus 10% waste; compare with a lower-cost alternative and list three assumptions or safety constraints."
                    key = f"Model material subtotal = ${area*price}; with 10% waste = ${area*price*1.1:.2f}. Accept justified trade-offs; no claim that this design is structurally suitable until an adult verifies it. Do not prescribe feed quantities or blanket use from the model."
                hint = "Separate the design's purpose from claims about the horse's individual needs."
                proof = "Defend a shelter feature using a heat-transfer mechanism and a real constraint."
            else:
                check = "Show one piece of evidence from the experiment; what can it and can it not establish?"
                if g <= 5:
                    teach = "A useful guide combines a claim, a reason and an action. For example, keeping bedding dry matters because moisture can increase heat loss. We can explain a principle without claiming our experiment proves everything about a horse."
                    task = f"Create a winter-care picture guide with {g+2} useful actions. Add an oral explanation of why one works and an example of something an adult should check."
                    key = "Each recommendation must have a sound reason. Dry shelter and clean unfrozen water are reasonable; never assume blankets/heaters are universally appropriate. Include adult supervision."
                elif g <= 8:
                    teach = "A strong evidence-based recommendation states what happened, explains why, and gives a qualified next step. Use graphs and measured values, not just your favorite material. Acknowledge a limitation."
                    task = f"Write a one-page family recommendation with {g-4} claims and supporting observations, a graph or area calculation, one limitation and one practical decision."
                    key = "Check that every claim has a real observation or correctly labeled explanation, graph axes/units are present, arithmetic is valid, and the limitation changes the confidence or proposed next step."
                else:
                    teach = "A design defense separates observations, scientific reasoning and assumptions. A plan can be persuasive without overstating uncertain results: quantify cost, justify the design and specify what would invalidate it or require revision."
                    task = f"Prepare an engineering proposal with a system model, actual experiment results, cost comparison, at least {g-6} design constraints, and an independent defense. Explain a new example: why a wet coat in wind can increase cooling."
                    key = "Evaluate the model boundary, empirical support, calculations, constraints, explicit uncertainty and feasible next test. Wetness can reduce insulating trapped air, wind can increase convective loss, and evaporation can transfer energy. Do not claim a precise rate without measurements."
                hint = "Start with evidence, then explain the mechanism, then make a decision."
                proof = "Independently explain why a different warm object cools in wind or moisture and defend one real recommendation."
            lanes.append(Lane(grade=grade, check=check, teach=teach, task=task, hint=hint, proof=proof))
            keys.append(f"Grade {grade}: {key}")
        days.append(TeachingDay(title=title, question=question, understanding=understanding,
            independent_evidence=evidence, guide=OpenGoGuide(opening=opening, reading=reading,
            faith_reference=reference, faith_discussion=faith, materials=materials, steps=steps,
            lanes=lanes, teacher_key=keys, together=together)))

    make(1, "Where does warmth come from?", "Where does energy go from the sun to a living horse?",
         "Energy is transferred between stores and systems; a living organism uses chemical energy in food.",
         "An independently explained energy pathway and a new example.",
         "Genesis 1:3–5, 14–18", "Read from your preferred Everett Fox edition if available. Discuss light, order and seasons; the passage is not a physics textbook.",
         "Rub your palms together briefly. What changed? Look at a sunny patch, a moving object and a cup of warm water. Where could the warmth or movement have come from?",
         """Energy is a way to account for change. A rolling ball can knock another ball into motion. A warm cup can transfer energy to cooler air. Sunlight carries energy across space. A battery stores chemical energy that can be transferred electrically through a flashlight, producing light and warmth.

A plant captures a small part of sunlight's energy through photosynthesis and stores it in sugars. A horse eating grass or hay takes in matter containing chemical energy. Cells transfer some chemical energy into processes that power muscles and keep the body functioning; some energy is transferred to the surroundings as heat. The horse does not create energy from nothing. Think of the animal and its surroundings as connected systems: energy enters, changes storage or form, and leaves. Energy conservation does not mean every form is equally useful for a particular job.""",
         ["A small ball", "Flashlight", "Paper and pencil", "Hay or grass sample (observe only)"],
         ["Ask everyone to predict where the energy comes from before reading.",
          "Read the passage aloud. Pause after each example to name an energy pathway.",
          "Roll a ball toward a second ball; observe rather than invent a measurement.",
          "Draw a shared sun → grass → horse → surroundings diagram, then have each learner complete their own task.",
          "Give each learner a new example to explain without copying the family diagram."],
         "Combine the diagrams into a single energy map for the rest of the week.")
    make(2, "Which materials slow heat loss?", "How do we test insulation fairly?",
         "Heat transfers from warmer to cooler regions; insulation changes the rate, not the source of heat.",
         "Recorded temperatures, an age-appropriate calculation or graph, and a conclusion with a limitation.",
         "Genesis 8:22", "Read the passage and discuss seasonal patterns and wise preparation. Scientific conclusions come from the measured experiment.",
         "Which cup would cool fastest: uncovered, cotton-wrapped, wool-wrapped, or foil-wrapped? Ask everyone to predict and explain.",
         """Thermal energy is associated with the microscopic motion and interactions of particles. Temperature describes how hot or cold something is; it is not the total amount of energy in a sample. Heat is energy transferred because of a temperature difference. Conduction occurs through contact, convection involves moving fluid such as air or water, and radiation travels through electromagnetic waves.

Insulation slows heat transfer. It does not create energy. Trapped air can reduce conduction and convection, and reflective foil may reduce radiative transfer in suitable arrangements. A fair experiment uses equal cups, equal amounts of warm water, similar starting temperatures, equal covering arrangements, and the same room. A single trial can suggest a result but cannot prove that one material is best in all conditions.""",
         ["Four matching cups", "Comfortably warm (not hot) water", "Thermometer", "Cotton, wool and foil", "Timer", "Paper or spreadsheet"],
         ["An adult prepares equal quantities of comfortably warm water in four identical cups; no boiling water.",
          "Use one unwrapped control and cover the others consistently. Keep all cups in the same place.",
          "Record each cup's starting temperature using the same thermometer or matched instruments.",
          "Record temperatures at 0, 5, 10, 15, 20, 25 and 30 minutes, in one chosen unit. If a reading is missed, mark it missing.",
          "Calculate the change or cooling rate, compare curves, then let each learner independently explain a conclusion. Repeat another time if practical."],
         "Save actual results in a family insulation graph, including the methods and limitations.")
    make(3, "Design for winter", "How can a shelter reduce exposure without introducing new hazards?",
         "A shelter design reduces wind and moisture while retaining adequate ventilation, safe access and drainage.",
         "A sketch or costed design defended using heat transfer and real constraints.",
         "Deuteronomy 22:4", "Discuss responsibility toward animals and how knowledge supports practical care.",
         "Look at the horses' shelter from a safe location with an adult. Notice where wind, rain or runoff travel; do not enter damaged structures or handle unsecured horses.",
         """A horse's body continuously exchanges energy with its surroundings. Its coat can trap air, helping slow heat transfer. Wind can replace warmed air near the animal and wetness can reduce insulation. A windbreak, roof and dry footing may reduce exposure while adequate ventilation and safe entrances remain important.

Design is a compromise: a tightly closed shelter may block wind but trap moisture, while a completely exposed space offers little protection. Good designs consider wind direction, rain, drainage, structural safety, animal behavior and cost. A paper model can help a family compare options, but real building and animal-care decisions require an adult to verify the site and the horses' individual needs. Animals need clean accessible water and adequate forage; this investigation is not a ration or veterinary prescription.""",
         ["Notebook", "Pencil", "Tape measure (adult use as needed)", "Calculator", "Optional real material price labels"],
         ["Observe the shelter from a safe area and sketch wind, sun and drainage.",
          "Read the teaching passage aloud and discuss why insulation is not the only design constraint.",
          "List a real constraint such as available space, safe access or rain. Estimate dimensions without climbing or building.",
          "Have each learner propose a design at their level; older learners calculate material estimates with explicit assumptions.",
          "Compare solutions, choosing an adult-verifiable improvement rather than constructing anything today."],
         "Combine the shelter sketches and estimates into a draft winter-readiness design.")
    make(4, "Defend a winter readiness plan", "Which changes can our evidence justify, and what still needs checking?",
         "Scientific decisions combine measured evidence, causal reasoning and explicit uncertainty.",
         "An independent artifact or oral defense, with a fresh transfer example and verified calculations.",
         "Exodus 35:30–35", "Discuss craftsmanship, wisdom, and using skills to benefit living things.",
         "Pick one observation from the cup experiment. If we recommend a shelter improvement, what would make that claim stronger?",
         """Science becomes useful when evidence changes a decision. A graph of cooling cups can tell us how the tested materials performed in one setup. It does not directly measure the temperature of a living horse. We can use the underlying mechanisms of heat transfer to reason about a shelter, while looking for more evidence where uncertainty matters.

A meaningful recommendation follows a chain: make a claim, show the observation that supports it, explain why the mechanism makes sense, and state a limitation. For a proposed design, list assumptions, costs and safety constraints. Different designs may be reasonable if their reasoning is sound. A conclusion can be revised when another test contradicts it; revision is evidence of good reasoning, not failure.""",
         ["Earlier energy diagram", "Actual experiment records", "Shelter sketches", "Calculator", "Notebook"],
         ["Invite each learner to retrieve a fact or explain a concept without looking at notes.",
          "Read the passage aloud and compare an observation with an inference.",
          "Give each learner their independent task and allow appropriate tools without supplying the answer.",
          "Hold a family meeting to combine the strongest recommendations. Challenge unsupported claims respectfully.",
          "Ask a fresh transfer question individually and save each artifact separately. Review with the parent key; do not award credit for merely finishing."],
         "Create one useful family winter-readiness plan and preserve each learner's independent evidence.")
    return WeekDraft(days=days)
