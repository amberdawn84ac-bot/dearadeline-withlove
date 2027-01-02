import csv,json,unittest
from pathlib import Path
P=Path(__file__).parent
M=json.loads((P/'source_inventory.json').read_text())
def csvrows(name):
 with (P/name).open() as f:return list(csv.DictReader(f))
class SourceCandidateTests(unittest.TestCase):
 def test_old_source_counts(self):
  for n,count,cased in [('science',232,232),('social',534,532)]:
   rr=csvrows(n+'_transition.csv')
   self.assertEqual(count,len(rr));self.assertEqual(count,len({r['printed_code'] for r in rr}));self.assertEqual(cased,len({r['case_guid'] for r in rr if r['case_guid']}))
   self.assertTrue(all(r['pdf_physical_pages'] and r['crosswalk_status']=='REVIEW_REQUIRED_NO_EQUIVALENCE' for r in rr))
  self.assertEqual(['USG.3.10','USG.3.11'],M['social']['pdf_only_codes'])
  self.assertEqual(29,sum(r['scope']=='USH' for r in csvrows('social_transition.csv')))
 def test_new_science_raw_code_diff(self):
  d=M['science_2026_case'];self.assertEqual((262,232,30),(d['coded_pe_rows'],d['shared_raw_codes'],len(d['only_2026'])))
  self.assertEqual([],d['only_2020'])
 def test_math_reference(self):
  rows=csvrows('math_2022_case_comparison.csv');self.assertEqual(502,len(rows));self.assertEqual(502,len({r['case_guid'] for r in rows}));self.assertTrue(all(r['current_same_raw_code_ids'] and r['status']=='REVIEW_REQUIRED_NO_EQUIVALENCE' for r in rows))
 def test_course_guidance(self):
  rr=csvrows('course_competency_locators.csv')
  for n,c in [('finance',35),('algebra',38),('speaking',24),('creative',17),('myth',9),('ai',35)]:
   rows=[r for r in rr if r['framework']==n];self.assertEqual(c,len(rows));self.assertEqual(c,len({r['source_locator'] for r in rows}));self.assertTrue(all(r['pdf_physical_pages'] and r['status']==('VOLUNTARY_GUIDANCE' if n=='ai' else 'COURSE_SPECIFIC_GUIDANCE') for r in rows))
if __name__=='__main__':unittest.main()
