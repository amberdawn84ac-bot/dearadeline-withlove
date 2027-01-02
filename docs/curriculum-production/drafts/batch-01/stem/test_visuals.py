"""Offline tests, not a review or browser acceptance."""
from fractions import Fraction
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
import visuals
class Models(unittest.TestCase):
    def test_exact_all_supported_states(self):
        for b in range(1,13):
            for a in range(b+1):
                for k in range(1,4):
                    m=visuals.model(a,b,k)
                    n,d=m["split"]
                    self.assertEqual(a*d,b*n)
                    self.assertEqual(Fraction(m["position"]),Fraction(a,b))
                    self.assertEqual(visuals.pos(a,b),visuals.pos(n,d))
    def test_invalid(self):
        for args in [(1,0,2),(3,2,2),(1,3,0),(1.0,2,2),(True,2,2),(1,13,2)]:
            with self.assertRaises(ValueError): visuals.model(*args)
    def test_saved_visuals_reproduce(self):
        files={"fraction-models.svg":visuals.fraction_models,"fraction-line.svg":visuals.fraction_line,"atmosphere-layers.svg":visuals.layers,"atmosphere-water-cycle.svg":visuals.cycle}
        for name,build in files.items():
            old=(visuals.ROOT/name).read_bytes()
            build()
            self.assertEqual(old,(visuals.ROOT/name).read_bytes())
            root=ET.fromstring(old)
            self.assertIn("aria-labelledby",root.attrib)
            self.assertTrue(root.find("{http://www.w3.org/2000/svg}desc").text)
    def test_semantics(self):
        self.assertEqual(visuals.LAYERS,("Exosphere","Thermosphere","Mesosphere","Stratosphere","Troposphere"))
        self.assertEqual(visuals.pos(2,3),190)
        self.assertEqual(visuals.pos(1,2),150)
        self.assertEqual(visuals.pos(2,4),150)
        self.assertEqual(visuals.pos(4,6),190)
if __name__=="__main__":unittest.main()
