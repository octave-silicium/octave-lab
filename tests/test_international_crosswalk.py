import os, unittest
from pathlib import Path
try:
    from pipeline.international_crosswalk import InternationalCrosswalk, PINS, EXT, nace_token, read_pinned
except ModuleNotFoundError:
    from international_crosswalk import InternationalCrosswalk, PINS, EXT, nace_token, read_pinned

class Contract(unittest.TestCase):
    def test_tokens(self):
        self.assertEqual(nace_token('K62.01'),'6201'); self.assertEqual(nace_token('K'),'K')
        with self.assertRaises(ValueError): nace_token('62.01')
    def test_pin_refusal(self):
        with self.assertRaisesRegex(ValueError,'CROSSWALK_PIN'): read_pinned({'x':b'x'},{'x':'0'*64})

@unittest.skipUnless(os.getenv('OCTAVE_INT_CROSSWALK_DIR') and os.getenv('OCTAVE_INT_REF_DIR'),'private pinned originals required')
class RealSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(os.environ['OCTAVE_INT_CROSSWALK_DIR']); r=Path(os.environ['OCTAVE_INT_REF_DIR'])
        cls.x=InternationalCrosswalk({k:(p/(k+'.'+EXT[k])).read_bytes() for k in PINS},{**{k:(r/(k+'.zip')).read_bytes() for k in ('rome','esco_fr','esco_en')},'onet':(p/'onet.zip').read_bytes()}); cls.a=cls.x.audit()
    def test_counts(self):
        self.assertEqual(self.a['onet_esco']['rows'],4253);self.assertEqual(self.a['onet_untyped_xlsx']['rows'],8627);self.assertEqual(self.a['documentary_paths'],23159);self.assertEqual(self.a['onet_codes_with_documentary_path'],899)
    def test_eures_versions(self):
        self.assertEqual(self.a['eures']['eures_fr_109']['rows'],13120);self.assertEqual(self.a['eures']['eures_fr_11']['rows'],11118);self.assertEqual(self.a['eures']['eures_fr_109']['both_ids_present'],13080)
    def test_no_composed_equivalence(self):
        for k in self.x.onet:
            for p in self.x.paths(k):
                self.assertEqual(p['composed_relation'],'NOT_ESTABLISHED');self.assertIsNone(p['technology_eligibility']);self.assertIsNone(p['economic_impact'])
    def test_sector_reconciliation(self):
        self.assertEqual(self.a['nace'],{'rows':4564,'current_only':0,'workbook_only':0}); self.assertEqual(self.a['naf']['forward_rows'],1241);self.assertEqual(self.a['naf']['reverse_only'],0);self.assertEqual(self.a['naf']['unpaired_rows'],{'naf_rev2_2025':1,'naf_2025_rev2':1})
    def test_unknown(self):
        with self.assertRaisesRegex(ValueError,'UNKNOWN_ONET'):self.x.paths('unknown')
