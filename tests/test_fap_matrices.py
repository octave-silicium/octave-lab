import os,unittest,copy,json
from pathlib import Path
from decimal import Decimal
from pipeline.fap_matrices import FapMatrices,PINS,SNAPSHOT,LEVELS,SCHEMES,BLOCK

class Contract(unittest.TestCase):
    def test_scopes(self):
        for s in SCHEMES:
            for l in LEVELS:
                x=FapMatrices.scope(s,l);self.assertEqual(x['publication'],BLOCK);self.assertIsNone(x['inverse_probability']);self.assertIsNone(x['economic_impact']);self.assertEqual(bool(x['historical_warning']),s!='PCS2020')
        for s,l in [('ROME',22),('PCS2020',42),('PCS2020','22')]:
            with self.assertRaises(ValueError):FapMatrices.scope(s,l)
    def test_wrong_pins(self):
        with self.assertRaisesRegex(ValueError,'MATRIX_PIN'):FapMatrices({'current':b'no','historical':b'no'},None)
    def test_manifest(self):
        with self.assertRaisesRegex(ValueError,'MATRIX_MANIFEST_PIN'):FapMatrices.from_manifest({k:{'path':'no','sha256':'0'*64} for k in PINS},None)
    def test_reverse_forbidden(self):
        x=FapMatrices.__new__(FapMatrices)
        with self.assertRaisesRegex(ValueError,'MATRIX_ROUTE'):x.dispatch('/api/work/fap-matrix/reverse',{'scheme':'PCS2020','level':'341','id':'X'})

@unittest.skipUnless(os.getenv('OCTAVE_FAP_MATRIX_TEST_DIR'),'Private pinned originals not supplied')
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pipeline.private_lot import PrivateLot
        p=Path(os.environ['OCTAVE_FAP_MATRIX_TEST_DIR']);cls.lot=PrivateLot(p/'g2.sqlite',SNAPSHOT);cls.raw={'current':(p/'fap_pcs.xlsx').read_bytes(),'historical':(p/'fap_historical.xlsx').read_bytes()};cls.x=FapMatrices(cls.raw,cls.lot)
    @classmethod
    def tearDownClass(cls):cls.lot.close()
    def test_full_replay(self):
        a=self.x.audit();self.assertEqual((a['groups'],a['rows'],a['case_only_review']),(4088,12618,1226));self.assertEqual(len(a['coverage']),12);self.assertLess(Decimal(a['max_probability_sum_error']),Decimal('1e-12'))
    def test_all_distributions(self):
        for s,l,c in self.x.groups:
            d=self.x.distribution(s,l,c);self.assertLess(abs(Decimal(d['sum'])-1),Decimal('1e-12'));self.assertIsNone(d['inverse_probability']);self.assertIsNone(d['technology_eligibility']);self.assertIsNone(d['economic_impact']);self.assertEqual(d['publication'],BLOCK)
    def test_native_example(self):
        d=self.x.distribution('PCS2020',341,'21B3');self.assertTrue(d['rows']);self.assertLess(abs(Decimal(d['sum'])-1),Decimal('1e-12'));self.assertTrue(all(r['proof']['sheet']=='PCS2020_FAP341' for r in d['rows']))
    def test_historical_limit(self):
        for s in ('PCS2003','FAP2009'):
            for l in LEVELS:
                k=next(k for k in self.x.groups if k[:2]==(s,l));d=self.x.distribution(*k);self.assertEqual(d['status'],'HISTORICAL_CANDIDATES_ONLY' if l in (228,341) else 'HISTORICAL_AGGREGATE_EXPLORATION_ONLY')
    def test_case_preserved(self):
        rows=[r for v in self.x.groups.values() for r in v if r['target_status']=='CASE_ONLY_REVIEW'];self.assertEqual(len(rows),1226);self.assertTrue(all(r['native_fap']!=r['canonical_candidate'] and r['native_fap'].casefold()==r['canonical_candidate'].casefold() for r in rows))
    def test_missing_source_label(self):
        rows=[r for v in self.x.groups.values() for r in v if r['native_label'] is None];self.assertTrue(rows);self.assertTrue(all(r['proof']['sha256']==PINS['historical'] for r in rows))
    def test_search_pagination(self):
        for s in SCHEMES:
            for l in LEVELS:
                r=self.x.search(s,l,limit=100);rows=[]
                while True:
                    rows+=r['rows'];n=r['next_offset']
                    if n is None:break
                    r=self.x.search(s,l,limit=100,offset=n)
                self.assertEqual(len(rows),r['total']);self.assertEqual(len({r['id'] for r in rows}),len(rows))
        self.assertRaises(ValueError,self.x.search,'PCS2020',341,limit=101)
    def test_tamper(self):
        r=dict(self.raw);r['historical']+=b' ';self.assertRaisesRegex(ValueError,'MATRIX_PIN',FapMatrices,r,self.lot)
    def test_routes(self):
        a=self.x.dispatch('/api/work/fap-matrix/audit',{});self.assertEqual(a['rows'],12618);self.assertEqual(self.x.dispatch('/api/work/fap-matrix/distribution',{'scheme':'PCS2020','level':'341','id':'21B3'})['id'],'21B3');self.assertRaises(ValueError,self.x.dispatch,'/api/work/fap-matrix/distribution',{'scheme':'PCS2020','level':'341','id':'21B3','extra':'x'})
if __name__=='__main__':unittest.main()
