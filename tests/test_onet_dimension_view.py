import unittest
from pipeline import onet_dimensions as od, work_graph as wg
from pipeline.onet_dimension_view import DimensionView

class DimensionTests(unittest.TestCase):
    def fixture(self):
        o='11-1111.00'; t={n:[] for n in od.KEYS}
        t['occupation_data']=[{od.O:o,'Title':'Example','Description':'Example occupation'}]
        t['task_statements']=[{od.O:o,'Task ID':'1','Task':'Example task','Task Type':'Core'}]
        t['gwas_to_iwas_to_dwas']=[{'GWA Element ID':'g','GWA Element Name':'General','IWA Element ID':'i','IWA Element Name':'Intermediate','DWA Element ID':'d','DWA Element Name':'Detailed'}]
        t['tasks_to_dwas']=[{od.O:o,'Task ID':'1','DWA Element ID':'d','Task':'Example task'}]
        t['content_model_reference']=[{od.E:e,'Element Name':e} for e in ('a','b','g','i','d')]
        t['abilities_to_work_activities']=[{'Abilities Element ID':e,'Work Activities Element ID':'g'} for e in ('a','b')]
        t['scales_reference']=[{od.S:'IM','Scale Name':'Importance','Minimum':'1','Maximum':'5'}]
        t['abilities']=[{od.O:o,od.E:e,od.S:'IM','Data Value':'4','Recommend Suppress':flag,'Date':'08/2026','Domain Source':'Analyst'} for e,flag in [('a','N'),('b','Y')]]
        m={n:{'sha256':'a'*64,'rows':len(rows)} for n,rows in t.items()}
        q={'tables':{n:{'issues':{},'sha256':m[n]['sha256']} for n in t}}
        g=wg.Graph({k:t[k] for k in wg.FILES},{k:m[k] for k in wg.FILES})
        return g,t,m,q
    def view(self):return DimensionView(*self.fixture(),'b'*64)
    def test_reciprocity_and_pagination(self):
        v=self.view();uid='onet:31.0:task:11-1111.00:1'
        p=v.task(uid,limit=1);self.assertEqual(p['total'],2);self.assertEqual(p['next_offset'],1)
        q=v.task(uid,limit=1,offset=1);self.assertIsNone(q['next_offset'])
        for row in p['rows']+q['rows']:
            r=v.reverse(row['element'],row['table'])['rows'][0]
            self.assertEqual(r['id'],uid);self.assertEqual(r['paths'],row['paths']);self.assertIsNone(r['task_requirement_value'])
    def test_cache_eviction_and_response_isolation(self):
        v=self.view();v._cache_limit=1
        p=v.reverse('a','abilities');p['rows'][0]['paths'].clear()
        self.assertEqual(len(v.reverse('a','abilities')['rows'][0]['paths']),1)
        v.reverse('b','abilities');self.assertEqual(list(v._reverse_cache),[('abilities','b')])
        v.reverse('a','abilities');self.assertEqual(list(v._reverse_cache),[('abilities','a')])
    def test_withheld_and_scope(self):
        v=self.view();p=v.occupation('11-1111.00','abilities');a,b=p['rows']
        self.assertEqual(a['value'],'4');self.assertIsNone(b['value']);self.assertIsNone(a['observation_date']);self.assertEqual(a['scope'],'OCCUPATION');self.assertEqual(p['geography'],'US');self.assertIsNone(p['automation_score']);self.assertEqual(p['publication'],'BLOCK_PUBLICATION')
    def test_mismatch_refused(self):
        g,t,m,q=self.fixture();g.manifest['task_statements']={'sha256':'c'*64}
        with self.assertRaisesRegex(ValueError,'GRAPH_SOURCE_MISMATCH'):DimensionView(g,t,m,q,'b'*64)
    def test_invalid_queries(self):
        v=self.view()
        for q in [{'source':'rome','id':'a','view':'task-dimensions','table':'abilities'},{'source':'onet','id':'a','view':'bad','table':'abilities'},{'source':'onet','id':'a','view':'task-dimensions','table':'abilities','limit':'101'}]:
            with self.assertRaises(ValueError):v.dispatch('/api/work/reverse',q)
        self.assertEqual(len(v._reverse_cache),0)
    def test_failed_qualification(self):
        g,t,m,q=self.fixture();q['tables']['abilities']['issues']={'BAD':1}
        with self.assertRaisesRegex(ValueError,'QUALIFICATION_REQUIRED'):DimensionView(g,t,m,q,'b'*64)
    def test_missing_data_not_zero(self):
        v=self.view()
        with self.assertRaisesRegex(ValueError,'UNKNOWN_OCCUPATION'):v.occupation('unknown')
        self.assertEqual(v.reverse('a','work_styles')['rows'],[])
        self.assertIsNone(v.reverse('a','work_styles')['task_time_weights'])

if __name__=='__main__':unittest.main()
