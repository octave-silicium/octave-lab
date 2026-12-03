import json,unittest
from pipeline.vertical_adoption import panel,gap,build
from pipeline.economic_core import digest

def fixture(source):
    is_size=source=='eurostat_size';dims={'freq':['A'],'size_emp':['10-49','GE250'] if is_size else ['GE10'],'nace_r2':['C10-S951_X_K'] if is_size else ['J'],'indic_is':['E_AI_TANY','E_AI_TPA'],'unit':['PC_ENT','PC_ENT_AI_TANY'],'geo':['FR','EU27_2020'] if is_size else ['FR'],'time':['2025']}
    # offsets for FR, percentage of all enterprises: 0,4; second group 8,12.
    values={'0':10,'4':5,'8':40,'12':20,'2':99,'10':99} if is_size else {'0':50,'2':5,'1':99}
    return json.dumps({'version':'2.0','class':'dataset','source':'ESTAT','label':'Artificial intelligence by size class of enterprise' if is_size else 'Artificial intelligence by NACE Rev. 2 activity','updated':'2026-06-15T11:00:00+0200','id':list(dims),'size':[len(v) for v in dims.values()],'dimension':{k:{'category':{'index':{x:i for i,x in enumerate(v)}}} for k,v in dims.items()},'value':values,'status':{'12':'u'} if is_size else {}}).encode()
STAMP='2026-12-01T00:00:00+00:00'
class Adoption(unittest.TestCase):
    def setUp(self):self.raw=fixture('eurostat_size'); self.a=panel('eurostat_size',self.raw,digest(self.raw),STAMP)
    def test_exact_gap(self):self.assertEqual(gap(self.a,'FR','10-49','GE250')['gap_pp'],'30')
    def test_reverse(self):self.assertEqual(gap(self.a,'FR','GE250','10-49')['gap_pp'],'-30')
    def test_reject_overlapping_total(self):
        with self.assertRaisesRegex(ValueError,'GAP_SCOPE'):gap(self.a,'FR','GE10','GE250')
    def test_quality(self):self.assertIsNone(gap(self.a,'FR','10-49','GE250','E_AI_TPA')['gap_pp'])
    def test_missing_not_zero(self):self.assertIsNone(gap(self.a,'EU27_2020','10-49','GE250')['gap_pp'])
    def test_denominator(self):self.assertEqual(next(c['value'] for c in self.a['cells'] if (c['geo'],c['size'],c['indicator'])==('FR','GE250','E_AI_TANY')),'40')
    def test_pin(self):
        with self.assertRaisesRegex(ValueError,'ADOPTION_PIN'):panel('eurostat_size',self.raw,'0'*64,STAMP)
    def test_wrong_dataset(self):
        with self.assertRaisesRegex(ValueError,'ADOPTION_DATASET'):panel('eurostat_nace',self.raw,digest(self.raw),STAMP)
    def test_no_time_change(self):
        with self.assertRaisesRegex(ValueError,'ADOPTION_SCOPE'):panel('eurostat_size',self.raw,digest(self.raw),STAMP,'2024')
    def test_no_sector_size_intersection(self):
        b=fixture('eurostat_nace');r=build(self.raw,digest(self.raw),b,digest(b),STAMP)['result'];self.assertEqual([x['sector'] for x in r['panels']],['C10-S951_X_K','J']);self.assertEqual(r['publication'],'BLOCK_PUBLICATION');self.assertEqual(r['causal_identification'],'NOT_IDENTIFIED')
        with self.assertRaisesRegex(ValueError,'GAP_SCOPE'):gap(r['panels'][1],'FR','10-49','GE250')
