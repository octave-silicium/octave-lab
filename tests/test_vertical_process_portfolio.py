import copy, hashlib, json, os, unittest, zipfile
from pathlib import Path
from pipeline.vertical_process_portfolio import build, propose, contextualize, PINS, BLOCK, ORIGINAL
from pipeline.work_graph import build as graph_build
from pipeline.vertical_value_chain import digest

H='a'*64
ROW={'action_ref':'octave:action:sort-by-size@1','task_ref':'onet:31.0:task:51-9198.00:1','benchmark_id':'fixture','eligibility':'NOT_ESTABLISHED','relation':'RELATED','unqualified_fields':['quality','cost'],'employment_impact':None,'publication':BLOCK,'action':{'id':'octave:action:sort-by-size','revision':1,'parent_refs':['onet:31.0:task:51-9198.00:1'],'verb':'Select','object':'product','context':'candidate only','inputs':['item'],'outputs':['candidate result'],'acceptance':['review'],'modality':'PHYSICAL','constraints':['approval'],'status':'PROPOSED','duration_seconds':None,'duration_evidence':None,'evidence':[{'reference':'fixture','locator':'row 1','sha256':H,'kind':'REFERENCE'}]}}

class Proposed(unittest.TestCase):
 def test_no_promotion(self):
  r=copy.deepcopy(ROW);r['eligibility']='QUALIFIED';self.assertRaisesRegex(ValueError,'PROPOSED_ONLY',propose,r,H)
 def test_no_duration(self):
  r=copy.deepcopy(ROW);r['action']['duration_seconds']='1';self.assertRaisesRegex(ValueError,'ACTION_NOT_MEASURED',propose,r,H)
 def test_exact_native_parent(self):
  r=copy.deepcopy(ROW);r['action']['parent_refs']=['other'];self.assertRaisesRegex(ValueError,'ACTION_SCOPE',propose,r,H)
 def test_paths_and_fallback(self):
  p=propose(ROW,H);self.assertEqual(p['audit']['steps'],7);self.assertEqual(p['audit']['transitions'],6);self.assertEqual(p['audit']['terminals'],['deny','failed','release','escalate']);self.assertFalse(p['audit']['observed_process']);self.assertIsNone(p['audit']['automation_score']);self.assertIsNone(p['audit']['employment_impact'])
  steps={s['id']:s for s in p['definition']['steps']};self.assertNotIn('candidate result',steps['failed']['action']['inputs']);self.assertEqual(steps['release']['actor'],'human');self.assertEqual(steps['candidate']['action']['id'],ROW['action']['id'])
 def test_unknown_action(self):
  r=copy.deepcopy(ROW);r['action']['id']='octave:action:unknown';r['action_ref']='octave:action:unknown@1';self.assertRaisesRegex(ValueError,'PROCESS_REVIEW_SCOPE',propose,r,H)

@unittest.skipUnless(os.getenv('OCTAVE_PROCESS_TEST_DIR') and os.getenv('OCTAVE_PROCESS_TES_PATH'),'Private pinned inputs not supplied')
class RealPortfolio(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  p=Path(os.environ['OCTAVE_PROCESS_TEST_DIR']);cls.context=(p/'context.json').read_bytes();cls.prior=(p/'prior_process.json').read_bytes();cls.tes=Path(os.environ['OCTAVE_PROCESS_TES_PATH']).read_bytes()
  with zipfile.ZipFile(p/'onet.zip') as z:cls.g=graph_build(lambda n:z.read(f'db_31_0_csv/{n}.csv'))
  cls.b=build(cls.g,cls.context,cls.prior,cls.tes);cls.rows=cls.b['result']['processes']
 def test_counts_and_replay(self):
  self.assertEqual(self.b,build(self.g,self.context,self.prior,self.tes));a=self.b['result']['audit'];self.assertEqual((a['processes'],a['new_processes'],a['steps'],a['transitions'],a['native_tasks'],a['occupations'],a['unique_benchmarks']),(9,8,61,52,8,6,7));self.assertEqual(a['modalities'],{'DIGITAL':4,'PHYSICAL':5});self.assertEqual(a['impact_estimates'],0)
 def test_original_unchanged(self):
  r=next(r for r in self.rows if r['action_link']['action_ref']==ORIGINAL);self.assertEqual(r['process'],json.loads(self.prior)['result']['process']);self.assertEqual(r['origin'],'PRESERVED_PRIOR_PROCESS')
 def test_native_scope_and_no_double_count(self):
  self.assertEqual(len({r['native_task']['id'] for r in self.rows}),8)
  for r in self.rows:
   self.assertEqual(r['native_task'],self.g.nodes[r['native_task']['id']]);self.assertEqual(r['native_occupation'],self.g.occupations[r['action_link']['occupation_code']]);self.assertEqual(r['field_eligibility'],'NOT_ESTABLISHED');self.assertIsNone(r['workplace_success']);self.assertIsNone(r['economic_impact']);self.assertEqual(r['publication'],BLOCK);self.assertIsNone(r['process']['audit']['duration_estimate']);self.assertTrue(all(u['population']=='PROVIDER_SAMPLE_ONLY' for u in r['native_usage']))
 def test_negative_robotic_evidence_preserved(self):
  r=next(r for r in self.rows if r['action_link']['action_ref']=='octave:action:handle-flexible-cable@1');self.assertEqual(sum(x['successes'] for x in r['benchmark_results']),0);self.assertEqual(sum(x['attempts'] for x in r['benchmark_results']),55);self.assertEqual(r['field_eligibility'],'NOT_ESTABLISHED')
 def test_sector_context_independent(self):
  for r in self.rows:
   c=contextualize(self.b,self.tes,r['id'],'BUYING_BRANCH','JC');self.assertEqual(c['process'],r);self.assertEqual(c['relation'],'READER_SELECTED_CONTEXT_ONLY');self.assertEqual(c['sector_process_crosswalk'],'NOT_ESTABLISHED');self.assertEqual(c['sector_rate_transfer'],'FORBIDDEN');self.assertIsNone(c['economic_impact']);self.assertEqual(len(c['sector_context']['rows']),74)
  a=contextualize(self.b,self.tes,self.rows[0]['id'],'PRODUCT','CF','IMPORTED');self.assertEqual(a['sector_context']['axis'],'PRODUCT');self.assertEqual(len(a['sector_context']['rows']),37)
 def test_bad_scope(self):
  self.assertRaisesRegex(ValueError,'UNKNOWN_PROCESS',contextualize,self.b,self.tes,'nope','PRODUCT','JC');self.assertRaisesRegex(ValueError,'VIEW_SCOPE',contextualize,self.b,self.tes,self.rows[0]['id'],'FIRM','JC')
 def test_pins(self):
  self.assertRaisesRegex(ValueError,'PRIVATE_INPUT_PIN',build,self.g,self.context,self.prior+b' ',self.tes);self.assertRaisesRegex(ValueError,'PRIVATE_INPUT_PIN',contextualize,self.b,self.tes+b' ',self.rows[0]['id'],'PRODUCT','JC')
 def test_portfolio_tamper(self):
  f=copy.deepcopy(self.b);f['result']['processes'][0]['economic_impact']=2;self.assertRaisesRegex(ValueError,'PORTFOLIO_PIN',contextualize,f,self.tes,self.rows[0]['id'],'PRODUCT','JC')

if __name__=='__main__':unittest.main()
