import copy
import unittest
from tools.requirements_matrix import project_document, validate

class MatrixTest(unittest.TestCase):
    def setUp(self):
        self.obj={"version":"1","status":"TARGET","entries":[{"id":"M001","status":"OPEN","acceptance":"test"},"a","b"]}
    def rows(self,obj=None):
        return project_document("x","g.json",obj or self.obj,("entries",),"abc")
    def test_exact_record_and_status(self):
        r=self.rows()[0]
        self.assertEqual(r["record"],self.obj["entries"][0])
        self.assertEqual(r["original_status"],"OPEN")
        self.assertEqual(r["source"]["pointer"],"/entries/0")
    def test_namespace(self):
        self.assertNotEqual(self.rows()[0]["id"],project_document("y","g.json",self.obj,("entries",),"abc")[0]["id"])
    def test_unnamed_reorder_identity(self):
        obj=copy.deepcopy(self.obj)
        obj["entries"].reverse()
        self.assertEqual({r["id"] for r in self.rows()}, {r["id"] for r in self.rows(obj)})
    def test_reject_duplicate(self):
        rows=self.rows()
        with self.assertRaises(ValueError): validate(rows+rows)
    def test_reject_drift(self):
        rows=self.rows()
        rows[0]["record"]={"id":"M001","status":"CLOSED"}
        with self.assertRaises(ValueError): validate(rows)
    def test_reject_promotion(self):
        rows=self.rows()
        rows[0]["qualification_promoted"]=True
        with self.assertRaises(ValueError): validate(rows)
    def test_map_pointer_escaping(self):
        rows=project_document("z","g.json",{"entries":{"a/b~c":"v"}},("entries",),"abc")
        self.assertEqual(rows[0]["source"]["pointer"],"/entries/a~1b~0c")


class C2MatrixTest(unittest.TestCase):
    def fixtures(self):
        main={"axes":[{"id":"A1","concept":"axis"}],"entries":[],"scenarios":[]}
        detail={"axes":[{"id":"A1","phenomena":["effect"],"models":[],"data_sources":[],"outputs":[]}],
                "bibliography":[],"examples":[]}
        gap={"entries":[{"id":"GAP02-PH01","kind":"phenomenon","label":"gap","refs":["A1","M001"]}]}
        ledger={"entries":[{"id":"A1","label":"axis","kind":"axis"},{"id":"A1-PH01","label":"effect","kind":"phenomenon"},
                           {"id":"GAP02-PH01","label":"gap","kind":"phenomenon"}]}
        return main,detail,gap,ledger
    def test_exact_origins_and_refusal(self):
        from tools.requirements_matrix import postlab_origins,bind_postlab_origins
        main,detail,gap,ledger=self.fixtures()
        origins=postlab_origins(main,detail,gap)
        rows=project_document("postlab","ledger.json",ledger,("entries",),"abc")
        bindings=bind_postlab_origins(rows,origins,"abc")
        self.assertEqual(len(bindings),3)
        self.assertEqual(origins["A1-PH01"]["pointer"],"/axes/0/phenomena/0")
        self.assertEqual(origins["GAP02-PH01"]["pointer"],"/entries/0")
        with self.assertRaisesRegex(ValueError,"coverage"): bind_postlab_origins(rows[:-1],origins,"abc")
        rows[0]["record"]["label"]="changed"
        with self.assertRaisesRegex(ValueError,"label/kind"): bind_postlab_origins(rows,origins,"abc")
    def test_declared_links_avoid_alias_ambiguity(self):
        from tools.requirements_matrix import c2_declared_links
        main,detail,gap,ledger=self.fixtures()
        rows=project_document("postlab","l.json",ledger,("entries",),"abc")
        rows+=project_document("postlab_definition","d.json",main,("axes",),"abc")
        rows+=project_document("postlab_gap","g.json",gap,("entries",),"abc")
        rows+=project_document("architecture","a.json",{"mechanisms":[{"id":"M001"}]},("mechanisms",),"abc")
        links,unresolved=c2_declared_links(rows)
        self.assertFalse(unresolved)
        self.assertEqual({x["target"] for x in links},{"postlab:entries:A1","architecture:mechanisms:M001"})
        rows=[x for x in rows if x["namespace"]!="architecture"]
        _,unresolved=c2_declared_links(rows)
        self.assertEqual(unresolved[0]["declared_target"],"M001")
    def test_reference_status_never_adjudicated(self):
        from tools.requirements_matrix import reference_inventory
        obj={"requirements":[{"id":"QA","evidence":[{"ref":"tests/test_x.py"},
            {"ref":"https://example.org/source"},{"ref":"missing.py"}]}]}
        rows=project_document("engineering","e.json",obj,("requirements",),"abc")
        refs=reference_inventory(rows,{"tests/test_x.py":"blob123"})
        self.assertEqual([x["reference_status"] for x in refs],[
            "TRACKED_AT_PINNED_COMMIT","EXTERNAL_LOCATOR_NOT_FETCHED","UNRESOLVED_LOCATOR"])
        self.assertEqual(refs[0]["git_object"],"blob123")
        self.assertTrue(all(x["evidence_adjudicated"] is False for x in refs))


    def test_gap_group_membership_is_not_an_axis_or_missing_id(self):
        from tools.requirements_matrix import c2_declared_links,bind_gap_group
        main,detail,gap,ledger=self.fixtures()
        gap["id"]="POSTLAB-GAP-002"
        ledger["entries"][-1]["axes"]=["GAP-002"]
        rows=project_document("postlab","l.json",ledger,("entries",),"abc")
        _,unresolved=c2_declared_links(rows)
        groups,remaining=bind_gap_group(unresolved,rows,gap,"abc")
        self.assertEqual(len(groups),1)
        self.assertEqual(groups[0]["relation"],"DECLARED_GROUP_MEMBERSHIP")
        self.assertEqual(groups[0]["group_source"]["pointer"],"/id")
        self.assertFalse(remaining)
        fake=copy.deepcopy(ledger)
        fake["entries"][0]["axes"]=["GAP-002"]
        rows=project_document("postlab","l.json",fake,("entries",),"abc")
        _,unresolved=c2_declared_links(rows)
        groups,remaining=bind_gap_group(unresolved,rows,gap,"abc")
        self.assertEqual(len(groups),1)
        self.assertEqual(len(remaining),1)
        self.assertEqual(remaining[0]["source"],"postlab:entries:A1")
        gap["id"]="FAKE"
        with self.assertRaisesRegex(ValueError,"identity"):bind_gap_group(unresolved,rows,gap,"abc")
