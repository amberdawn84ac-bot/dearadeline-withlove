"""Deterministic tests against official downloaded snapshots (no network test calls)."""
import json, pathlib, unittest, tempfile
from build_register import build, cs_rows, pfl_rows, il_rows, iste_rows, pdf_pages, split_register
TMP=pathlib.Path("/tmp")
HERE=pathlib.Path(__file__).resolve().parent
class TestRegister(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record=build(TMP,json.loads((TMP/"adeline-existing-seed.json").read_text()))
    def test_snapshot_reproducible(self):
        if (HERE/"standards-register.json").exists():
            self.assertEqual(self.record,json.loads((HERE/"standards-register.json").read_text()))
        with tempfile.TemporaryDirectory() as d:
            out=pathlib.Path(d)
            split_register(self.record,out)
            for path in out.iterdir():
                self.assertEqual(path.read_bytes(),(HERE/path.name).read_bytes())
    def test_unique_counts_and_no_approval(self):
        r=self.record
        self.assertEqual((r["core_terminal_count"],r["specialization_terminal_count"]),(423,27))
        self.assertEqual(r["source_scope_counts"],
            {"computer_science":{"HEADING":242,"TERMINAL":244},
             "financial_literacy":{"HEADING":14,"PARENT_WITH_EXPLICIT_SUBCLAUSES":20,"TERMINAL":78},
             "information_literacy":{"HEADING":5,"TERMINAL":100},
             "education_technology":{"HEADING":7,"TERMINAL":28}})
        self.assertTrue(all(x["approval"]=="NOT_REVIEWED" and x["artifact_status"]=="NOT_AUTHORED" for x in r["rows"]))
        self.assertFalse(any("standard_text" in x or "fullStatement" in x for x in r["rows"]))
    def test_cs_missing_code_fails(self):
        pages=pdf_pages(TMP/"adeline-cs.pdf")
        pages[6]=pages[6].replace("K.CS.D.01","K.CS.D.98")
        with self.assertRaises(ValueError):
            list(cs_rows(pages,json.loads((TMP/"adeline-cs-case.json").read_text())))
    def test_pfl_missing_letter_fails(self):
        pages=pdf_pages(TMP/"adeline-pfl.pdf")
        pages[3]=pages[3].replace("A. Explain how costs","Z_ Explain how costs")
        with self.assertRaises(ValueError):list(pfl_rows(pages))
    def test_il_missing_code_fails(self):
        pages=pdf_pages(TMP/"adeline-il.pdf")
        pages[4]=pages[4].replace("1.2.1","1-2-1")
        with self.assertRaises(ValueError):list(il_rows(pages))
    def test_iste_missing_letter_fails(self):
        pages=pdf_pages(TMP/"adeline-iste.pdf")
        pages[0]=pages[0].replace("a. articulate","x_ articulate")
        with self.assertRaises(ValueError):list(iste_rows(pages))
if __name__=="__main__": unittest.main()
