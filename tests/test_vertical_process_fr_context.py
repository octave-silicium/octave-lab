import json,unittest,os,copy
from pathlib import Path
from pipeline.international_crosswalk import InternationalCrosswalk,PINS,EXT,BLOCK
from pipeline.vertical_process_fr_context import project,digest,PORTFOLIO_PIN,COMMON,EXTRA,REVIEW

class Contract(unittest.TestCase):
    def test_requirements(self):
        self.assertEqual(len(REVIEW),9);self.assertEqual(len(COMMON),len(set(COMMON)));self.assertEqual(set(EXTRA),{'DIGITAL','PHYSICAL'})
    def test_wrong_crosswalk(self):
        with self.assertRaisesRegex(ValueError,'CONTEXT_CROSSWALK'):project(b'bad',None,b'',b'')

@unittest.skipUnless(os.getenv('OCTAVE_FR_PROCESS_TEST_DIR'),'Private pinned originals required')
class RealSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d=Path(os.environ['OCTAVE_FR_PROCESS_TEST_DIR']);p=d/'crosswalk';r=d/'references';cls.raw=(d/'portfolio.json').read_bytes();cls.refs={**{k:(r/(k+'.zip')).read_bytes() for k in ('rome','esco_fr','esco_en')},'onet':(p/'onet.zip').read_bytes()};cls.x=InternationalCrosswalk({k:(p/(k+'.'+EXT[k])).read_bytes() for k in PINS},cls.refs);cls.b=project(cls.raw,cls.x,cls.refs['esco_fr'],cls.refs['rome']);cls.rows=cls.b['result']['processes']
    def test_counts(self):
        a=self.b['result']['audit'];self.assertEqual((a['processes'],a['with_selected_context'],a['paths_per_process_total'],a['unique_documentary_paths']),(9,8,344,205));self.assertEqual(a['selected_context_links'],{'ESCO':8,'ROME':9});self.assertEqual(self.b['sha256'],digest(self.b['result']))
    def test_preserved_scope(self):
        orig=json.loads(self.raw)['result']['processes'];self.assertEqual({x['id'] for x in orig},{x['id'] for x in self.rows});self.assertEqual({x['id']:x['native_task'] for x in orig},{x['id']:x['native_task'] for x in self.rows})
    def test_no_inference(self):
        for p in self.rows:
            self.assertEqual(p['publication'],BLOCK);self.assertIsNone(p['technology_eligibility']);self.assertIsNone(p['economic_impact']);self.assertEqual(p['task_equivalence'],'NOT_ESTABLISHED');self.assertEqual(set(p['economic_inputs']),set(COMMON+EXTRA[p['modality']]));self.assertTrue(all(v is None for v in p['economic_inputs'].values()));self.assertTrue(all(e['status']=='PROPOSED_RELATED_CONTEXT_ONLY' for e in p['reviewed_candidates']));self.assertTrue(all(x['composed_relation']=='NOT_ESTABLISHED' for x in p['rome_documentary_paths']))
    def test_gap_is_preserved(self):
        p=next(x for x in self.rows if x['id'].endswith('sort-by-size'));self.assertEqual(p['context_status'],'NO_SELECTED_SUPPORT_IN_SCOPE');self.assertEqual(len(p['rome_documentary_paths']),7);self.assertEqual(p['reviewed_candidates'],[])
    def test_provenance(self):
        for p in self.rows:
            for e in p['reviewed_candidates']:
                self.assertTrue(e['occupation_crosswalks']);self.assertTrue(e['definition_rows']);self.assertTrue(e['relation_rows']);self.assertTrue(e['review_gap']);self.assertTrue(all(r['proof']['row']>=2 and len(r['proof']['member_sha256'])==64 for r in e['relation_rows']))
        p=next(x for x in self.rows if x['id'].endswith('handle-flexible-cable'));self.assertTrue(any(e['competence']=='123277' for e in p['reviewed_candidates']))
    def test_tamper(self):
        with self.assertRaisesRegex(ValueError,'CONTEXT_PORTFOLIO_PIN'):project(self.raw+b' ',self.x,self.refs['esco_fr'],self.refs['rome'])
        with self.assertRaisesRegex(ValueError,'CONTEXT_NATIVE_PIN'):project(self.raw,self.x,self.refs['esco_fr']+b' ',self.refs['rome'])
    def test_deterministic(self):
        self.assertEqual(self.b,project(self.raw,self.x,self.refs['esco_fr'],self.refs['rome']))
