export type ResourceUsePolicy = 'LINK' | 'ADAPT_WITH_LICENSE_CHECK' | 'OPEN_REUSE';
export type ResourceKind = 'curriculum' | 'game' | 'simulation' | 'primary_sources' | 'coding' | 'reference' | 'dataset' | 'map' | 'virtual_museum' | 'citizen_science';

export interface OpenLearningResource {
  id: string;
  title: string;
  provider: string;
  description: string;
  url: string;
  subjects: string[];
  gradeBands: string[];
  kind: ResourceKind;
  policy: ResourceUsePolicy;
  licenseNote: string;
  missionIdeas: string[];
  featured?: boolean;
}

export const OPEN_LEARNING_RESOURCES: OpenLearningResource[] = [
  { id:'makecode-arcade', title:'MakeCode Arcade', provider:'Microsoft MakeCode', description:'Build playable retro-style games with blocks and code.', url:'https://arcade.makecode.com/', subjects:['Computer Science','Game Design','Math'], gradeBands:['5-8','9-12'], kind:'coding', policy:'LINK', licenseNote:'Link to the live tool. Check licenses before copying lessons, branding, or assets.', missionIdeas:['Build a game with a player, enemy, score, and win condition.','Remix a starter game and explain three changes.','Create a game that models a science or history concept.'], featured:true },
  { id:'loc-primary-sources', title:'Primary Source Sets', provider:'Library of Congress', description:'Historical documents, photographs, newspapers, maps, recordings, and teacher guides.', url:'https://www.loc.gov/programs/teachers/classroom-materials/primary-source-sets/', subjects:['History','Government','Justice','English'], gradeBands:['3-5','6-8','9-12'], kind:'primary_sources', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'Rights vary by item. Prefer Free to Use and Reuse collections and retain source metadata.', missionIdeas:['Build an evidence board using only primary sources.','Compare two contemporary accounts of the same event.','Label what each source proves, suggests, and cannot establish.'], featured:true },
  { id:'loc-free-reuse', title:'Free to Use and Reuse Collections', provider:'Library of Congress', description:'Themed collections the Library identifies as public domain, no-known-copyright, or cleared for public use.', url:'https://www.loc.gov/free-to-use/', subjects:['History','Art','Geography','English','Justice'], gradeBands:['3-5','6-8','9-12'], kind:'primary_sources', policy:'OPEN_REUSE', licenseNote:'The portal is specifically for free-to-use/reuse material, but preserve item rights/source metadata and check any item-specific advisory.', missionIdeas:['Let mission agents select reusable historical art instead of generating fake artifacts.','Create visual evidence decks from photographs and posters.','Build then-and-now comparison missions.'], featured:true },
  { id:'loc-sanborn', title:'Sanborn Fire Insurance Maps', provider:'Library of Congress', description:'Detailed historical city maps showing buildings, materials, streets, industry, and changing communities.', url:'https://www.loc.gov/collections/sanborn-maps/', subjects:['History','Geography','Math','Justice','Economics'], gradeBands:['6-8','9-12'], kind:'map', policy:'OPEN_REUSE', licenseNote:'Library of Congress states its online Sanborn Maps Collection is public domain and free to use and reuse. Credit the Geography and Map Division.', missionIdeas:['Reconstruct a neighborhood and identify how it changed.','Investigate industry, fire risk, housing, and segregation spatially.','Calculate distance, area, density, and land use from a historical map.'], featured:true },
  { id:'national-archives', title:'National Archives + DocsTeach', provider:'U.S. National Archives', description:'Thousands of federal records plus document-analysis tools and interactive primary-source activities.', url:'https://www.archives.gov/education', subjects:['History','Government','Justice','English'], gradeBands:['3-5','6-8','9-12'], kind:'primary_sources', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'Federal records are often public domain, but not every item in NARA custody is automatically unrestricted. Check the exact asset.', missionIdeas:['Justice Center: construct a case from federal records.','Put conflicting records on a timeline and decide what changed.','Use document-analysis prompts as the evidence-room mechanic.'], featured:true },
  { id:'smithsonian-open-access', title:'Smithsonian Open Access', provider:'Smithsonian Institution', description:'Millions of reusable 2D/3D collection objects and data from museums, archives, research centers, and the National Zoo.', url:'https://www.si.edu/openaccess', subjects:['History','Science','Art','Engineering','Nature','Culture'], gradeBands:['K-2','3-5','6-8','9-12'], kind:'virtual_museum', policy:'OPEN_REUSE', licenseNote:'Use only assets marked CC0/Open Access. Third-party rights can still apply.', missionIdeas:['Populate missions with real museum objects instead of decorative clip art.','Create an artifact detective game around a mystery object.','Use downloadable 3D objects in future museum/lab experiences.'], featured:true },
  { id:'smithsonian-learning-lab', title:'Smithsonian Learning Lab', provider:'Smithsonian Institution', description:'Searchable museum resources and educator/student collections for discovery, annotation, and project building.', url:'https://learninglab.si.edu/', subjects:['History','Science','Art','Culture','English'], gradeBands:['K-2','3-5','6-8','9-12'], kind:'virtual_museum', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'CC0-marked assets are open reuse. Other material can carry usage conditions; inspect each asset.', missionIdeas:['Send students on a curated museum scavenger hunt.','Build a collection that argues a historical interpretation.','Compare artifacts from different eras or cultures.'] },
  { id:'nasa-learning', title:'NASA Learning Resources', provider:'NASA', description:'Hands-on STEM activities, interactives, challenges, mission resources, careers, and space science.', url:'https://www.nasa.gov/learning-resources/', subjects:['Astronomy','Physics','Engineering','Earth Science','Computer Science'], gradeBands:['K-2','3-5','6-8','9-12'], kind:'reference', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'NASA material is often broadly usable, but media and third-party content have specific usage rules. Verify the exact asset.', missionIdeas:['Design a habitat under real mission constraints.','Investigate an actual NASA mission and build a briefing.','Use spacecraft engineering problems as Maker Lab contracts.'], featured:true },
  { id:'census-sis', title:'Statistics in Schools', provider:'U.S. Census Bureau', description:'Free K-12 activities using real Census Bureau statistics across math, geography, history, English, and sociology.', url:'https://www.census.gov/schools/', subjects:['Math','Statistics','Geography','History','Economics','Sociology'], gradeBands:['K-2','3-5','6-8','9-12'], kind:'dataset', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'Excellent source of public federal data. Check individual educational assets before republishing worksheets or non-data content.', missionIdeas:['Make students town planners using real population data.','Investigate demographic change instead of answering invented word problems.','Build graphs to test a claim made by an NPC.'], featured:true },
  { id:'zooniverse', title:'Zooniverse Citizen Science', provider:'Zooniverse', description:'Students can contribute to active research projects in astronomy, ecology, history, medicine, and more.', url:'https://www.zooniverse.org/get-involved/educate', subjects:['Science','Astronomy','Biology','Ecology','History','Research'], gradeBands:['6-8','9-12'], kind:'citizen_science', policy:'LINK', licenseNote:'Use as a live external research portal. Project data/assets can have project-specific terms.', missionIdeas:['Complete a real classification milestone and keep a research log.','Compare student classifications and discuss uncertainty.','Earn Researcher progress for contributing to an active science project.'], featured:true },
  { id:'core-knowledge', title:'Core Knowledge Curriculum', provider:'Core Knowledge Foundation', description:'Large free curriculum library for K-8 language arts, history/geography, science, math, music, and more.', url:'https://www.coreknowledge.org/download-free-curriculum/', subjects:['English','History','Geography','Science','Math','Arts'], gradeBands:['K-2','3-5','6-8'], kind:'curriculum', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'Terms differ by publication. Verify the exact resource before adapting or importing.', missionIdeas:['Use the sequence to check mission academic depth.','Use permitted readings as background resources.','Use topic coverage to identify curriculum gaps.'], featured:true },
  { id:'ck12-flexbooks', title:'CK-12 FlexBooks', provider:'CK-12 Foundation', description:'Digital textbooks, interactives, simulations, and practice across middle/high school math and science.', url:'https://www.ck12.org/fbbrowse/', subjects:['Math','Biology','Chemistry','Physics','Earth Science'], gradeBands:['6-8','9-12'], kind:'curriculum', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'Licenses vary by product/version and may include noncommercial restrictions. Verify the exact resource.', missionIdeas:['Use a concept as academic backbone for a game mission.','Send students to an interactive after an in-world problem.','Validate graduation-level rigor.'], featured:true },
  { id:'openstax', title:'OpenStax', provider:'Rice University', description:'Free peer-reviewed textbooks and K-12 resources useful for upper-level academic depth.', url:'https://openstax.org/', subjects:['Math','Science','History','Government','Economics','Writing'], gradeBands:['9-12'], kind:'curriculum', policy:'ADAPT_WITH_LICENSE_CHECK', licenseNote:'Exact licenses differ by book/edition and can include noncommercial/share-alike terms. Store the exact edition license before adaptation.', missionIdeas:['Use chapters as reference depth behind advanced missions.','Map competencies against high-school/college-level concepts.','Offer optional Deep Dive reading.'], featured:true },
  { id:'mission-us', title:'Mission US', provider:'Mission US / WNET', description:'Research-based interactive history games placing students inside major moments in U.S. history.', url:'https://www.mission-us.org/', subjects:['History','Justice','Government','English'], gradeBands:['6-8','9-12'], kind:'game', policy:'LINK', licenseNote:'Use as an external game portal unless a specific resource license permits reuse.', missionIdeas:['Play, then build an evidence timeline in Dear Adeline.','Compare player choices with primary sources.','Identify what the game clarifies and what it cannot prove.'], featured:true },
  { id:'phet', title:'PhET Interactive Simulations', provider:'University of Colorado Boulder', description:'Interactive science and math simulations covering physics, chemistry, earth science, biology, and math.', url:'https://phet.colorado.edu/', subjects:['Physics','Chemistry','Math','Earth Science','Biology'], gradeBands:['3-5','6-8','9-12'], kind:'simulation', policy:'LINK', licenseNote:'Link by default. Current licensing can restrict redistribution/commercial use; verify before embedding.', missionIdeas:['Predict before opening the simulation, then test.','Collect measurements and graph results.','Use a simulation to solve an in-world engineering problem.'], featured:true },
  { id:'geogebra', title:'GeoGebra', provider:'GeoGebra', description:'Interactive geometry, algebra, graphing, statistics, and 3D mathematics tools.', url:'https://www.geogebra.org/', subjects:['Math','Geometry','Algebra','Statistics'], gradeBands:['6-8','9-12'], kind:'simulation', policy:'LINK', licenseNote:'Link rather than embed by default; commercial and redistribution rights differ from free educational use.', missionIdeas:['Survey a virtual site and calculate dimensions.','Model projectile or growth data.','Build geometric constructions as engineering tools.'] },
  { id:'baker-creek', title:'Baker Creek / RareSeeds Articles', provider:'Baker Creek Heirloom Seed Company', description:'Articles on heirloom varieties, seed saving, open pollination, growing methods, and garden history.', url:'https://www.rareseeds.com/blog', subjects:['Gardening','Seed Saving','Botany','Homesteading'], gradeBands:['6-8','9-12'], kind:'reference', policy:'LINK', licenseNote:'Treat current articles as copyrighted unless explicit permission says otherwise. Link and cite; do not republish article text.', missionIdeas:['Research whether a seed is open-pollinated or hybrid.','Compare seed-saving methods before doing the real-world task.','Investigate crop history and plant breeding.'], featured:true },
  { id:'mountain-rose', title:'Mountain Rose Herbs Learning Library', provider:'Mountain Rose Herbs', description:'Articles, recipes, herbal education, sustainable-living material, and the Free Herbalism Project.', url:'https://mountainroseherbs.com/', subjects:['Herbalism','Botany','Homesteading','Sustainable Living'], gradeBands:['6-8','9-12'], kind:'reference', policy:'LINK', licenseNote:'Treat current articles and recipes as copyrighted unless permission is granted. Link and cite rather than copying.', missionIdeas:['Research a plant and compare historical use with modern evidence.','Plan an herb garden around plant needs.','Document a safe household preparation as a portfolio project.'], featured:true },
];

export const RESOURCE_POLICY_LABELS: Record<ResourceUsePolicy, { label: string; short: string }> = {
  LINK: { label: 'Portal only', short: 'Link' },
  ADAPT_WITH_LICENSE_CHECK: { label: 'Check exact license before adapting', short: 'Check license' },
  OPEN_REUSE: { label: 'Open reuse allowed with stated terms', short: 'Open' },
};

export interface LibraryBook {
  id: string; title: string; author: string; year: number; description: string;
  subjects: string[]; gradeBands: string[]; publicDomainUS: boolean;
  sourceUrl: string; readingUrl?: string; coverEmoji: string; notes?: string;
}

export const CURATED_PUBLIC_DOMAIN_BOOKS: LibraryBook[] = [
  { id:'childrens-gardening', title:"The Children's Book of Gardening", author:'Mrs. Alfred Sidgwick and Mrs. Paynter', year:1909, description:'A practical gardening book written for young readers, with period illustrations and hands-on growing advice.', subjects:['Gardening','Botany','Homesteading'], gradeBands:['6-8','9-12'], publicDomainUS:true, sourceUrl:'https://www.gutenberg.org/ebooks/47616', readingUrl:'https://www.gutenberg.org/cache/epub/47616/pg47616-images.html', coverEmoji:'🌱', notes:'Candidate for a Dear Adeline restored/reillustrated edition.' },
  { id:'plants-and-their-children', title:'Plants and Their Children', author:'Frances Theodora Parsons', year:1896, description:'A child-friendly introduction to plant life that can be paired with modern field observations.', subjects:['Botany','Nature Study','Science'], gradeBands:['3-5','6-8'], publicDomainUS:true, sourceUrl:'https://www.gutenberg.org/ebooks/71942', readingUrl:'https://www.gutenberg.org/cache/epub/71942/pg71942-images.html', coverEmoji:'🌿', notes:'Excellent reillustration candidate with modern science annotations.' },
  { id:'book-of-herbs', title:'The Book of Herbs', author:'Rosalind Northcote', year:1903, description:'Historic gardening and herb lore, useful for comparing historical practice with modern botany and evidence.', subjects:['Herbs','Gardening','History of Medicine'], gradeBands:['6-8','9-12'], publicDomainUS:true, sourceUrl:'https://www.gutenberg.org/ebooks/60050', readingUrl:'https://www.gutenberg.org/cache/epub/60050/pg60050-images.html', coverEmoji:'🌿', notes:'Historic health claims must be labeled as historical, not current guidance.' },
  { id:'manual-of-gardening', title:'Manual of Gardening', author:'L. H. Bailey', year:1910, description:'A broad practical guide to home grounds, flowers, fruits, and vegetables.', subjects:['Gardening','Horticulture','Homesteading'], gradeBands:['6-8','9-12'], publicDomainUS:true, sourceUrl:'https://www.gutenberg.org/ebooks/9550', readingUrl:'https://www.gutenberg.org/cache/epub/9550/pg9550-images.html', coverEmoji:'🪴', notes:'Useful for compare-then-and-now gardening missions.' },
  { id:'childs-history-world', title:"A Child's History of the World", author:'V. M. Hillyer', year:1924, description:'An older narrative history that can be used critically, annotated, corrected, and compared with primary sources.', subjects:['World History','Historiography','English'], gradeBands:['6-8'], publicDomainUS:true, sourceUrl:'https://www.gutenberg.org/ebooks/67149', readingUrl:'https://www.gutenberg.org/cache/epub/67149/pg67149-images.html', coverEmoji:'🌍', notes:'Useful partly because students can identify outdated assumptions, omissions, and framing.' },
];

export const OKLAHOMA_HISTORY_PROJECT = {
  title: 'Oklahoma: What the Textbook Left Out',
  status: 'in_development' as const,
  description: 'An original Dear Adeline Oklahoma history book built around primary sources, competing narratives, land, power, money, Indigenous history, labor, race, oil, government, and ordinary people.',
  designPrinciples: [
    'Start with the familiar textbook story, then test it against primary evidence.',
    'Separate what is documented from what is interpretation.',
    'Follow land, money, law, and political power.',
    'Center human stories without flattening people into heroes and villains.',
    'Include Indigenous nations, Freedmen, Black towns, settlers, laborers, women, children, and immigrant communities as historical actors.',
    'Use maps, court records, newspapers, oral histories, photographs, treaties, and government records wherever possible.',
  ],
};

const kiplingTitles = [
  "How the Whale Got His Throat",
  "How the Camel Got His Hump",
  "How the Rhinoceros Got His Skin",
  "How the Leopard Got His Spots",
  "The Elephant’s Child",
  "The Sing-Song of Old Man Kangaroo",
  "The Beginning of the Armadillos",
  "How the First Letter Was Written",
  "How the Alphabet Was Made",
  "The Crab That Played with the Sea",
  "The Cat That Walked by Himself",
  "The Butterfly That Stamped"
]

export const LITTLE_JUST_SO = [4,0,1,2,3,5,6,7,8,9,10,11].map(i=>({
  id:'little-just-so-'+i,
  title:kiplingTitles[i],
  editionTitle:i===4?'How the Elephant Got His Trunk':kiplingTitles[i],
  author:'Rudyard Kipling',
  sourceUrl:'https://www.gutenberg.org/ebooks/2781',
  coverEmoji:['🐋','🐪','🦏','🐆','🐘','🦘','🐾','✉️','🔤','🦀','🐈','🦋'][i]
}))

export function extractStory(body:string,title:string){
  const lines=body.split('\n')
  // The contents list repeats all twelve headings before the stories.
  const headings=lines.map(line=>line.trim().replaceAll("'",'’'))
  const starts=kiplingTitles.map(t=>headings.lastIndexOf(t.toUpperCase()))
  const i=kiplingTitles.indexOf(title)
  if(i<0||starts.some((n,j)=>n<0||(j>0&&n<=starts[j-1])))return ''
  return lines.slice(starts[i]+1,starts[i+1]).join('\n').trim()
}
