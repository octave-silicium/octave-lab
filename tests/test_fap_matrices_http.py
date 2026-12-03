"""Read-only private route tests; no data publication."""
import os,unittest,threading,json
from pathlib import Path
from urllib.parse import urlencode
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection
from pipeline.explorer import make_handler
from pipeline.work_explorer import WorkExplorer
from pipeline.fap_matrices import FapMatrices,SNAPSHOT,PINS

class HTTP(unittest.TestCase):
    def test_opt_in_required(self):
        x=WorkExplorer();self.assertNotIn('fap_matrices_available',x.dispatch('/api/work/sources',{}));self.assertRaisesRegex(ValueError,'MATRIX_UNAVAILABLE',x.dispatch,'/api/work/fap-matrix/audit',{})

@unittest.skipUnless(os.getenv('OCTAVE_FAP_MATRIX_TEST_DIR'),'Private pinned originals not supplied')
class RealHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pipeline.private_lot import PrivateLot
        p=Path(os.environ['OCTAVE_FAP_MATRIX_TEST_DIR']);lot=PrivateLot(p/'g2.sqlite',SNAPSHOT,cross_thread=True)
        spec={k:{'path':str(p/n),'sha256':PINS[k]} for k,n in [('current','fap_pcs.xlsx'),('historical','fap_historical.xlsx')]}
        cls.x=WorkExplorer(esco=lot,fap_matrices=FapMatrices.from_manifest(spec,lot));cls.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(None,work=cls.x));cls.t=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.t.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.t.join();cls.x.close()
    def get(self,path,q=None,headers=None):
        c=HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
        try:
            c.request('GET',path+('?' + urlencode(q) if q else ''),headers=headers or {});r=c.getresponse();return r.status,json.loads(r.read()),dict(r.getheaders())
        finally:c.close()
    def test_search_and_distribution(self):
        self.assertTrue(self.get('/api/work/sources')[1]['fap_matrices_available']);s,d,_=self.get('/api/work/fap-matrix/search',{'scheme':'PCS2020','level':341,'q':'menuisiers'});self.assertEqual(s,200);self.assertIn('21B3',{r['id'] for r in d['rows']});s,d,h=self.get('/api/work/fap-matrix/distribution',{'scheme':'PCS2020','level':341,'id':'21B3'});self.assertEqual(s,200);self.assertEqual(h['Cache-Control'],'no-store');self.assertTrue(d['rows']);self.assertIsNone(d['inverse_probability'])
    def test_audit_and_rejections(self):
        self.assertEqual(self.get('/api/work/fap-matrix/audit')[1]['rows'],12618);self.assertEqual(self.get('/api/work/fap-matrix/audit',headers={'Sec-Fetch-Site':'cross-site'})[0],403);self.assertEqual(self.get('/api/work/fap-matrix/audit',headers={'Host':'external.example'})[0],403);self.assertEqual(self.get('/api/work/fap-matrix/distribution',{'scheme':'PCS2020','level':341,'id':'wrong'})[0],400);self.assertEqual(self.get('/api/work/fap-matrix/reverse',{'scheme':'PCS2020','level':341,'id':'21B3'})[0],400)
if __name__=='__main__':unittest.main()
