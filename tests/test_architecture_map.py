import unittest
from tools.architecture_map import scan,components,import_base
import ast

class ArchitectureMapTest(unittest.TestCase):
    def test_relative_alias_and_calls(self):
        r=scan({"pipeline/a.py":b"from . import b as bb\nbb.f()\nfrom .b import f as g\ng()\n","pipeline/b.py":b"def f(): pass\n"})
        self.assertEqual(r["summary"]["pipeline_import_edges"],1)
        self.assertEqual(r["summary"]["syntactic_call_sites"],2)
    def test_cycles_and_self(self):
        r=scan({"pipeline/a.py":b"from .b import f\n","pipeline/b.py":b"from .a import f\n","pipeline/c.py":b"import pipeline.c\n"})
        self.assertEqual(r["summary"]["cycles_pipeline"],[["pipeline.a","pipeline.b"]])
    def test_nested_relative(self):
        r=scan({"pipeline/sub/__init__.py":b"from .. import a\n","pipeline/a.py":b"x=1\n"})
        self.assertEqual(r["summary"]["pipeline_import_edges"],1)
    def test_indicators_not_certification(self):
        r=scan({"pipeline/a.py":b"from urllib.request import urlopen as get\nget('fixture')\np.write_text('fixture')\n"})
        self.assertIn("network",r["nodes"][0]["indicators"])
        self.assertIn("filesystem_write_suffix",r["nodes"][0]["indicators"])
        self.assertFalse(r["summary"]["publication_authorized"])
    def test_exact_clone(self):
        body=b"(x):\n    a=x+1\n    b=a*2\n    c=b+3\n    d=c*4\n    return d\n"
        r=scan({"pipeline/a.py":b"def f"+body,"pipeline/b.py":b"def g"+body})
        self.assertEqual(r["summary"]["pipeline_clone_groups"],1)
    def test_parse_failure_and_unresolved(self):
        r=scan({"pipeline/a.py":b"from .missing import f\n","pipeline/b.py":b"def broken("})
        self.assertEqual(r["summary"]["parse_errors"],1)
        self.assertEqual(r["summary"]["unresolved_local_imports"],1)
    def test_ambiguous_alias(self):
        r=scan({"pipeline/a.py":b"from .b import f as g\nfrom .c import f as g\ng()\n","pipeline/b.py":b"def f(): pass\n","pipeline/c.py":b"def f(): pass\n"})
        self.assertEqual(r["summary"]["syntactic_call_sites"],0)

    def test_local_requests_dict_not_network(self):
        r=scan({"pipeline/a.py":b"def f(requests):\n    return requests.items()\n"})
        self.assertNotIn("network",r["nodes"][0]["indicators"])
    def test_imported_requests_detected(self):
        r=scan({"pipeline/a.py":b"import requests as rq\nrq.get('fixture')\n"})
        self.assertIn("network",r["nodes"][0]["indicators"])
