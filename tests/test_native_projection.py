import unittest
from pipeline.native_projection import Node, Proof, Edge, Revision, NativeProjection

p=Proof('synthetic.csv','a'*64,2,'fr')
def n(i,kind='skill',source='ESCO',version='fixture-v1'):return Node(source,version,kind,i)
def e(a,b,r='SKILL_BROADER',proofs=(p,),rank=None):return Edge(a,b,r,proofs,rank)
class TestProjection(unittest.TestCase):
    def test_inverse_preserves_direction_and_proof(self):
        a,b=n('a'),n('b');g=NativeProjection([a,b],[e(a,b)])
        self.assertEqual(g.neighbors(a,'out')['rows'],g.neighbors(b,'in')['rows']);self.assertEqual(g.neighbors(b,'out')['total'],0)
        self.assertEqual(g.neighbors(a,'out')['rows'][0]['proofs'][0]['logical_record'],2)
    def test_mobility_not_symmetrized(self):
        a,b=[n(i,'occupation','ROME') for i in 'ab'];g=NativeProjection([a,b],[e(a,b,'ROME_MOBILITY',rank='2')])
        self.assertEqual(g.neighbors(b,'out')['total'],0);self.assertIsNone(g.neighbors(a,'out')['probability'])
    def test_reciprocal_mobility_legitimate(self):
        a,b=[n(i,'occupation','ROME') for i in 'ab'];g=NativeProjection([a,b],[e(a,b,'ROME_MOBILITY'),e(b,a,'ROME_MOBILITY')]);self.assertEqual(g.audit()['source_edges'],2)
    def test_optional_self_quarantine(self):
        a=n('a');g=NativeProjection([a],[e(a,a,'SKILL_OPTIONAL')]);self.assertEqual(g.quarantined()['total'],1);self.assertEqual(g.neighbors(a,'out')['total'],0)
    def test_hierarchy_cycle(self):
        a,b=n('a'),n('b');self.assertRaisesRegex(ValueError,'HIERARCHY_CYCLE',NativeProjection,[a,b],[e(a,b),e(b,a)])
    def test_skill_relations_not_hierarchy(self):
        a,b=n('a'),n('b');self.assertEqual(NativeProjection([a,b],[e(a,b,'SKILL_ESSENTIAL'),e(b,a,'SKILL_OPTIONAL')]).audit()['source_edges'],2)
    def test_orphan(self):
        a,b=n('a'),n('b');self.assertRaisesRegex(ValueError,'ORPHAN_EDGE',NativeProjection,[a],[e(a,b)])
    def test_duplicate(self):
        a,b=n('a'),n('b');self.assertRaisesRegex(ValueError,'DUPLICATE_EDGE',NativeProjection,[a,b],[e(a,b),e(a,b)])
    def test_two_language_proofs_not_two_edges(self):
        a,b=n('a'),n('b');q=Proof('synthetic_en.csv','b'*64,2,'en');g=NativeProjection([a,b],[e(a,b,proofs=(p,q))]);self.assertEqual(g.audit()['source_edges'],1);self.assertEqual(len(g.neighbors(a,'out')['rows'][0]['proofs']),2)
    def test_cross_version(self):
        self.assertRaisesRegex(ValueError,'CROSS_SOURCE_OR_VERSION',e,n('a'),n('b',version='v2'))
    def test_cross_source(self):
        self.assertRaisesRegex(ValueError,'CROSS_SOURCE_OR_VERSION',e,n('a'),n('b',source='ROME'))
    def test_wrong_kind(self):
        self.assertRaisesRegex(ValueError,'EDGE_KIND',e,n('a','occupation'),n('b'))
    def test_rome_level_direction(self):
        self.assertRaisesRegex(ValueError,'ROME_LEVEL_DIRECTION',e,n('a','domain','ROME'),n('b','macro','ROME'),'ROME_BROADER')
    def test_revision_no_current_node_no_application(self):
        r=Revision('v1','v2','removed-uri','altLabel','Removed','old',None,'fr',p);g=NativeProjection([],[],[r]);self.assertFalse(g.revisions('removed-uri')['applied']);self.assertEqual(g.audit()['nodes'],0)
    def test_revision_duplicates_by_locator(self):
        r=Revision('v1','v2','uri','altLabel','Added',None,'x','fr',p);self.assertRaisesRegex(ValueError,'DUPLICATE_EVENT_LOCATOR',NativeProjection,[],[],[r,r])
    def test_unknown_node(self):self.assertRaisesRegex(ValueError,'UNKNOWN_NODE',NativeProjection([],[]).neighbors,n('a'),'out')
    def test_pagination(self):
        a,b,c=map(n,'abc');g=NativeProjection([a,b,c],[e(a,c),e(a,b)]);self.assertEqual(g.neighbors(a,'out',limit=1)['next_offset'],1);self.assertEqual(g.neighbors(a,'out',limit=1,offset=1)['rows'][0]['destination']['native_id'],'c');self.assertRaisesRegex(ValueError,'PAGINATION',g.neighbors,a,'out',limit=0)
    def test_bad_proof(self):self.assertRaisesRegex(ValueError,'PROVENANCE',Proof,'x','not-a-hash',1)
    def test_unexpected_self_edge(self):
        a=n('a');self.assertRaisesRegex(ValueError,'SELF_EDGE',NativeProjection,[a],[e(a,a)])
if __name__=='__main__':unittest.main()
