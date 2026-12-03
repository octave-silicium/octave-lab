import unittest
from pipeline.work_action_screen import RULES, screen, resolve_onet_task

class TestScreen(unittest.TestCase):
    def test_examples(self):
        fold,bottle,pipe,hammer=RULES
        cases=[
            (fold,'Folding yellow shirt','Commercial laundry floor','ACTION_CANDIDATE'),
            (fold,'Placing folded shirt','Commercial laundry floor','RELATED_UNRESOLVED'),
            (fold,'Iron and fold striped shirt','Commercial laundry floor','RELATED_UNRESOLVED'),
            (fold,'Folding first side of green t-shirt','Commercial laundry floor','RELATED_UNRESOLVED'),
            (fold,'Fold shirt','Laboratory bench work','CONTEXT_UNRESOLVED'),
            (fold,'Fold cardboard box','Commercial laundry floor','NO_LEXICAL_SIGNAL'),
            (bottle,'Unscrewing bottle cap','Laboratory bench work','ACTION_CANDIDATE'),
            (bottle,'Loosening bottle cap','Laboratory bench work','RELATED_UNRESOLVED'),
            (bottle,'Tighten bottle cap','Laboratory bench work','RELATED_UNRESOLVED'),
            (bottle,'Unscrew valve cover bolt','Building systems trades','NO_LEXICAL_SIGNAL'),
            (pipe,'Loosen wall pipe fitting','Sink, shower & toilet fixes','NO_MATCHED_BENCHMARK'),
            (pipe,'Loosening axle nut with ratchet','Auto shop & fuel station work','CONTEXT_UNRESOLVED'),
            (hammer,'Hammer nail through plank','Building site & renovation crew','ACTION_CANDIDATE'),
            (hammer,'Prepare hammer and nail','Building site & renovation crew','RELATED_UNRESOLVED'),
            (hammer,'Hammering nail out','Building site & renovation crew','RELATED_UNRESOLVED'),
            (hammer,'Do not hammer nail','Building site & renovation crew','RELATED_UNRESOLVED'),
        ]
        for rule,text,context,expected in cases:
            with self.subTest(text=text): self.assertEqual(screen(rule,text,context),expected)
    def test_missing(self):
        with self.assertRaises(ValueError): screen(RULES[0],'','x')
    def test_no_graph(self):
        self.assertIsNone(resolve_onet_task(None,RULES[0]))
    def test_resolver(self):
        rule=RULES[0]
        task={'id':'onet:31.0:task:51-6011.00:99999999','label':rule.onet[1]}
        class G:
            def __init__(self,n,version='31.0'): self.n=n;self.version=version
            def profile(self,code): return {'version':self.version,'geography':'US','tasks':[{'task':task}]*self.n}
        self.assertEqual(resolve_onet_task(G(1),rule),task)
        self.assertIsNone(resolve_onet_task(G(2),rule))
        self.assertIsNone(resolve_onet_task(G(0),rule))
        self.assertIsNone(resolve_onet_task(G(1,'30.0'),rule))

class TestRefinement(unittest.TestCase):
    def test_refine(self):
        from pipeline.work_action_screen import review_scope
        fold,bottle,pipe,hammer=RULES
        cases=[
            (fold,'Fold a T-shirt','Commercial laundry floor','SPECIFIC_OBJECT_OR_GOAL_SIGNAL'),
            (fold,'Fold a polo shirt','Commercial laundry floor','OBJECT_OR_GOAL_UNRESOLVED'),
            (bottle,'Unscrew ink bottle cap','Laboratory bench work','OBJECT_OR_GOAL_UNRESOLVED'),
            (bottle,'Unscrewing water bottle cap','Laboratory bench work','SPECIFIC_OBJECT_OR_GOAL_SIGNAL'),
            (pipe,'Tightening fan shaft nut','Building systems trades','RIVAL_OBJECT_CONTEXT'),
            (pipe,'Unscrew kitchen drain pipe','Building systems trades','PLUMBING_CUE_NO_MATCHED_BENCHMARK'),
            (pipe,'Tighten second nut','Sink, shower & toilet fixes','OBJECT_CONTEXT_UNRESOLVED'),
            (hammer,'Hammer nail through plank','Building site & renovation crew','SPECIFIC_OBJECT_OR_GOAL_SIGNAL'),
            (hammer,'Hammering nails with mallet','Building site & renovation crew','OBJECT_OR_GOAL_UNRESOLVED'),
        ]
        for rule,text,ctx,want in cases:
            with self.subTest(text=text): self.assertEqual(review_scope(rule,text,ctx),want)
    def test_no_native_crosswalk(self):
        from pipeline.work_action_screen import propose_onet_crosswalk
        self.assertIsNone(propose_onet_crosswalk(None,RULES[0],'Fold T-shirt','Commercial laundry floor','source',None))


class TestContract(unittest.TestCase):
    def test_existing_crosswalk_contract(self):
        from pipeline.work_actions import Evidence, Crosswalk
        from pipeline.work_action_screen import propose_onet_crosswalk
        rule=RULES[0]
        class G:
            def profile(self,code):
                return {'version':'31.0','geography':'US','tasks':[{'task':{'id':'onet:31.0:task:51-6011.00:99999999','label':rule.onet[1]}}]}
        e=Evidence('fixture','row:1','a'*64,'REFERENCE')
        row=propose_onet_crosswalk(G(),rule,'Fold a T-shirt','Commercial laundry floor','fixture:step:1',e)
        self.assertIsInstance(row,Crosswalk)
        self.assertEqual((row.relation,row.status),('RELATED','PROPOSED'))
        self.assertIsNone(propose_onet_crosswalk(G(),rule,'Fold polo shirt','Commercial laundry floor','fixture:step:1',e))
        with self.assertRaises(ValueError):
            propose_onet_crosswalk(G(),rule,'Fold a T-shirt','Commercial laundry floor','fixture:step:1',None)
    def test_no_transfer(self):
        from pipeline.work_action_screen import review_disposition
        for rule,text,ctx in [(RULES[0],'Fold T-shirt','Commercial laundry floor'),(RULES[2],'Unscrew drain pipe','Building systems trades')]:
            x=review_disposition(rule,text,ctx)
            self.assertTrue(x['requires_independent_review'])
            self.assertTrue(x['unresolved_dimensions'])
            self.assertIsNone(x['field_transfer'])
            self.assertIsNone(x['automation_score'])
            self.assertIsNone(x['economic_calibration'])
        self.assertIsNone(x['candidate_benchmark'])

if __name__=='__main__': unittest.main()
