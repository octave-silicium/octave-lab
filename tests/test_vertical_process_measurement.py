import json,os,unittest
from pathlib import Path
from pipeline.vertical_process_measurement import early,late,fit,project,digest,BLOCK

class Contract(unittest.TestCase):
    def test_bad_pins(self):
        for f in (early,late):
            with self.assertRaisesRegex(ValueError,'MEASUREMENT_PIN'):f(b'x')
    def test_invalid_domain(self):
        with self.assertRaisesRegex(ValueError,'REGRESSION_DOMAIN'):fit([('a',0,1,1),('b',1,1,1),('a',0,2,2),('b',1,0,1)])
    def test_singular(self):
        with self.assertRaisesRegex(ValueError,'SINGULAR_DESIGN'):fit([('a',0,1,1),('b',1,1,2),('a',0,1,1),('b',1,1,2)])
    def test_constructed_effect(self):
        rows=[(d,t,p,p*(2 if t else 1)) for d,p in [('a',2),('b',3),('c',4)] for t in (0,1)]
        self.assertAlmostEqual(fit(rows)['time_effect'],1,places=10)

@unittest.skipUnless(os.getenv('OCTAVE_MEASUREMENTS_DIR'),'Private pinned originals required')
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(os.environ['OCTAVE_MEASUREMENTS_DIR']);cls.e=(p/'early/data_complete.csv').read_bytes();cls.l=(p/'late/data.csv').read_bytes();cls.c=(p/'process_fr.json').read_bytes();cls.b=project(cls.c,cls.e,cls.l)
    def test_early(self):
        r=self.b['result']['measurements'][0]['regression'];self.assertEqual((r['n'],r['developers']),(246,16));self.assertAlmostEqual(r['time_effect'],.1883999411634323,places=10)
        for k,expected in [('nonrobust',[.012559852696819704,.39477623608697243]),('HC3',[.013018846916328897,.3941442693354934]),('cluster_developer',[.016316325828013727,.3896209125703301])]:
            for a,b in zip(r['ci95'][k],expected):self.assertAlmostEqual(a,b,places=9)
    def test_late(self):
        g=self.b['result']['measurements'][1]['regressions'];expected={'complete':{'all':(827,53,-.058,-.159,.054),'panel':(137,9,-.181,-.384,.088),'new':(690,44,-.036,-.147,.09)},'started':{'all':(900,54,-.078,-.172,.027),'panel':(165,10,-.24,-.408,-.024),'new':(735,44,-.038,-.146,.084)}}
        for subset,scopes in expected.items():
            for scope,v in scopes.items():
                r=g[subset][scope];self.assertEqual((r['n'],r['developers'],round(r['time_effect'],3),*map(lambda a:round(a,3),r['ci95']['HC3'])),v)
    def test_flagged_sensitivity(self):
        l=self.b['result']['measurements'][1];self.assertEqual(l['rows'],1134);self.assertEqual(l['flagged_rows_in_source_started'],5);r=l['started_excluding_flagged_sensitivity']['all'];self.assertEqual(r['n'],895);self.assertAlmostEqual(r['time_effect'],-.07822601956670379,places=10)
    def test_no_transfer(self):
        a=self.b['result'];self.assertEqual(a['audit']['original_inputs_missing'],140);self.assertEqual(a['audit']['target_empirical_inputs_filled'],0);self.assertEqual(a['audit']['impact_estimates'],0);self.assertEqual(self.b['sha256'],digest(a));self.assertTrue(all(r['publication']==BLOCK and r['technology_eligibility'] is None and r['economic_impact'] is None and all(v is None for v in r['economic_inputs'].values()) for r in a['processes']))
    def test_deterministic(self):self.assertEqual(self.b,project(self.c,self.e,self.l))
    def test_tamper(self):
        with self.assertRaisesRegex(ValueError,'MEASUREMENT_PIN:context'):project(self.c+b' ',self.e,self.l)
