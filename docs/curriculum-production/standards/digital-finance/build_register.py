#!/usr/bin/env python3
"""Build a provisional source-locator register, NOT an approved production seed.
Requires official PDFs + CASE responses, downloaded without executing repo seeders.
No complete standards text is copied; source identifiers and locators, not paraphrases, are the norm.
"""
import argparse, collections as C, hashlib, json, pathlib as P, re, subprocess

BASE="https://oklahoma.gov/content/dam/ok/en/osde/documents/services/literacy-policy-and-programs/oklahoma-academic-standards/"
CASE="https://ok-satchel.commongoodlt.com/ims/case/v1p0/"
FRAMEWORKS={
 "computer_science":{"filename":"2023-OAS-Computer-Science-Standards.pdf","version":"2023","case_id":"6ed690fa-d30a-4f89-82fb-83d2fa840326","title":"Oklahoma Academic Standards for Computer Science"},
 "financial_literacy":{"filename":"2024-OAS-Personal-Financial-literacy-Standards.pdf","version":"2024","title":"Oklahoma Academic Standards for Personal Financial Literacy"},
 "information_literacy":{"filename":"2024-OAS-Information-Literacy-Standards.pdf","version":"2024","title":"Oklahoma Academic Standards for Information Literacy"},
 "education_technology":{"filename":"2016-ISTE-Education-Technology-Standards.pdf","version":"2016","title":"ISTE Standards for Students (OSDE linked PDF)"},
}
PREFIX={"computer_science":"cs","financial_literacy":"pfl","information_literacy":"il","education_technology":"iste"}
TRACKS={"CREATION_SCIENCE","APPLIED_MATHEMATICS","JUSTICE_CHANGEMAKING","GOVERNMENT_ECONOMICS","ENGLISH_LITERATURE","TRUTH_HISTORY","CREATIVE_ECONOMY","DISCIPLESHIP","HEALTH_NATUROPATHY","HOMESTEADING"}

def fingerprint(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def pdf_pages(path):
    return subprocess.check_output(["pdftotext","-layout",str(path),"-"],text=True).split("\f")
def row(framework, locator, kind, pages, scope, track=None, **more):
    return {"framework":framework,"source_version":FRAMEWORKS[framework]["version"],
            "source_locator":locator,"kind":kind,"pdf_pages":pages,"scope":scope,
            "suggested_track":track,"artifact_status":"NOT_AUTHORED",
            "approval":"NOT_REVIEWED","allocation_status":"PROPOSED_ONLY",**more}

def cs_rows(pages,pkg):
    pattern=r'(?<![A-Za-z0-9])(?:K|[1-8]|L[12])\.(?:CS|NI|DA|AP|IC)\.[A-Z]+\.\d{2}(?!\d)'
    codes={}
    for pg,p in enumerate(pages[6:22],7):
        for code in re.findall(pattern,p):
            if code in codes: raise ValueError(f"duplicate CS PDF code {code}")
            codes[code]=pg
    cfi=pkg["CFItems"]
    standards={x["humanCodingScheme"]:x for x in cfi if x["CFItemType"]=="Standard"}
    if len(standards)!=244 or set(codes)!=set(standards): raise ValueError("CS PDF/CASE code mismatch")
    parents={a["originNodeURI"]["identifier"]:a["destinationNodeURI"]["identifier"] for a in pkg["CFAssociations"] if a["associationType"]=="isChildOf"}
    if len(parents)!=len(cfi): raise ValueError("unexpected CASE hierarchy")
    if not all(i["identifier"] in parents for i in cfi): raise ValueError("missing CASE parent")
    child_parent=set(parents.values())
    tracks={"CS":"CREATION_SCIENCE","NI":"CREATION_SCIENCE","DA":"APPLIED_MATHEMATICS","AP":"APPLIED_MATHEMATICS","IC":"JUSTICE_CHANGEMAKING"}
    for item in cfi:
        guid=item["identifier"]; kind=item["CFItemType"]; edu=item["educationLevel"]
        if kind=="Standard":
            code=item["humanCodingScheme"]; level=code.split(".")[0]
            if guid in child_parent: raise ValueError("unexpected child of terminal CS standard")
            yield row("computer_science",code,"TERMINAL",[codes[code]],"SPECIALIZATION" if level=="L2" else "CORE",tracks[code.split(".")[1]],
                      case_guid=guid,case_uri=item["uri"],case_parent_guid=parents[guid],
                      grade_or_level=level,case_education_level=edu,locator_kind="OFFICIAL_PRINTED_CODE",
                      case_text_sha256=hashlib.sha256(item["fullStatement"].strip().encode()).hexdigest())
        else:
            yield row("computer_science",guid,"HEADING",[],"HIERARCHY_ONLY",
                      case_guid=guid,case_uri=item["uri"],case_parent_guid=parents[guid],case_education_level=edu,
                      locator_kind="OFFICIAL_CASE_GUID_UNCODED_HEADING",heading_type=kind)

def pfl_rows(pages):
    current=None; heads={}; objs={}; children={}
    for pg,p in enumerate(pages[3:9],4):
        for l in p.splitlines():
            h=re.match(r'^PFL[ .]+(\d+)\.?\s+The student will',l)
            if h: heads[h.group(1)]=(pg,l.split("The student will")[0].strip())
            m=re.search(r'\bPFL[ .]+(\d+\.\d+)\b',l)
            if m:
                current=m.group(1)
                if current in objs:raise ValueError("duplicate PFL numbered objective")
                objs[current]=(pg,m.group(0))
            a=re.search(r'\s{3,}([A-Z])\.\s+',l)
            if a and a.start(1)>27:
                if current is None or (current,a.group(1)) in children:raise ValueError("PFL misplaced/duplicate letter")
                children[(current,a.group(1))]=pg
    if (len(heads),len(objs),len(children))!=(14,40,58):raise ValueError("unexpected PFL counts")
    for k in heads:
        pg,printed=heads[k]
        yield row("financial_literacy",printed,"HEADING",[pg],"GRADES_7_12",
                  normalized_locator=f"PFL.{k}",locator_kind="OFFICIAL_PRINTED_HEADING")
    for k,(pg,printed) in objs.items():
        letters=sorted([letter for obj,letter in children if obj==k])
        if letters and letters!=list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[:len(letters)]):raise ValueError("noncontiguous PFL letters")
        prefix=k.split(".")[0]; track="JUSTICE_CHANGEMAKING" if prefix=="9" else "GOVERNMENT_ECONOMICS"
        yield row("financial_literacy",printed,"PARENT_WITH_EXPLICIT_SUBCLAUSES" if letters else "TERMINAL",[pg],"GRADES_7_12",track,
                  normalized_locator=f"PFL.{k}",parent_locator=f"PFL.{prefix}",locator_kind="OFFICIAL_PRINTED_NUMBERED_OBJECTIVE",
                  coverage_rule="DIRECT_EVIDENCE_PARENT_DEPTH_AND_ALL_CHILDREN" if letters else "DIRECT_EVIDENCE")
        for letter in letters:
            yield row("financial_literacy",f"{printed}, {letter}.","TERMINAL",[children[(k,letter)]],"GRADES_7_12",track,
                      normalized_locator=f"PFL.{k}.{letter}",parent_locator=f"PFL.{k}",locator_kind="COMPOSED_SOURCE_LOCATOR_NOT_PRINTED_CODE")

def il_rows(pages):
    codes={}
    for pg,p in enumerate(pages[4:9],5):
        for l in p.splitlines():
            m=re.search(r'\b([1-5]\.(?:2|5|8|12)\.\d+)\b',l)
            if m:
                code=m.group(1)
                if code in codes:raise ValueError("duplicate IL code")
                codes[code]=pg
    if len(codes)!=100:raise ValueError("unexpected IL objective count")
    for n in range(1,6):
        yield row("information_literacy",f"Standard {n}","HEADING",[4],"HIERARCHY_ONLY",locator_kind="OFFICIAL_PRINTED_HEADING")
    scope={"2":"PK_2","5":"3_5","8":"6_8","12":"9_12"}
    tracks={"1":"ENGLISH_LITERATURE","2":"TRUTH_HISTORY","3":"TRUTH_HISTORY","4":"TRUTH_HISTORY","5":"ENGLISH_LITERATURE"}
    for code,pg in codes.items():
        s,g,_=code.split(".")
        yield row("information_literacy",code,"TERMINAL",[pg],scope[g],tracks[s],parent_locator=f"Standard {s}",
                  locator_kind="OFFICIAL_PRINTED_CODE",printed_page=pg-1)

def iste_rows(pages):
    # Two-column page format: split at explicit known heading column starts (all 7
    # headings verified). Letters are printed within their own numbered standard.
    descriptors=[(1,1,"Empowered Learner"),(2,1,"Digital Citizen"),(3,1,"Knowledge Constructor"),
                 (4,2,"Innovative Designer"),(5,2,"Computational Thinker"),(6,2,"Creative Communicator"),(7,2,"Global Collaborator")]
    tracks={1:"ENGLISH_LITERATURE",2:"JUSTICE_CHANGEMAKING",3:"TRUTH_HISTORY",4:"CREATIVE_ECONOMY",
            5:"APPLIED_MATHEMATICS",6:"CREATIVE_ECONOMY",7:"GOVERNMENT_ECONOMICS"}
    # An independent count checks that each letter appears three times on PDF
    # page 1 and four times on page 2, with no reliance on CASE 2019 text or identifiers.
    for pg,n in [(1,3),(2,4)]:
        letters=C.Counter(m.group(1) for line in pages[pg-1].splitlines() for m in re.finditer(r'(?:^|\s{2,})([a-d])\.\s+',line))
        if letters!=C.Counter({c:n for c in "abcd"}):raise ValueError(f"unexpected ISTE letter counts: {letters}")
    for num,pg,label in descriptors:
        if not re.search(rf'\b{num}\. {re.escape(label)}\b',pages[pg-1]):raise ValueError("ISTE heading missing")
        yield row("education_technology",f"{num}.","HEADING",[pg],"UNBANDED_IN_PDF",locator_kind="OFFICIAL_PRINTED_HEADING")
        for letter in "abcd":
            yield row("education_technology",f"{num}., {letter}.","TERMINAL",[pg],"UNBANDED_IN_PDF",tracks[num],
                      normalized_locator=f"{num}.{letter}",parent_locator=f"{num}.",
                      locator_kind="COMPOSED_SOURCE_LOCATOR_NOT_PRINTED_CODE",case_status="NO_2016_CASE_GUID_ASSIGNED")

def build(src_dir,seed):
    sources={}
    pdfs={}
    for fw,meta in FRAMEWORKS.items():
        pdf=src_dir/f"adeline-{PREFIX[fw]}.pdf"
        sources[fw]={**meta,"pdf_url":BASE+meta["filename"],"pdf_sha256":fingerprint(pdf)}
        pdfs[fw]=pdf_pages(pdf)
    cs=src_dir/"adeline-cs-case.json"
    pkg=json.loads(cs.read_text())
    if pkg["CFDocument"]["identifier"]!=FRAMEWORKS["computer_science"]["case_id"]:raise ValueError("wrong CASE document")
    sources["computer_science"].update(case_url=CASE+"CFPackages/"+FRAMEWORKS["computer_science"]["case_id"],case_sha256=fingerprint(cs))
    rows=list(cs_rows(pdfs["computer_science"],pkg))+list(pfl_rows(pdfs["financial_literacy"]))+list(il_rows(pdfs["information_literacy"]))+list(iste_rows(pdfs["education_technology"]))
    ids=[(r["framework"],r.get("normalized_locator",r["source_locator"])) for r in rows]
    if len(ids)!=len(set(ids)):raise ValueError("duplicate scoped locators")
    if any(r["suggested_track"] and r["suggested_track"] not in TRACKS for r in rows):raise ValueError("unknown track")
    counts={fw:dict(C.Counter(r["kind"] for r in rows if r["framework"]==fw)) for fw in FRAMEWORKS}
    seed_subjects=C.Counter(x["subject"] for x in seed["mappings"])
    missing_subject_names=["Computer Science","Personal Financial Literacy","Information Literacy","Education Technology"]
    if any(s in seed_subjects for s in missing_subject_names):raise ValueError("baseline changed: re-evaluate overlap")
    return {"schema_version":"draft-source-locator-register-1","publication_status":"HOLD",
            "source_index":"https://oklahoma.gov/education/services/standards-learning/oklahoma-academic-standards.html",
            "source_versions_and_fingerprints":sources,"source_scope_counts":counts,
            "core_terminal_count":sum(r["kind"]=="TERMINAL" and r["scope"]!="SPECIALIZATION" for r in rows),
            "specialization_terminal_count":sum(r["kind"]=="TERMINAL" and r["scope"]=="SPECIALIZATION" for r in rows),
            "overlap":{"baseline_commit":"ba80941e1e8f43a2dd46404860a61cd6e719bf35","seed_subject_counts":dict(seed_subjects),
              "exact_framework_subject_rows":{x:seed_subjects[x] for x in missing_subject_names},"semantic_overlap":"PENDING_SEPARATE_OBJECTIVE_CROSSWALK; never dedupe by code alone"},
            "limitations":["No source statement text is distributed; refer to signed source hash and exact PDF locator or CASE ID.",
                "Existing application IDs untouched. Do not import this planning register as a runtime seed.",
                "No teaching, mastery, assessment, prerequisite, or exact grade assignment approved.",
                "IL printed page is physical PDF page minus one. Other PDFs use physical pages.",
                "ISTE 2016 PDF is OSDE linked edition; do not substitute later CASE text/identifiers.",
                "PFL letter locators derived from printed objective code plus letter; all parent objective scope must still be directly evidenced.",
                "CS 7 ungraded crosscutting practices described on PDF page 4 are not extra terminal objectives; apply during lesson design."],
            "rows":rows}
def split_register(result,outdir):
    """Equivalent compact partition for Git review; summary excludes row duplication."""
    outdir.mkdir(parents=True,exist_ok=True)
    meta={k:v for k,v in result.items() if k!="rows"}
    (outdir/"register-summary.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False)+"\n")
    for fw in result["source_scope_counts"]:
        rows=[r for r in result["rows"] if r["framework"]==fw]
        if fw=="computer_science":
            groups={"computer-science-objectives":[r for r in rows if r["kind"]=="TERMINAL"],
                    "computer-science-hierarchy":[r for r in rows if r["kind"]!="TERMINAL"]}
        else:
            groups={fw.replace("_","-"):rows}
        for name,members in groups.items():
            (outdir/(name+".jsonl")).write_text("".join(json.dumps(r,separators=(",",":"),ensure_ascii=False)+"\n" for r in members))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source-dir",type=P.Path,required=True);p.add_argument("--seed",type=P.Path,required=True);p.add_argument("--output",type=P.Path);p.add_argument("--split-dir",type=P.Path)
    a=p.parse_args(); result=build(a.source_dir,json.loads(a.seed.read_text()))
    if not a.output and not a.split_dir:p.error("provide --output or --split-dir")
    if a.output:a.output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
    if a.split_dir:split_register(result,a.split_dir)
