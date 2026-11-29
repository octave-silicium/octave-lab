import copy,json,threading,unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from pipeline import explorer,explorer_read,work_explorer,work_query,work_reverse
from pipeline.active_catalog import VaultExplorer
from tools.architecture_guard import validate
from tools.architecture_map import scan

ROOT=Path(__file__).resolve().parents[1]
POLICY=json.loads((ROOT/"governance/software_architecture_v1.json").read_text())

class ArchitectureBoundaryTests(unittest.TestCase):
    def fixture(self):
        names=["economic_core","economic_calculations","economic_shared_state","work_query","work_reverse","explorer_read","explorer","active_catalog"]
        return {"pipeline/"+n+".py":b"" for n in names}
    def test_static_policy_fixture(self):
        r=validate(scan(self.fixture()),POLICY)
        self.assertEqual(r["decision"],"PASS_STATIC_BOUNDARIES_ONLY")
        self.assertFalse(r["publication_authorized"])
    def test_reject_cycle(self):
        f=self.fixture()
        f["pipeline/explorer.py"]=b"from .active_catalog import x\n"
        f["pipeline/active_catalog.py"]=b"from .explorer import x\n"
        with self.assertRaisesRegex(ValueError,"PIPELINE_IMPORT_CYCLE"):validate(scan(f),POLICY)
    def test_reject_reverse_boundary(self):
        f=self.fixture();f["pipeline/explorer_read.py"]=b"from .explorer import x\n"
        with self.assertRaisesRegex(ValueError,"ARCH_FORBIDDEN_EDGE"):validate(scan(f),POLICY)
    def test_reject_core_dependency(self):
        f=self.fixture();f["pipeline/economic_core.py"]=b"from .active_catalog import x\n"
        with self.assertRaisesRegex(ValueError,"ARCH_PROTECTED_DEPENDENCY"):validate(scan(f),POLICY)
    def test_reject_core_network(self):
        f=self.fixture();f["pipeline/economic_core.py"]=b"from urllib.request import urlopen\nurlopen('fixture')\n"
        with self.assertRaisesRegex(ValueError,"ARCH_PROTECTED_IO"):validate(scan(f),POLICY)
    def test_reject_missing_contract_module(self):
        f=self.fixture();del f["pipeline/work_query.py"]
        with self.assertRaisesRegex(ValueError,"ARCH_MISSING_MODULE"):validate(scan(f),POLICY)
    def test_legacy_imports(self):
        for name in ("Explorer","LazyExplorer","series_key","archive_catalog","load_source","LABELS","DIM_LABELS","VERSION"):
            self.assertIs(getattr(explorer,name),getattr(explorer_read,name),name)
        self.assertTrue(issubclass(VaultExplorer,explorer.LazyExplorer))
        self.assertIs(work_explorer.norm,work_query.norm)
        self.assertIs(work_reverse.bounded,work_query.bounded)
    def test_native_query_bounds(self):
        self.assertEqual(work_query.norm("ÉCOLE"),"ecole")
        for args in [("",True,0),("",0,0),("",101,0),("",1,True),("",1,-1),("",1,20001),("x"*161,1,0)]:
            with self.assertRaisesRegex(ValueError,"QUERY"):work_query.bounded(*args)
        work_query.bounded("x"*160,100,20000)
    def test_real_loopback_transport_and_refusals(self):
        reader=explorer_read.LazyExplorer()
        server=ThreadingHTTPServer(("127.0.0.1",0),explorer.make_handler(reader))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def req(path,headers=None):
            c=HTTPConnection("127.0.0.1",server.server_port,timeout=5)
            try:
                c.request("GET",path,headers=headers or {})
                r=c.getresponse();return r.status,json.loads(r.read()),r.getheader("Content-Security-Policy")
            finally:c.close()
        try:
            status,out,csp=req("/api/sources")
            self.assertEqual(status,200);self.assertEqual(out["version"],"0.4.0")
            self.assertEqual(out["sources"],reader.sources());self.assertEqual(out["mode"],"LOCAL_INTERNAL")
            self.assertIn("frame-ancestors 'none'",csp)
            self.assertEqual(req("/api/sources",{"Host":"invalid.example"})[0],403)
            self.assertEqual(req("/api/sources",{"Sec-Fetch-Site":"cross-site"})[0],403)
            self.assertEqual(req("/api/discover?source=x&source=y")[0],400)
            self.assertEqual(req("/api/private/status")[0],404)
            self.assertEqual(req("/api/work/sources")[0],404)
            self.assertEqual(req("/api/unknown")[0],404)
        finally:server.shutdown();server.server_close();thread.join(5)
