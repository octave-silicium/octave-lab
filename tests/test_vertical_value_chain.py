import copy, os, unittest
from pipeline.vertical_value_chain import build, view, digest, SHA, BLOCK

class ValueChainContract(unittest.TestCase):
 def fixture(self):
  p={'codes':['A','B'],'labels':{'A':'A','B':'B'},'rows':[
      {'origin':o,'product':a,'buying_branch':b,'value':v,'locator':f'{o}!{a}{b}'}
      for o,a,b,v in [('DOMESTIC','A','A',20),('DOMESTIC','B','A',30),('IMPORTED','A','A',50),('IMPORTED','B','B',0)]],
      'publication':BLOCK,'source_sha256':SHA,'year':2022,'geography':'FR','unit':'EUR million','limits':[]}
  return {'result':p,'sha256':digest(p)}
 def test_buying_branch(self):
  v=view(self.fixture(),'BUYING_BRANCH','A');self.assertEqual(v['total'],100);self.assertEqual([x['value'] for x in v['rows']],[50,30,20]);self.assertEqual(sum(x['share_of_selected_intermediate_total'] for x in v['rows']),1)
 def test_product_and_origin(self):
  v=view(self.fixture(),'PRODUCT','A','DOMESTIC');self.assertEqual(v['total'],20);self.assertEqual(v['rows'][0]['buying_branch'],'A')
 def test_zero_denominator(self):
  v=view(self.fixture(),'BUYING_BRANCH','B','IMPORTED');self.assertEqual(v['total'],0);self.assertIsNone(v['rows'][0]['share_of_selected_intermediate_total'])
 def test_wrong_scope(self):
  for axis,code,origin in [('FIRM','A','ALL'),('PRODUCT','J','ALL'),('PRODUCT','A','UNKNOWN')]:
   with self.assertRaisesRegex(ValueError,'VIEW_SCOPE'):view(self.fixture(),axis,code,origin)
 def test_tamper(self):
  f=self.fixture();f['result']['rows'][0]['value']=1
  with self.assertRaisesRegex(ValueError,'BUNDLE_PIN'):view(f,'PRODUCT','A')
 def test_no_impact(self):
  v=view(self.fixture(),'PRODUCT','A');self.assertIsNone(v['economic_impact']);self.assertEqual(v['publication'],BLOCK)
 @unittest.skipUnless(os.getenv('OCTAVE_TES_A38_TEST_PATH'),'Original TES not supplied')
 def test_real_source(self):
  b=build(os.environ['OCTAVE_TES_A38_TEST_PATH']);p=b['result'];self.assertEqual(b,build(os.environ['OCTAVE_TES_A38_TEST_PATH']));self.assertEqual(len(p['codes']),37);self.assertEqual(len(p['rows']),2738);self.assertEqual(len({(r['origin'],r['product'],r['buying_branch']) for r in p['rows']}),2738);self.assertAlmostEqual(p['totals']['DOMESTIC'],2001926.824,places=5);self.assertAlmostEqual(p['totals']['IMPORTED'],664345.579,places=5)
  for c in p['codes']:
   for axis in ('BUYING_BRANCH','PRODUCT'):
    v=view(b,axis,c);self.assertEqual(len(v['rows']),74);self.assertAlmostEqual(sum(r['share_of_selected_intermediate_total'] or 0 for r in v['rows']),1 if v['total'] else 0,places=12)
  self.assertEqual(p['process_sector_join'],'NOT_ESTABLISHED');self.assertIsNone(p['economic_impact'])
