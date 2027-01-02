import csv,json,re,unittest
from pathlib import Path
D=Path(__file__).resolve().parent
J=json.loads((D/"source_inventory.json").read_text())
R={n:list(csv.DictReader((D/f"{n}_standards.csv").open(encoding="utf-8",newline=""))) for n in J["packages"]}
class RegisterTests(unittest.TestCase):
 def test_counts(self):
  terminals={n:sum(x["terminal_candidate"]=="true" for x in rows) for n,rows in R.items()}
  self.assertEqual(terminals,{"dance":289,"drama":312,"media":35,"music":262,"visual":247,"languages":192,"pe":287,"health":170})
  self.assertEqual(sum(v for k,v in terminals.items() if k!="health"),1624)
 def test_unique_case_guid_provenance(self):
  allrows=[x for rows in R.values() for x in rows]
  self.assertEqual(len({x["case_guid"] for x in allrows}),len(allrows))
  for x in allrows:
   self.assertRegex(x["case_guid"],r"^[0-9a-f-]{36}$")
   self.assertRegex(x["case_statement_sha256"],r"^[0-9a-f]{64}$")
   self.assertTrue(x["parent_case_guid"])
   if x["source_status"]!="CASE_ONLY_EXISTING_LEGACY_HOLD": self.assertTrue(x["pdf_pages_1based"])
 def test_health_preserved(self):
  live=[x for x in R["health"] if x["terminal_candidate"]=="true"]
  self.assertEqual(len({x["existing_id"] for x in live}),170)
  self.assertTrue(all(x["source_status"]=="EXISTING_PDF_VERIFIED_ID_PRESERVE" for x in live))
  self.assertEqual({x["existing_id"] for x in R["health"] if x["source_status"]=="CASE_ONLY_EXISTING_LEGACY_HOLD"},{"HEALTH_G6_5.DM.8.3"})
  x=next(x for x in live if x["case_code"]=="2.AN.5.4")
  self.assertEqual(x["grade_levels"],"03;04;05")
 def test_no_duplicate_credit_from_ple(self):
  ple=[x for x in R["pe"] if x["case_code"].startswith("PLE.")]
  assigned=[x for x in ple if x["terminal_candidate"]=="true"]
  self.assertEqual(len(ple),28);self.assertEqual(len(assigned),8)
  self.assertEqual(len({x["case_code"] for x in assigned}),8)
  self.assertTrue(all(x["source_status"]=="SHARED_PLE_ALIAS_NOT_NEW_OBJECTIVE" for x in ple if x not in assigned))
  self.assertEqual(len(J["packages"]["pe"]["excluded_pdf_placeholders"]),16)
  self.assertTrue(all(x["status"]=="DEVELOPMENTAL_PLACEHOLDER_NOT_ASSIGNABLE" for x in J["packages"]["pe"]["excluded_pdf_placeholders"]))
 def test_mirror_conflicts_no_overwrite(self):
  for n,code in (("dance","2.D.CR.2.1"),("languages","1.2.1.IH.c")):
   rows=[x for x in R[n] if x["case_code"]==code]
   self.assertEqual(len(rows),2)
   self.assertEqual(len({x["case_guid"] for x in rows}),2)
   self.assertTrue(all(x["source_status"]=="LOCATED_CODE_CONFLICT_REVIEW" for x in rows))
  self.assertTrue(all(x["existing_id"]=="" for n,rows in R.items() if n!="health" for x in rows))
 def test_world_languages_not_grade(self):
  self.assertTrue(all(not x["grade_levels"] and "PROFICIENCY_NOT_GRADE" in x["flags"] for x in R["languages"]))
  self.assertTrue(all(x["scope"] for x in R["languages"]))
if __name__=="__main__":unittest.main()
