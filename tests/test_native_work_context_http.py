"""Loopback integration with actual existing handler; no remote server or publication."""
import json, os, threading, unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection
from urllib.parse import urlencode
from pipeline.explorer import make_handler
from pipeline.work_explorer import WorkExplorer
from pipeline.native_work_context import NativeWorkContext,PINS,BLOCK
from test_native_work_context import build, URI, N

class HTTPTest(unittest.TestCase):
    def setUp(self):
        self.work=WorkExplorer(native_context=build());self.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(None,work=self.work));self.t=threading.Thread(target=self.server.serve_forever,daemon=True);self.t.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.t.join();self.work.close()
    def get(self,path,q=None,headers=None):
        c=HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            c.request('GET',path+('?' + urlencode(q) if q else ''),headers=headers or {});r=c.getresponse();b=r.read();return r.status,json.loads(b),dict(r.getheaders())
        finally:c.close()
    def test_api_round_trip(self):
        self.assertTrue(self.get('/api/work/sources')[1]['native_context_available']);s,d,h=self.get('/api/work/native-context/profile',{'source':'rome','id':'M1899','qualification':'1'});self.assertEqual(s,200);self.assertEqual(d['publication'],BLOCK);self.assertEqual(h['Cache-Control'],'no-store');self.assertEqual(d['fap_path']['rows'][0]['fap'],'M1');s,d,_=self.get('/api/work/native-context/reverse',{'kind':'fap','id':'M1','qualification':'1'});self.assertEqual(s,200);self.assertEqual(d['distinct_occupations'],2)
    def test_reject_cross_site_and_bad_parameters(self):
        self.assertEqual(self.get('/api/work/native-context/audit',headers={'Sec-Fetch-Site':'cross-site'})[0],403);self.assertEqual(self.get('/api/work/native-context/audit',headers={'Host':'not-local.example'})[0],403);self.assertEqual(self.get('/api/work/native-context/profile',{'source':'onet','id':URI})[0],400);self.assertEqual(self.get('/api/work/native-context/reverse?kind=nace&kind=naf&id=62')[0],400);self.assertEqual(self.get('/api/work/native-context/reverse',{'kind':'nace','id':'62'})[0],400)
    def test_opt_in_required(self):
        self.work.native_context=None;self.assertNotIn('native_context_available',self.get('/api/work/sources')[1]);self.assertEqual(self.get('/api/work/native-context/audit')[0],400)

@unittest.skipUnless(os.getenv('OCTAVE_NATIVE_CONTEXT_TEST_DIR'),'Private pinned originals not supplied')
class RealHTTP(HTTPTest):
    def setUp(self):
        from pipeline.rome_graph import load
        from pipeline.private_lot import PrivateLot
        p=Path(os.environ['OCTAVE_NATIVE_CONTEXT_TEST_DIR']);rome=load((p/'rome.zip').read_bytes());lot=PrivateLot(p/'g2.sqlite','6dcb624b8938e58feab132a92770ab4937eb2b2eb780bb85673a014fdfc0935a',cross_thread=True)
        spec={k:{'path':str(p/n),'sha256':PINS[k]} for k,n in [('rome','rome.zip'),('esco_fr','esco_fr.zip'),('esco_en','esco_en.zip'),('fap_rome','fap_rome.csv')]}
        # For this real test the pinned originals can be in a separate private
        # fixture directory. They are never published or stored in the repository.
        ctx=NativeWorkContext.from_manifest(spec,rome=rome,esco=lot)
        self.work=WorkExplorer(rome=rome,esco=lot,native_context=ctx);self.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(None,work=self.work));self.t=threading.Thread(target=self.server.serve_forever,daemon=True);self.t.start()
    def test_api_round_trip(self):
        s,d,_=self.get('/api/work/search',{'source':'rome','q':'M1805'});self.assertEqual(s,200);self.assertTrue(d['rows']);s,d,_=self.get('/api/work/native-context/profile',{'source':'rome','id':'M1805'});self.assertEqual(s,200);self.assertEqual(len(d['fap_path']['rows']),10);self.assertEqual(d['publication'],BLOCK);s,d,_=self.get('/api/work/native-context/reverse',{'kind':'naf','id':'62'});self.assertEqual(s,200);self.assertEqual(d['distinct_occupations'],115);s,d,_=self.get('/api/work/native-context/reverse',{'kind':'nace','id':N});self.assertEqual(s,200);self.assertEqual(d['distinct_occupations'],59);self.assertIsNone(d['employment_weights']);uri=d['rows'][0]['occupation']['id'];s,p,_=self.get('/api/work/native-context/profile',{'source':'esco','id':uri});self.assertEqual(s,200);self.assertIn(N,{r['uri'] for r in p['nace']});self.assertEqual(self.get('/api/work/profile',{'source':'esco','id':uri,'limit':1})[0],200)

if __name__=='__main__':unittest.main()
