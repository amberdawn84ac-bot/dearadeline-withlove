"""Versioned planner display metadata and grade-band starter topic catalog.

This module is data-only; the planner owns prioritization and readiness.
"""
# ── Track metadata ──────────────────────────────────────────────────────────────────────────────

# Which agent handles each track (from CLAUDE.md architecture)
TRACK_AGENT_MAP = {
    "TRUTH_HISTORY": "HistorianAgent",
    "JUSTICE_CHANGEMAKING": "JusticeAgent",
    "CREATION_SCIENCE": "ScienceAgent",
    "HOMESTEADING": "ScienceAgent",
    "DISCIPLESHIP": "DiscipleshipAgent",
    "HEALTH_NATUROPATHY": "ScienceAgent",
    "GOVERNMENT_ECONOMICS": "PracticalAgent",
    "ENGLISH_LITERATURE": "LiteratureAgent",
    "APPLIED_MATHEMATICS": "PracticalAgent",
    "CREATIVE_ECONOMY": "PracticalAgent",
}

TRACK_EMOJI = {
    "TRUTH_HISTORY": "🏗️",
    "CREATION_SCIENCE": "🔬",
    "HOMESTEADING": "🌾",
    "DISCIPLESHIP": "📖",
    "JUSTICE_CHANGEMAKING": "⚖️",
    "HEALTH_NATUROPATHY": "🌿",
    "GOVERNMENT_ECONOMICS": "🏦",
    "ENGLISH_LITERATURE": "📚",
    "APPLIED_MATHEMATICS": "📐",
    "CREATIVE_ECONOMY": "🎨",
}

TRACK_PROGRESSION_DOMAIN = {
    "TRUTH_HISTORY": "history",
    "CREATION_SCIENCE": "science",
    "HOMESTEADING": "homesteading",
    "DISCIPLESHIP": "discipleship",
    "JUSTICE_CHANGEMAKING": "justice",
    "HEALTH_NATUROPATHY": "health",
    "GOVERNMENT_ECONOMICS": "government_economics",
    "ENGLISH_LITERATURE": "literacy",
    "APPLIED_MATHEMATICS": "math",
    "CREATIVE_ECONOMY": "creative_economy",
}

TRACK_DESCRIPTIONS = {
    "TRUTH_HISTORY": "Primary sources from real history",
    "CREATION_SCIENCE": "Hands-on discovery and experiments",
    "HOMESTEADING": "Self-sufficiency and land skills",
    "DISCIPLESHIP": "Scripture study and spiritual growth",
    "JUSTICE_CHANGEMAKING": "Investigating injustice and taking action",
    "HEALTH_NATUROPATHY": "Natural health and body wisdom",
    "GOVERNMENT_ECONOMICS": "How power and money really work",
    "ENGLISH_LITERATURE": "Reading critically and writing boldly",
    "APPLIED_MATHEMATICS": "Math you'll actually use",
    "CREATIVE_ECONOMY": "Making and selling real things",
}

# Map student interests to tracks and topics (from onboarding)
INTEREST_TRACK_MAP = {
    "Gardening": ("HOMESTEADING", [
        ("Starting a Garden", "Planning and planting your first beds"),
        ("Companion Planting", "Which plants help each other grow"),
        ("Soil Health", "Building living soil for better harvests"),
    ]),
    "Chickens": ("HOMESTEADING", [
        ("Raising Chickens", "From chicks to eggs — the basics"),
        ("Chicken Health", "Keeping your flock healthy naturally"),
        ("Egg Production", "Maximizing eggs through the seasons"),
    ]),
    "Coding": ("APPLIED_MATHEMATICS", [
        ("Logic and Algorithms", "Thinking like a programmer"),
        ("Variables and Functions", "Building blocks of code"),
        ("Problem Solving", "Breaking big problems into small steps"),
    ]),
    "Science": ("CREATION_SCIENCE", [
        ("The Scientific Method", "How we discover truth through observation"),
        ("Ecosystems", "How living things depend on each other"),
        ("Weather Patterns", "Understanding the sky above us"),
    ]),
    "History": ("TRUTH_HISTORY", [
        ("Primary Sources", "Reading what people actually wrote"),
        ("Historical Context", "Understanding the world they lived in"),
        ("Cause and Effect", "How events connect across time"),
    ]),
    "Reading": ("ENGLISH_LITERATURE", [
        ("Close Reading", "Finding meaning in every word"),
        ("Author's Purpose", "Why did they write this?"),
        ("Literary Analysis", "Patterns and themes in stories"),
    ]),
    "Art": ("CREATIVE_ECONOMY", [
        ("Finding Your Style", "What makes your art yours?"),
        ("Art as Business", "Turning creativity into income"),
        ("Visual Storytelling", "Communicating through images"),
    ]),
    "Music": ("CREATIVE_ECONOMY", [
        ("Music Theory Basics", "The language of sound"),
        ("Songwriting", "Turning feelings into songs"),
        ("Performance", "Sharing your music with others"),
    ]),
    "Animals": ("CREATION_SCIENCE", [
        ("Animal Behavior", "Why animals do what they do"),
        ("Habitats", "Where creatures live and why"),
        ("Conservation", "Protecting wildlife for the future"),
    ]),
    "Cooking": ("HOMESTEADING", [
        ("Kitchen Chemistry", "The science of cooking"),
        ("Meal Planning", "Feeding a family on a budget"),
        ("Food Preservation", "Making food last longer"),
    ]),
    "Building": ("APPLIED_MATHEMATICS", [
        ("Measurement", "Precision in construction"),
        ("Geometry in Practice", "Angles, shapes, and structures"),
        ("Project Planning", "From blueprint to finished product"),
    ]),
    "Nature": ("CREATION_SCIENCE", [
        ("Field Observation", "Learning to see what's really there"),
        ("Plant Identification", "Knowing what grows around you"),
        ("Seasonal Cycles", "How nature changes through the year"),
    ]),
    "Writing": ("ENGLISH_LITERATURE", [
        ("Finding Your Voice", "Writing that sounds like you"),
        ("Persuasive Writing", "Making your case with words"),
        ("Storytelling", "Crafting narratives that captivate"),
    ]),
    "Business": ("CREATIVE_ECONOMY", [
        ("Entrepreneurship", "Starting something from nothing"),
        ("Marketing Basics", "Getting people to notice"),
        ("Financial Literacy", "Understanding money and value"),
    ]),
    "Faith": ("DISCIPLESHIP", [
        ("Scripture Study", "Going deeper into the Word"),
        ("Prayer Life", "Developing conversation with God"),
        ("Apologetics", "Knowing what you believe and why"),
    ]),
}

# Starter topics differentiated by grade band so every student sees age-appropriate content.
# Used as a fallback when the ZPD knowledge graph has no candidates yet (new students).
STARTER_TOPICS_BY_GRADE: dict[str, dict[str, list[tuple[str, str]]]] = {
    "K-2": {
        "TRUTH_HISTORY": [
            ("My Family's Story", "Interviewing grandparents to record your family's history"),
            ("Community Helpers Then and Now", "How towns and neighborhoods have changed"),
            ("Holidays and Their Meaning", "Why we celebrate and what history is behind each one"),
        ],
        "CREATION_SCIENCE": [
            ("Butterfly Life Cycles", "Watching caterpillars turn into butterflies — step by step"),
            ("Seeds and Growing Things", "Planting seeds and recording what you observe"),
            ("Weather Watch", "Keeping a daily weather journal for one month"),
        ],
        "HOMESTEADING": [
            ("Garden Helpers", "Learning which bugs help the garden and which don't"),
            ("Where Food Comes From", "Tracing your meals back to the farm"),
            ("Baby Animals on the Farm", "How animals are born, fed, and cared for"),
        ],
        "DISCIPLESHIP": [
            ("The Lord's Prayer", "Learning each line and what it means"),
            ("Creation Week", "What God made on each of the seven days"),
            ("Fruit of the Spirit", "What love, joy, peace, and patience look like in real life"),
        ],
        "JUSTICE_CHANGEMAKING": [
            ("Fair and Unfair", "Recognizing when rules help everyone — or only some people"),
            ("Community Problem Solvers", "People who helped make their neighborhood better"),
            ("My Voice Matters", "Learning to speak up kindly for what is right"),
        ],
        "HEALTH_NATUROPATHY": [
            ("How My Body Works", "Learning about bones, muscles, and the heart"),
            ("Foods That Help Us Grow", "Which foods give us energy, strength, and clear thinking"),
            ("Rest and Movement", "Why we need sleep and why we need to play outside"),
        ],
        "GOVERNMENT_ECONOMICS": [
            ("Needs vs. Wants", "Understanding why we cannot have everything at once"),
            ("Earning and Spending", "Setting up a simple lemonade stand and counting the money"),
            ("Leaders in Our Community", "Who makes decisions in our town — and how"),
        ],
        "ENGLISH_LITERATURE": [
            ("My Favorite Story", "Retelling a book in your own words"),
            ("Rhymes and Reasons", "Poetry is just talking with a beat"),
            ("Letter Writing", "Writing a real letter to someone you love"),
        ],
        "APPLIED_MATHEMATICS": [
            ("Counting Money", "Using real coins and dollars to buy and make change"),
            ("Measuring with Rulers", "Hands-on measurement in the kitchen and garden"),
            ("Patterns Everywhere", "Spotting patterns in nature, fabric, and buildings"),
        ],
        "CREATIVE_ECONOMY": [
            ("My First Art Show", "Making artwork and sharing it with the family"),
            ("Simple Crafts to Sell", "Making something by hand and deciding on a fair price"),
            ("Telling Stories with Pictures", "Drawing a comic strip about your day"),
        ],
    },
    "3-5": {
        "TRUTH_HISTORY": [
            ("The Declaration of Independence", "What the founders wrote — and what they meant"),
            ("The Trail of Tears", "Primary sources from those who survived forced removal"),
            ("The American Revolution", "Letters from colonists and loyalists — two different stories"),
        ],
        "CREATION_SCIENCE": [
            ("The Water Cycle", "Hands-on experiments with evaporation, clouds, and rain"),
            ("Ecosystems in Your Backyard", "What lives in the soil, air, and plants right outside"),
            ("Animal Adaptations", "How creatures are designed to thrive in their environment"),
        ],
        "HOMESTEADING": [
            ("Starting a Garden", "Planning beds, choosing varieties, and reading a seed packet"),
            ("Composting Basics", "Turning kitchen scraps into rich garden soil"),
            ("Raising Chickens", "From chicks to eggs — flock health and daily care"),
        ],
        "DISCIPLESHIP": [
            ("The Psalms", "Hebrew poetry and what the words meant in their original context"),
            ("The Sermon on the Mount", "What Jesus taught — and what the crowd would have heard"),
            ("God's Design in Creation", "Seeing the Creator's fingerprints in living things"),
        ],
        "JUSTICE_CHANGEMAKING": [
            ("Children Who Changed History", "Young activists and the lasting impact they made"),
            ("Media Literacy Basics", "Is everything you read online really true?"),
            ("Environmental Stewardship", "Taking care of the land and water God entrusted to us"),
        ],
        "HEALTH_NATUROPATHY": [
            ("Herbal Garden Basics", "Growing and using plants that support everyday health"),
            ("The Immune System", "How your body fights off sickness — without drugs"),
            ("Sleep, Stress, and Health", "Why rest is one of the most powerful medicines"),
        ],
        "GOVERNMENT_ECONOMICS": [
            ("How Local Government Works", "City council, mayors, and where your family has a voice"),
            ("Supply and Demand", "Why some things cost more than others — and who decides"),
            ("Making a Budget", "Dividing money into needs, wants, and savings"),
        ],
        "ENGLISH_LITERATURE": [
            ("Reading Critically", "What is the author asking you to believe?"),
            ("Narrative Voice", "Who is telling the story — and why does it matter?"),
            ("Persuasive Writing", "Making an argument and backing it up with evidence"),
        ],
        "APPLIED_MATHEMATICS": [
            ("Fractions in Real Life", "Cooking, building, and dividing things up fairly"),
            ("Measuring and Building", "Using math to plan and build a real project"),
            ("Budgeting a Project", "Adding up costs before you spend — and adjusting when needed"),
        ],
        "CREATIVE_ECONOMY": [
            ("Pricing Your Work", "What is your time, skill, and materials worth?"),
            ("Making and Selling", "From idea to finished product — and making a profit"),
            ("Design Thinking", "How to solve real problems with creativity"),
        ],
    },
    "6-8": {
        "TRUTH_HISTORY": [
            ("Primary Sources Workshop", "Evaluating documents for bias, context, and reliability"),
            ("The Civil War in Letters", "What soldiers and civilians actually wrote home about"),
            ("Constitutional Amendments", "How and why the founding document has changed over time"),
        ],
        "CREATION_SCIENCE": [
            ("Scientific Method in Action", "Designing and running your own controlled experiment"),
            ("Genetics and Heredity", "Why living things look like their parents — and sometimes don't"),
            ("Earth's Systems", "How geology, the water cycle, and the atmosphere interact"),
        ],
        "HOMESTEADING": [
            ("Soil Science", "Testing and amending your soil for a better harvest"),
            ("Food Preservation", "Canning, fermenting, and dehydrating the harvest"),
            ("Small-Scale Animal Husbandry", "Managing a flock or small herd sustainably"),
        ],
        "DISCIPLESHIP": [
            ("Apologetics Foundations", "Knowing what you believe — and being able to explain why"),
            ("Biblical Worldview", "How Scripture speaks to every area of modern life"),
            ("Church History", "How the faith was tested, preserved, and passed down"),
        ],
        "JUSTICE_CHANGEMAKING": [
            ("Regulatory Capture Explained", "How corporations influence the laws that govern them"),
            ("Civil Rights Documentation", "Reading primary sources from the movement — not the textbook"),
            ("Local Advocacy Project", "Identifying a real problem and taking documented action"),
        ],
        "HEALTH_NATUROPATHY": [
            ("Nutrition Science", "What the food industry funds — and what the research actually shows"),
            ("Herbal Medicine Research", "Evaluating traditional plant remedies with modern evidence"),
            ("Mental Health and Faith", "Anxiety, depression, and a biblical framework for care"),
        ],
        "GOVERNMENT_ECONOMICS": [
            ("How Laws Really Get Made", "Lobbying, campaign money, and the legislative process"),
            ("The Federal Reserve", "Who controls the money supply — and what that means for you"),
            ("Economics of the Household", "Running your family's finances like a business"),
        ],
        "ENGLISH_LITERATURE": [
            ("Literary Analysis", "Finding theme, symbolism, and authorial intent in a real text"),
            ("Research and Citation", "Building an argument from primary sources"),
            ("Rhetoric and Persuasion", "How language is used to shape what people believe"),
        ],
        "APPLIED_MATHEMATICS": [
            ("Algebra in Real Life", "Using equations to solve actual problems around the house"),
            ("Geometry and Design", "Angles, measurements, and building a real structure"),
            ("Statistics and Data", "Reading graphs, polls, and probability with a critical eye"),
        ],
        "CREATIVE_ECONOMY": [
            ("Building a Brand", "What makes a business stand out — and why people trust it"),
            ("Portfolio Development", "Documenting your creative work professionally"),
            ("Entrepreneurship Basics", "Starting something from nothing — the first steps"),
        ],
    },
    "9-12": {
        "TRUTH_HISTORY": [
            ("The Declaration — A Close Read", "Annotating the founding document line by line"),
            ("Reconstruction and Its Collapse", "What primary sources reveal about post-war America"),
            ("20th Century Foreign Policy", "Declassified documents and geopolitical strategy"),
        ],
        "CREATION_SCIENCE": [
            ("Origins Debate", "Evaluating evolutionary and creation science arguments from primary literature"),
            ("Advanced Biology", "Cell biology, genetics, and biochemistry for the serious student"),
            ("Environmental Chemistry", "How pollutants move through ecosystems — and who regulates them"),
        ],
        "HOMESTEADING": [
            ("Farm Business Planning", "From acreage to income — building a sustainable homestead"),
            ("Advanced Food Preservation", "Fermentation science, lacto-fermentation, and shelf-life chemistry"),
            ("Permaculture Design", "Designing land for maximum yield and long-term sustainability"),
        ],
        "DISCIPLESHIP": [
            ("Systematic Theology", "Core doctrines and their biblical foundations — in your own words"),
            ("Cultural Apologetics", "Engaging the secular world with grace, truth, and evidence"),
            ("Vocational Calling", "How faith shapes career, family, and life purpose"),
        ],
        "JUSTICE_CHANGEMAKING": [
            ("Power-Capture Tactics", "Regulatory, legislative, and narrative capture — and how changemakers respond"),
            ("Investigative Research Methods", "FOIA requests, lobbying records, and follow-the-money analysis"),
            ("Changemaker Portfolio", "Documenting actions taken, not essays written — for a real audience"),
        ],
        "HEALTH_NATUROPATHY": [
            ("Clinical Nutrition", "Evidence-based natural health — reading the actual studies"),
            ("Functional Medicine Overview", "Root causes vs. symptom management — a framework for health"),
            ("Community Health Advocacy", "Applying health knowledge to serve and educate others"),
        ],
        "GOVERNMENT_ECONOMICS": [
            ("Austrian Economics", "Sound money, free markets, and individual liberty — the theoretical foundation"),
            ("Constitutional Law", "How the courts have interpreted — and sometimes ignored — the founding document"),
            ("Entrepreneurship and the Market", "Building a business within a real economic framework"),
        ],
        "ENGLISH_LITERATURE": [
            ("Advanced Rhetoric", "The art of persuasion from Aristotle to modern political speech"),
            ("American Literature Survey", "Primary texts from the founding era to the 20th century"),
            ("Senior Thesis Writing", "Research, argument structure, and academic writing for publication"),
        ],
        "APPLIED_MATHEMATICS": [
            ("Pre-Calculus Concepts", "Functions, limits, and the language of higher mathematics"),
            ("Financial Mathematics", "Interest, compound growth, investment, and real-world money management"),
            ("Statistics for Research", "Using data to answer real questions — and spotting manipulation"),
        ],
        "CREATIVE_ECONOMY": [
            ("Business Plan Development", "Turning a creative idea into a viable enterprise — with numbers"),
            ("Visual Communication", "Design principles for marketing, branding, and public communication"),
            ("Creative Portfolio for College", "Documenting work for admissions, employment, or clients"),
        ],
    },
}
