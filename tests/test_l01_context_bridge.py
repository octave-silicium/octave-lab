import json,unittest,copy,tempfile
from pathlib import Path
from pipeline.work_graph import Graph
from pipeline.l01_context_bridge import ContextBridge,digest
from pipeline.work_explorer import WorkExplorer
H='a'*64;S='b'*64;REF='onet:31.0:task:11-1111.00:1'
def graph():
 return Graph({'occupation_data':[{'O*NET-SOC Code':'11-1111.00','Title':'Fixture','Description':'fixture'}],'task_statements':[{'O*NET-SOC Code':'11-1111.00','Task ID':'1','Task':'Fixture task','Task Type':'Core'},{'O*NET-SOC Code':'11-1111.00','Task ID':'2','Task':'Unknown task','Task Type':'Core'}],'gwas_to_iwas_to_dwas':[],'tasks_to_dwas':[]},{'task_statements':{'sha256':H}})
def fixture():
 return {'schema':'L01-L02-private-context-v1','onet_task_sha256':H,'source_pins':{'test':S},'publication':'BLOCK_PUBLICATION','benchmarks':[{'id':'test:T1','label':'Test manipulation','modality':'PHYSICAL','source':'test','source_sha256':S,'vintage':'test only','protocol':'fixture','context':'test lab','locator':'row 1','evidence_type':'OBSERVED_CONTROLLED_BENCHMARK','publication':'BLOCK_PUBLICATION','results':[{'system':'fixture-system','configuration':'fixture-robot','result_definition':'fixture completion','attempts':5,'successes':5,'failures':0,'unscored':0,'fatal_error_present':None,'locator':'row 1'}]}],'proposals':[{'id':'octave:action:fixture','revision':1,'benchmark_id':'test:T1','task_ref':REF,'native_task_label':'Fixture task','relation':'RELATED','verb':'Move','object':'fixture','context':'fixture job','rationale':'partial analogy','transfer_gap':'not same context','inputs':['a'],'outputs':['b'],'acceptance':['review'],'constraints':['safety review']}],'usage':[{'task_ref':REF,'native_task_label':'Fixture task','source':'test','source_sha256':S,'source_locator':'row 2','geo':'FRA','channel':'CLAUDE_AI_CHAT_COWORK','period_start':'2026-04-01','period_end_exclusive':'2026-05-01','metric_id':'pct','value':'3.5','link_status':'NATIVE_ID_AND_TEXT','evidence_type':'OBSERVED_PROVIDER_USAGE'}]}
def build(p=None,g=None,h=None):
 raw=json.dumps(p or fixture()).encode();return ContextBridge(g or graph(),raw,h or digest(raw))
class Context(unittest.TestCase):
 def test_two_directions(self):
  x=build();a=x.task(REF)['proposed_actions'][0];b=x.detail('test:T1')['proposed_actions'][0];self.assertEqual(a,b);self.assertEqual(a['eligibility'],'NOT_ESTABLISHED');self.assertEqual(a['action']['status'],'PROPOSED');self.assertIsNone(a['employment_impact'])
 def test_perfect_benchmark_no_eligibility(self):
  x=build();self.assertEqual(x.detail('test:T1')['results'][0]['successes'],5);self.assertEqual(x.audit()['eligible_actions'],0)
 def test_unknown_not_zero(self):
  x=build();r=x.task(REF[:-1]+'2');self.assertEqual(r['usage'],[]);self.assertEqual(r['proposed_actions'],[]);self.assertEqual(r['benchmark_eligibility'],'NOT_ESTABLISHED')
 def test_usage_distinct(self):
  x=build();r=x.task(REF)['usage'][0];self.assertEqual(r['population'],'PROVIDER_SAMPLE_ONLY');self.assertEqual(r['capability_eligibility'],'NOT_ESTABLISHED')
 def test_pin(self):self.assertRaisesRegex(ValueError,'CONTEXT_PIN',build,h='0'*64)
 def test_wrong_onet(self):
  p=fixture();p['onet_task_sha256']='c'*64;self.assertRaisesRegex(ValueError,'CONTEXT_ONET_PIN',build,p)
 def test_wrong_source(self):
  p=fixture();p['benchmarks'][0]['source_sha256']='c'*64;self.assertRaisesRegex(ValueError,'BENCH_PIN',build,p)
 def test_task_text_drift(self):
  p=fixture();p['proposals'][0]['native_task_label']='other';self.assertRaisesRegex(ValueError,'TASK_TEXT_DRIFT',build,p)
 def test_exact_unjustified(self):
  p=fixture();p['proposals'][0]['relation']='EXACT';self.assertRaisesRegex(ValueError,'MAPPING_RELATION',build,p)
 def test_bad_counts(self):
  p=fixture();p['benchmarks'][0]['results'][0]['successes']=6;self.assertRaisesRegex(ValueError,'COUNTS',build,p)
 def test_duplicates(self):
  p=fixture();p['proposals'].append(copy.deepcopy(p['proposals'][0]));self.assertRaisesRegex(ValueError,'DUPLICATE_ACTION',build,p)
 def test_french_api_rejected(self):
  p=fixture();p['usage'][0]['channel']='ANTHROPIC_1P_API_EXCLUDING_CLAUDE_CODE';self.assertRaisesRegex(ValueError,'USAGE_SCOPE',build,p)
 def test_non_pct_rejected(self):
  p=fixture();p['usage'][0]['metric_id']='ai_autonomy_mean';self.assertRaisesRegex(ValueError,'USAGE_TYPE',build,p)
 def test_duplicate_usage(self):
  p=fixture();p['usage'].append(copy.deepcopy(p['usage'][0]));self.assertRaisesRegex(ValueError,'DUPLICATE_USAGE',build,p)
 def test_bad_metric(self):
  p=fixture();p['usage'][0]['value']='NaN';self.assertRaisesRegex(ValueError,'METRIC',build,p)
 def test_discover(self):
  x=build();self.assertEqual(x.discover('fixture-system')['total'],1);self.assertEqual(x.discover('nonesuch')['total'],0);self.assertRaises(ValueError,x.discover,'',101,0)
 def test_manifest(self):
  with tempfile.TemporaryDirectory() as td:
   path=Path(td)/"context.json";raw=json.dumps(fixture()).encode();path.write_bytes(raw);g=graph();self.assertEqual(ContextBridge.from_manifest(g,{"path":str(path),"sha256":digest(raw)}).audit()["proposed_actions"],1);self.assertRaisesRegex(ValueError,"CONTEXT_MANIFEST",ContextBridge.from_manifest,g,{"path":str(path)});self.assertRaisesRegex(ValueError,"CONTEXT_PRIVATE_PATH",ContextBridge.from_manifest,g,{"path":str(Path(__file__)),"sha256":digest(raw)})
 def test_work_dispatch(self):
  g=graph();w=WorkExplorer(onet=g,technology=build(g=g));self.assertTrue(w.dispatch('/api/work/sources',{})['technology_available']);self.assertEqual(w.dispatch('/api/work/technology',{'q':'fixture-system'})['total'],1);self.assertEqual(w.dispatch('/api/work/technology-task',{'id':REF})['task']['id'],REF);self.assertEqual(w.dispatch('/api/work/technology-evidence',{'id':'test:T1'})['total'],1);self.assertRaises(ValueError,w.dispatch,'/api/work/technology',{'unknown':'1'})
 def test_work_missing_configuration(self):
  w=WorkExplorer(onet=graph());self.assertNotIn('technology_available',w.dispatch('/api/work/sources',{}));self.assertRaisesRegex(ValueError,'TECHNOLOGY_UNAVAILABLE',w.dispatch,'/api/work/technology',{});self.assertRaisesRegex(ValueError,'TECHNOLOGY_GRAPH_MISMATCH',WorkExplorer,onet=graph(),technology=build())
if __name__=='__main__':unittest.main()
