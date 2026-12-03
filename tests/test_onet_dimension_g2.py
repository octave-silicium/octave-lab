import unittest
from pipeline.work_explorer import WorkExplorer
from pipeline.work_graph import Graph
import test_onet_dimension_view as fixture

class G2DimensionIntegration(unittest.TestCase):
    def setUp(self):
        self.v=fixture.DimensionTests().view()
        self.g=self.v.graph
        self.x=WorkExplorer(onet=self.g,onet_dimensions=self.v)
        self.old=WorkExplorer(onet=self.g)
    def test_existing_profile_and_sources_unchanged(self):
        q={"source":"onet","id":"11-1111.00"}
        self.assertEqual(self.x.dispatch("/api/work/profile",q),self.old.dispatch("/api/work/profile",q))
        self.assertTrue(self.x.dispatch("/api/work/sources",{})["onet_dimensions_available"])
        self.assertNotIn("onet_dimensions_available",self.old.dispatch("/api/work/sources",{}))
    def test_dispatch_dimensions_and_reverse(self):
        p=self.x.dispatch("/api/work/profile",{"source":"onet","id":"11-1111.00","view":"dimensions","table":"abilities"})
        self.assertEqual(p["total"],2)
        self.assertIsNone(p["rows"][1]["value"])
        uid="onet:31.0:task:11-1111.00:1"
        p=self.x.dispatch("/api/work/profile",{"source":"onet","id":uid,"view":"task-dimensions","limit":"1"})
        row=p["rows"][0]
        r=self.x.dispatch("/api/work/reverse",{"source":"onet","id":row["element"],"table":row["table"],"view":"task-dimensions"})
        self.assertEqual(r["rows"][0]["id"],uid)
        self.assertEqual(r["rows"][0]["paths"],row["paths"])
        self.assertIsNone(r["rows"][0]["task_requirement_value"])
    def test_opt_in_and_wrong_scope(self):
        q={"source":"onet","id":"11-1111.00","view":"dimensions"}
        with self.assertRaisesRegex(ValueError,"ONET_DIMENSIONS_UNAVAILABLE"):self.old.dispatch("/api/work/profile",q)
        with self.assertRaisesRegex(ValueError,"DIMENSION_QUERY"):self.x.dispatch("/api/work/profile",{**q,"source":"rome"})
        with self.assertRaises(ValueError):self.x.dispatch("/api/work/profile",{**q,"limit":"101"})
        with self.assertRaisesRegex(ValueError,"DIMENSION_GRAPH_MISMATCH"):WorkExplorer(onet_dimensions=self.v)
        with self.assertRaisesRegex(ValueError,"DIMENSION_GRAPH_MISMATCH"):WorkExplorer(onet=fixture.DimensionTests().view().graph,onet_dimensions=self.v)
    def test_existing_reverse_unchanged(self):
        q={"source":"onet","id":"onet:31.0:dwa:d"}
        self.assertEqual(self.x.dispatch("/api/work/reverse",q),self.old.dispatch("/api/work/reverse",q))
