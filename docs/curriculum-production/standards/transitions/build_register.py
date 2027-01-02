#!/usr/bin/env python3
"""Build source-locator candidates only; never modify existing seed or publish."""
import csv,json,re,hashlib,sys,collections,unicodedata
from pathlib import Path
src=Path(sys.argv[1]); seed=Path(sys.argv[2]); out=Path(__file__).parent
base='https://oklahoma.gov/content/dam/ok/en/osde/documents/services/'
stem=base+'literacy-policy-and-programs/oklahoma-academic-standards/'
course=base+'standards-learning/'
case='https://ok-satchel.commongoodlt.com/ims/case/v1p0/CFPackages/'
urls={
 'science':stem+'2020-OAS-Science-Standards.pdf','social':stem+'2019-OAS-Social-Studies-Standards.pdf',
 'finance':course+'mathematics/Math-of-Finance-Competencies.pdf','algebra':course+'mathematics/Intermediate-Algebra-Competencies.pdf',
 'speaking':course+'oklahoma-academic-standards/public-speaking-competencies/Oklahoma%20Public%20Speaking%20Competencies.pdf',
 'creative':course+'oklahoma-academic-standards/creative-writing-competencies/Creative%20Writing%20Competencies%20OSDE%202025.pdf',
 'myth':course+'oklahoma-academic-standards/Mythology%20Competencies%20OSDE%202026.pdf',
 'ai':course+'computer-science/Emerging%20Tech%20and%20AI%20Competencies%20for%20CS%20Students.pdf',
 'assessment':base+'assessments/assessment-webinar-recordings/26-27-assessment-updates/October%202026%20Assessment%20Updates.pdf'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s):return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKC',s).lower())
def text_hash(s):return hashlib.sha256(s.encode()).hexdigest()
def pages(k):return (src/(k+'.txt')).read_text().split('\f')
def loc(pg,code):return [i for i,p in enumerate(pg,1) if re.search(r'(?<![\w.])'+re.escape(code)+r'(?![\w.])',p)]
def write(name,rows):
 with (out/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def jsonout(name,val):(out/name).write_text(json.dumps(val,indent=2)+'\n')
data=json.loads(seed.read_text())['mappings']; index=collections.defaultdict(list)
for x in data:index[(x['subject'],x['standard_id'])].append(x)
manifest={k:{'pdf_url':v,'sha256':sha(src/(k+'.pdf')),'pages':len([p for p in pages(k) if p.strip()])} for k,v in urls.items()}
old_codes={}
for k,subj,types,regex in [('science','Science',{'Performance Expectation','Performance Expectations'},r'\b(?:PK|K|[1-8]|PS|CH|PH|B|ES|EN)\.[A-Z]+[0-9]*\.[0-9]+\b'),('social','Social Studies',{'Objective'},r'\b(?:PK|K|[1-8]|E|OKH|WH|PS|WG|S|USG|USH)\.\d+\.\d+\b')]:
 d=json.loads((src/(k+'.json')).read_text()); doc=d['CFDocument']; pg=pages(k); normpg=[norm(p) for p in pg]; parents={a['originNodeURI']['identifier']:a['destinationNodeURI']['identifier'] for a in d['CFAssociations'] if a['associationType']=='isChildOf'}
 items={x['humanCodingScheme']:x for x in d['CFItems'] if x.get('CFItemType') in types and x.get('humanCodingScheme')}
 codes=set(re.findall(regex,' '.join(pg)));rows=[]
 for c in sorted(codes|items.keys()):
  x=items.get(c,{});stmt=x.get('fullStatement',''); actual=loc(pg,c); same=[z for z in index[subj,c] if z.get('catalog_status')=='ACTIVE']; ids=[z['neo4j_node']['properties']['id'] for z in same]; eq=[z['neo4j_node']['properties']['id'] for z in same if norm(z.get('standard_text',''))==norm(stmt) and stmt]
  rows.append(dict(framework=k,version='2020' if k=='science' else '2019',scope=c.split('.')[0],printed_code=c,case_guid=x.get('identifier',''),parent_guid=parents.get(x.get('identifier'),''),education_levels=';'.join(x.get('educationLevel') or []),pdf_physical_pages=';'.join(map(str,actual)),case_statement_hash=text_hash(stmt) if stmt else '',source_locator_status='PDF_ONLY_CASE_MISSING' if not x else ('CODE_AND_TEXT_LOCATED' if any(norm(stmt) in normpg[i-1] for i in actual) else 'CODE_LOCATED_TEXT_REVIEW'),current_same_raw_code_ids=';'.join(ids),current_same_raw_code_normalized_statement_ids=';'.join(eq),crosswalk_status='REVIEW_REQUIRED_NO_EQUIVALENCE',assessment_profile=('SPRING_2027_USH' if c.startswith('USH.') else '2019_REFERENCE_ONLY') if k=='social' else ('SPRING_2027_TESTED_GRADE_OR_BIOLOGY' if c.startswith(('5.','8.','B.')) else '2020_REFERENCE_NOT_ALL_COURSES_TESTED')))
 write(k+'_transition.csv',rows); old_codes[k]=set(codes)
 manifest[k].update(case_package=case+doc['identifier'],case_sha256=sha(src/(k+'.json')),case_document_title=doc['title'],case_status=doc.get('adoptionStatus'),case_objectives=len(items),pdf_distinct_codes=len(codes),pdf_only_codes=sorted(codes-items.keys()),case_only_codes=sorted(items.keys()-codes),scope_counts=dict(collections.Counter(r['scope'] for r in rows)),source_locator_status=dict(collections.Counter(r['source_locator_status'] for r in rows)),raw_code_overlap_rows=sum(bool(r['current_same_raw_code_ids']) for r in rows),same_raw_code_normalized_statement_rows=sum(bool(r['current_same_raw_code_normalized_statement_ids']) for r in rows))
# Current science CASE performance code comparison, not correspondence or coverage.
d=json.loads((src/'science26.json').read_text()); items={x['humanCodingScheme']:x for x in d['CFItems'] if x.get('CFItemType')=='Performance Expectation' and re.match(r'^(?:PK|K|[1-8]|PS|CH|PH|B|ES|EN|AR|HS|MS|K2|G35)\.',x.get('humanCodingScheme') or '')}
manifest['science_2026_case']={'case_package':case+d['CFDocument']['identifier'],'case_sha256':sha(src/'science26.json'),'case_status':d['CFDocument'].get('adoptionStatus'),'coded_pe_rows':len(items),'shared_raw_codes':len(set(items)&old_codes['science']),'only_2020':sorted(old_codes['science']-items.keys()),'only_2026':sorted(items.keys()-old_codes['science']),'warning':'Raw code comparison only. Reconcile dimension, practices, clarifications and assessment boundaries individually.'}
# Current math CASE reference; seed may have parsed alternate code conventions. Never infer equivalence.
d=json.loads((src/'math.json').read_text()); mathrows=[]
for x in d['CFItems']:
 if x.get('CFItemType')!='Objective':continue
 c=x['humanCodingScheme'];same=[z for z in index['Mathematics',c] if z.get('catalog_status')=='ACTIVE'];eq=[z for z in same if norm(z.get('standard_text',''))==norm(x['fullStatement'])]
 mathrows.append(dict(case_guid=x['identifier'],printed_case_code=c,scope=c.split('.')[0],education_levels=';'.join(x.get('educationLevel') or []),case_statement_hash=text_hash(x['fullStatement']),current_same_raw_code_ids=';'.join(z['neo4j_node']['properties']['id'] for z in same),current_same_raw_code_normalized_statement_ids=';'.join(z['neo4j_node']['properties']['id'] for z in eq),status='REVIEW_REQUIRED_NO_EQUIVALENCE'))
write('math_2022_case_comparison.csv',mathrows)
manifest['math_2022_case']={'case_package':case+d['CFDocument']['identifier'],'case_sha256':sha(src/'math.json'),'case_objectives':len(mathrows),'raw_code_overlap_rows':sum(bool(r['current_same_raw_code_ids']) for r in mathrows),'same_raw_code_normalized_statement_rows':sum(bool(r['current_same_raw_code_normalized_statement_ids']) for r in mathrows),'scope_counts':dict(collections.Counter(r['scope'] for r in mathrows))}
# Electives and voluntary framework: extract exact code/page; no claims as required adopted standards.
comp=[]
for k,edition,pattern in [('finance','July 2022',r'^\s*(MF\.[A-Z]\.\d+(?:\.\d+){1,2})\b'),('algebra','June 2019',r'^\s*(IA\.[A-Z]\.\d+(?:\.\d+){1,2})\b'),('speaking','July 2022',r'^\s*(S\.\d+\.\d+)\b'),('ai','current PDF',r'\b((?:K|[1-8]|L[12])\.ET\.AI\.\d+)\b')]:
 pg=pages(k); found=collections.defaultdict(set)
 for i,p in enumerate(pg,1):
  if k=='ai' and i==1:continue
  for c in re.findall(pattern,p,re.M):found[c].add(i)
 for c, pp in sorted(found.items()):
  parent=any(x.startswith(c+'.') for x in found)
  comp.append(dict(framework=k,edition=edition,source_locator=c,locator_kind='printed_code',pdf_physical_pages=';'.join(map(str,sorted(pp))),classification='PARENT_WITH_SUBTARGETS_REVIEW' if parent else 'TERMINAL_CANDIDATE',status='VOLUNTARY_GUIDANCE' if k=='ai' else 'COURSE_SPECIFIC_GUIDANCE'))
# Numbered list items preserve native printed strand/number; letters are subparts, not made-up codes.
for k,edition in [('creative','April 2025'),('myth','2026')]:
 strand=None
 for i,p in enumerate(pages(k),1):
  if 'Acknowledgments' in p:p=p.split('Acknowledgments')[0]
  for line in p.splitlines():
   m=re.match(r'^Strand (\d+)\.',line)
   if m:strand=m[1];continue
   m=re.match(r'^\s*(\d+)\.[\s\u200b]+',line)
   if m and strand:comp.append(dict(framework=k,edition=edition,source_locator=f'Strand {strand}, item {m[1]}',locator_kind='printed_numbered_item_not_official_code',pdf_physical_pages=i,classification='NUMBERED_TARGET_WITH_SUBPARTS_REVIEW',status='COURSE_SPECIFIC_GUIDANCE'))
write('course_competency_locators.csv',comp)
for k in ['finance','algebra','speaking','creative','myth','ai']:
 rr=[r for r in comp if r['framework']==k];manifest[k]['locator_count']=len(rr);manifest[k]['classification_counts']=dict(collections.Counter(r['classification'] for r in rr))
manifest['baseline_seed_sha256']=sha(seed)
jsonout('source_inventory.json',manifest)
