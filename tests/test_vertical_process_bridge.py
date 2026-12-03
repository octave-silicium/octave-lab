import json,unittest,copy
from pipeline.vertical_process_bridge import make_process,structural,build,PINS
from pipeline.economic_core import canonical,digest
from pipeline.vertical_scenarios import compare
H='a'*64
ROW={'action_ref':'octave:action:fix-code-candidate@1','task_ref':'onet:31.0:task:15-1253.00:21680','benchmark_id':'fixture','eligibility':'NOT_ESTABLISHED','relation':'RELATED','unqualified_fields':['quality','cost'],'action':{'id':'octave:action:fix-code-candidate','revision':1,'verb':'Modify','object':'code','context':'candidate only','inputs':['authorized work item'],'outputs':['candidate change'],'acceptance':['review'],'modality':'DIGITAL','constraints':['approval'],'evidence':[{'reference':'fixture','locator':'row 1','sha256':H,'kind':'REFERENCE'}]}}
class BridgeTests(unittest.TestCase):
 def test_process(self):
  p=make_process(ROW,H);self.assertEqual(p['audit']['steps'],5);self.assertEqual(p['audit']['terminals'],['release','escalate']);self.assertIsNone(p['audit']['duration_estimate']);self.assertFalse(p['audit']['observed_process'])
 def test_no_promotion(self):
  r=copy.deepcopy(ROW);r['eligibility']='QUALIFIED';self.assertRaisesRegex(ValueError,'PROPOSED_ONLY',make_process,r,H)
 def test_native_parent(self):
  p=make_process(ROW,H);self.assertTrue(all(x['action']['parent_refs']==(ROW['task_ref'],) for x in p['definition']['steps']))
 def test_input_flow(self):
  r=copy.deepcopy(ROW);r['action']['inputs']=['restricted source'];p=make_process(r,H);self.assertEqual(p['definition']['steps'][0]['action']['outputs'],('restricted source',))
 def test_prospective_replay(self):
  p=make_process(ROW,H);s=structural(p,H);self.assertEqual(s,structural(p,H));b=s['prospective'];self.assertEqual(b['sha256'],digest(canonical(b['result'])));self.assertEqual(len(b['result']['families']),10)
 def test_no_numeric_effect(self):
  r=structural(make_process(ROW,H),H)['prospective']['result'];self.assertIsNone(r['comparison']['total_effect']);self.assertFalse(r['comparison']['path_sum_allowed']);self.assertTrue(all(p['computed_effect'] is None for p in r['paths']));self.assertTrue(all(s['magnitude_or_unknown'] is None for p in r['paths'] for s in p['steps']))
 def test_competing_paths(self):
  r=structural(make_process(ROW,H),H);self.assertEqual(len(r['inverse']['candidate_paths']),2);self.assertFalse(r['inverse']['causal_inference']);self.assertEqual(r['prospective']['result']['interactions'][0]['kind'],'COMPETING')
 def test_no_adoption(self):
  r=structural(make_process(ROW,H),H)['prospective']['result'];p=next(x for x in r['paths'] if x['stop_code']=='NO_ADOPTION');self.assertEqual(p['steps'],[])
 def test_orders(self):
  r=structural(make_process(ROW,H),H)['prospective']['result'];self.assertEqual(max(len(x['steps']) for x in r['paths']),5);self.assertTrue(all(x['stop_reason'] for x in r['paths']))
 def test_pins(self):
  self.assertRaisesRegex(ValueError,'PINS',build,None,b'',b'',b'',pins={})
  self.assertRaisesRegex(ValueError,'CONTEXT_PIN',build,None,b'',b'',b'')
 def test_scenario_independent(self):
  r=compare()['result'];self.assertEqual(len(r['scenarios']),8);self.assertEqual(len(r['sensitivity']),21);self.assertTrue(all(x['actual_jobs'] is None and x['status']=='CONDITIONAL_NOT_EMPIRICAL' for x in r['scenarios']))
if __name__=='__main__':unittest.main()
