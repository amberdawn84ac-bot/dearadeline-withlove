#!/usr/bin/env python3
"""Read-only official CASE/PDF source inventory; no student data, publication, or auto-import.

Requires Python stdlib, curl, pdftotext. Run from any directory:
  python extract_register.py --repo /path/to/dearadeline --source-dir /tmp/arts-src --fetch
  python extract_register.py --repo /path/to/dearadeline --source-dir /tmp/arts-src
The source-dir is a disposable external download cache. Outputs only alongside this script
unless --out is set. Source statements are hashed, not reproduced.
"""
import argparse,csv,hashlib,json,re,subprocess
from collections import Counter,defaultdict
from pathlib import Path
BASE="ba80941e1e8f43a2dd46404860a61cd6e719bf35"
CASE_ROOT="https://ok-satchel.commongoodlt.com/ims/case/v1p0"
PDFS={
"fa":"https://oklahoma.gov/content/dam/ok/en/osde/documents/services/standards-learning/fine-arts/OAS-FA.pdf",
"wl":"https://oklahoma.gov/content/dam/ok/en/osde/documents/services/literacy-policy-and-programs/oklahoma-academic-standards/2022-OAS-World-Languages-Standards.pdf",
"pe":"https://oklahoma.gov/content/dam/ok/en/osde/documents/services/standards-learning/physical-education/2026%20OAS%20Physical%20Education.pdf",
"he":"https://oklahoma.gov/content/dam/ok/en/osde/documents/services/standards-learning/health/2026%20OAS%20Health.pdf"}
PACKAGES={
"dance":("583251d7-132f-4d92-9d65-79ea1c101476","fa",8,29,"CREATIVE_ECONOMY"),
"drama":("b5bafe05-6280-4846-912c-d34bd380d964","fa",31,55,"CREATIVE_ECONOMY"),
"media":("8b505af4-f07f-49a3-8293-3fb6072c7b16","fa",57,59,"CREATIVE_ECONOMY"),
"music":("35afe83a-ea57-4ed9-b30f-7b5a28791c17","fa",61,74,"CREATIVE_ECONOMY"),
"visual":("dd02f223-70f1-448c-b2f7-df7699f847b7","fa",76,89,"CREATIVE_ECONOMY"),
"languages":("699e5861-561a-417c-b621-428631d2a9e3","wl",8,21,"ENGLISH_LITERATURE"),
"pe":("f5ca933c-bc15-489e-9969-b70ecbf431f6","pe",6,35,"HEALTH_NATUROPATHY"),
"health":("c0d4f476-5cbd-4cb6-84d7-f30277d25a8f","he",7,20,"HEALTH_NATUROPATHY")}
def digest(b):return hashlib.sha256(b).hexdigest()
def norm(s):return re.sub(r"[^a-z0-9]","",s.lower())
def code_in(code,page):return bool(re.search(r"(?<![\w.])"+re.escape(code)+r"(?![\d.])",page,re.I))
def leaf_candidate(x,n):return x.get("CFItemType") in {"Objective","Component","Learner Target"} or (n=="health" and not x.get("CFItemType"))
def strip_statement(x,n):
 s=x["fullStatement"]
 if n=="pe":s=re.sub(r"^\*\*.*?\*\*\s*","",s)
 if n=="music" and x.get("CFItemType")=="Component":s=re.sub(r"^\*.*?\*\s*","",s)
 return norm(s)
def fetch(url,path):
 subprocess.run(["curl","-fLsS","--max-time","90",url,"-o",str(path)],check=True)
def source_pages(path):
 return subprocess.check_output(["pdftotext","-raw",str(path),"-"],text=True).split("\f")
def ancestors(item,parents,nodes):
 seen={item["identifier"]};result=[];node=item["identifier"]
 while node in parents and parents[node] in nodes:
  node=parents[node]
  if node in seen:raise ValueError("Cyclic CASE ancestry")
  seen.add(node);result.append(nodes[node])
 return result
def metadata(row,anc,n):
 levels=row.get("educationLevel") or next((a["educationLevel"] for a in anc if a.get("educationLevel")),[])
 levels=[x for x in levels if x]
 if n in {"languages","pe"}:
  kind="Proficiency Level" if n=="languages" else "Grade Band"
  scope=next((a["fullStatement"] for a in anc if a.get("CFItemType")==kind),"")
  if n=="languages":
   benchmark=next((a["fullStatement"] for a in anc if a.get("CFItemType")=="Benchmark Group"),"")
   scope=benchmark+" / "+scope
  return levels,scope
 code=row.get("humanCodingScheme","")
 if n=="music" and code.startswith(("N.","I.","P.","AD.","AC.")):
  scope="Ensemble/Secondary / "+{"N":"Novice","I":"Intermediate","P":"Proficient","AD":"Advanced","AC":"Accomplished"}[code.split(".")[0]]
 elif n in {"dance","drama","visual"} and code.startswith(("I.","II.","III.")):
  scope="High school / "+{"I":"Proficient","II":"Advanced","III":"Accomplished"}[code.split(".")[0]]
 elif n=="media":
  scope="PK–8" if code.startswith("E.") else "9–12"
 else:scope=" / ".join(levels)
 return levels,scope
def main():
 p=argparse.ArgumentParser();p.add_argument("--repo",required=True,type=Path);p.add_argument("--source-dir",required=True,type=Path);p.add_argument("--out",default=Path(__file__).resolve().parent,type=Path);p.add_argument("--fetch",action="store_true");a=p.parse_args()
 a.out.mkdir(parents=True,exist_ok=True);a.source_dir.mkdir(parents=True,exist_ok=True)
 if a.fetch:
  for pdf,url in PDFS.items():fetch(url,a.source_dir/f"oas-{pdf}-current.pdf")
  for n,(guid,*_) in PACKAGES.items():fetch(CASE_ROOT+"/CFPackages/"+guid,a.source_dir/f"case-{n}.json")
 get=lambda f:json.loads(subprocess.check_output(["git","-C",str(a.repo),"show",BASE+":"+f]))
 m=get("adeline-brain/data/seeds/oas_to_8track.json")["mappings"]
 review=get("adeline-brain/data/seeds/standard_progression_review.json")["standards"]
 all_rows={ (i.get("standard_node") or i["neo4j_node"])["properties"]["id"]:i for i in m }
 existing={i["standard_id"]:(ident,i,review[ident]) for ident,i in all_rows.items() if i["subject"]=="Health" and (i.get("source_record") or i["standard_id"]=="5.DM.8.3")}
 pdf_pages={name:source_pages(a.source_dir/f"oas-{name}-current.pdf") for name in PDFS}
 result={"schema":1,"source_index":"https://oklahoma.gov/education/services/standards-learning/oklahoma-academic-standards.html","baseline":BASE,"pdfs":{},"packages":{},"notes":["Objective-level SOURCE INVENTORY only. NO lessons approved or published; proposed track allocation is not verified instructional alignment.","Source statements withheld; CASE GUID plus authoritative PDF locator and raw source hashes permit exact retrieval and independent review.","PE shared PLE cloned CASE records collapse to one PDF scope; level-specific duplicate codes retain distinct GUIDs. PDF placeholder codes excluded explicitly.","Health existing 170 official terminal IDs preserved; CASE-only legacy held. World language levels are proficiency, not a fixed grade."]}
 for key,url in PDFS.items():
  f=a.source_dir/f"oas-{key}-current.pdf"; result["pdfs"][key]={"url":url,"sha256":digest(f.read_bytes()),"pdf_pages":len([x for x in pdf_pages[key] if x.strip()])+(1 if pdf_pages[key][0].strip()=="" else 0)}
 fields=["case_guid","case_code","case_type","parent_case_guid","pdf_pages_1based","pdf_code_locator","grade_levels","scope","proposed_track","terminal_candidate","source_status","existing_id","flags","case_statement_sha256"]
 for n,(guid,pdf,start,end,track) in PACKAGES.items():
  f=a.source_dir/f"case-{n}.json";j=json.loads(f.read_bytes());doc=j["CFDocument"];assert doc["identifier"]==guid and doc["adoptionStatus"]=="Adopted"
  nodes={i["identifier"]:i for i in j["CFItems"]};assert len(nodes)==len(j["CFItems"])
  parents={};children=Counter()
  for edge in j["CFAssociations"]:
   if edge["associationType"]=="isChildOf":
    child=edge["originNodeURI"]["identifier"];parent=edge["destinationNodeURI"]["identifier"]
    if child in parents:raise ValueError("Multiple CASE parents")
    parents[child]=parent;children[parent]+=1
  assert set(parents)==set(nodes)
  pages={k+1:v for k,v in enumerate(pdf_pages[pdf]) if start<=k+1<=end};pn={k:norm(v) for k,v in pages.items()}
  candidates=[i for i in nodes.values() if leaf_candidate(i,n)]
  dups=Counter(i.get("humanCodingScheme") for i in candidates)
  records=[];ple_groups=defaultdict(list);placeholder=[];nonterminal=0
  for x in candidates:
   ident=x["identifier"];code=x.get("humanCodingScheme","");kind=x.get("CFItemType","UNCLASSIFIED") or "UNCLASSIFIED"
   anc=ancestors(x,parents,nodes);levels,scope=metadata(x,anc,n)
   terminal=not children[ident]; flags=[]
   lookup=code; direct=[k for k,v in pages.items() if code and code_in(code,v)]
   stmt=strip_statement(x,n);textpages=[k for k,v in pn.items() if stmt and stmt in v]
   # Music/visual components and PE alphabetic subparts use a PDF parent code.
   if kind=="Component":
    lookup=anc[0].get("humanCodingScheme","")
    direct=[k for k,v in pages.items() if lookup and code_in(lookup,v)]
    flags.append("CASE_COMPONENT_OF_PDF_PARENT")
   if n=="pe" and code and re.search(r"[a-z]$",code):
    lookup=re.sub(r"\.?[a-z]$","",code)
    direct=[k for k,v in pages.items() if code_in(lookup,v)]
    flags.append("CASE_LETTER_SUBPART_OF_PRINTED_CODE")
   # Exact known printed typographical inconsistencies, never silently rewrite.
   alias={"III.D.CN.1.2":"II.D.CN.1.2","2.M.CR.1.4":"2.CR.1.4","I.VA.CHP.1.2":"II.VA.CHP.1.2"}
   aliases=alias.get(lookup) or (lookup.replace(".PR.5.1",".PR.5") if n=="music" and lookup.endswith(".PR.5.1") else None)
   if aliases and not direct:
    lookup=aliases;direct=[k for k,v in pages.items() if code_in(lookup,v)];flags.append("PDF_CODE_DISCREPANCY")
   if n=="languages":
    # CASE constructs the precise learner target code; PDF identifies column/level and letter.
    lookup="CASE code; printed proficiency cell"
    direct=textpages;flags.append("PROFICIENCY_NOT_GRADE")
    if dups[code]>1: flags.append("CASE_DUPLICATE_CODE_DISTINCT_PROFICIENCY")
   elif n=="pe" and code.startswith("PLE."):
    ple_groups[(code,digest(x["fullStatement"].encode()))].append(ident)
    flags.append("PLE_SHARED_PDF_SCOPE_ALIAS")
   elif n=="pe" and dups[code]>1:flags.append("SAME_PRINTED_CODE_DISTINCT_LEVEL")
   elif code and dups[code]>1:flags.append("DUPLICATE_CODE_REVIEW")
   if not terminal:nonterminal+=1;flags.append("NONTERMINAL_PARENT")
   intersect=sorted(set(direct)&set(textpages))
   located=intersect or direct or textpages
   if intersect and not any(v in flags for v in ("PDF_CODE_DISCREPANCY","DUPLICATE_CODE_REVIEW","CASE_DUPLICATE_CODE_DISTINCT_PROFICIENCY")):
    status="CASE_LOCATOR_AND_NORMALIZED_TEXT_MATCH" if n=="languages" else "CODE_AND_NORMALIZED_TEXT_MATCH"
   elif intersect:status="LOCATED_CODE_CONFLICT_REVIEW"
   elif direct:status="CODE_LOCATED_TEXT_REVIEW"
   elif textpages:status="TEXT_LOCATED_CODE_REVIEW"
   else:status="UNLOCATED_HOLD"
   existing_id=""
   if n=="health":
    if code in existing:
     existing_id,old,meta=existing[code]
     if meta["terminal"] and meta["review_status"]=="VERIFIED_IDENTITY":
      sr=old["source_record"];assert sr["sha256"]==result["pdfs"]["he"]["sha256"];assert sr["page"] in direct
      status="EXISTING_PDF_VERIFIED_ID_PRESERVE"
      flags.append("GRADE_BAND_SCOPE_CORRECT")
     else:
      status="CASE_ONLY_EXISTING_LEGACY_HOLD";terminal=False;flags.append("NOT_PRINTED_IN_2026_PDF")
    else:status="HEALTH_NEW_CASE_ID_REVIEW"
   records.append({"case_guid":ident,"case_code":code,"case_type":kind,"parent_case_guid":parents[ident],"pdf_pages_1based":";".join(map(str,located)),"pdf_code_locator":lookup,"grade_levels":";".join(levels),"scope":scope,"proposed_track":track,"terminal_candidate":str(terminal).lower(),"source_status":status,"existing_id":existing_id,"flags":";".join(flags),"case_statement_sha256":digest(x["fullStatement"].encode())})
  if n=="pe":
   # Preserve every GUID in register; assign a shared PDF objective only once.
   byid={r["case_guid"]:r for r in records}; 
   for (code,sha),ids in ple_groups.items():
    g=sorted(ids);rep=byid[g[0]]
    union=sorted({v for ident in g for v in byid[ident]["grade_levels"].split(";")})
    rep["grade_levels"]=";".join(union);rep["scope"]="Shared PK–5" if code.startswith("PLE.PK") else "Shared 6–12"
    for ident in g[1:]:
     row=byid[ident];row["terminal_candidate"]="false";row["flags"]+=";ALIAS_OF:"+g[0];row["source_status"]="SHARED_PLE_ALIAS_NOT_NEW_OBJECTIVE"
   codes={r["case_code"] for r in records if r["case_code"]}
   for page,txt in pages.items():
    for hit in re.finditer(r"(?<![\w.])(?:S[1-4]|PLE)\.[A-Z0-9K-]+(?:\.[A-Z0-9]+){1,3}(?![\w.])",txt):
     code=hit.group()
     if not any(c==code or re.match(re.escape(code)+r"\.?[a-z]$",c) for c in codes):
      marker="DEVELOPMENTAL_PLACEHOLDER_NOT_ASSIGNABLE" if "Developmentally appropriate/emerging" in txt[hit.end():hit.end()+90] else "MISSING_CASE_ENTRY_REVIEW"
      placeholder.append({"pdf_code":code,"pdf_page":page,"status":marker})
  # Scope overlap check uses subject-specific source code; exact baseline code collision flagged.
  if n!="health":
   for r in records:
    exact=[ident for ident,b in all_rows.items() if b.get("standard_id")==r["case_code"] and r["case_code"]]
    if exact:r["flags"]+=";RAW_CODE_COLLISION:"+",".join(exact)
  records.sort(key=lambda r:(r["scope"],r["case_code"],r["case_guid"]))
  with (a.out/f"{n}_standards.csv").open("w",encoding="utf-8",newline="") as out:
   writer=csv.DictWriter(out,fieldnames=fields);writer.writeheader();writer.writerows(records)
  result["packages"][n]={"document_guid":guid,"case_url":CASE_ROOT+"/CFPackages/"+guid,"title":doc["title"],"adoption_status":doc["adoptionStatus"],"case_sha256":digest(f.read_bytes()),"pdf":pdf,"physical_pdf_pages":[start,end],"all_CASE_nodes":len(nodes),"CASE_node_types":dict(Counter(i.get("CFItemType") or "UNCLASSIFIED" for i in nodes.values())),"register_rows":len(records),"terminal_candidates_including_review_holds":sum(r["terminal_candidate"]=="true" for r in records),"source_status_counts":dict(Counter(r["source_status"] for r in records)),"nonterminal_candidate_parents":nonterminal,"excluded_pdf_placeholders":placeholder,"unmapped_learner_targets":[]}
 (a.out/"source_inventory.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__":main()
