import unittest
from fractions import Fraction as F
from pipeline.economic_automation_reference import reference, free_entry

BASE=dict(n=7,labor=1,wage=1,cost=".3",friction=1,spending=".5",replacement=".3",autonomous=10,scope="synthetic figure 2")

class AutomationReferenceTests(unittest.TestCase):
    def calc(self, **kw):
        return reference(**(BASE|kw))
    def test_figure2(self):
        r=self.calc()
        self.assertEqual(r['nash'],['13/20']*2)
        self.assertEqual(r['cooperative'],['7/20']*2)
        self.assertEqual(F(r['nash_totals']['owner_profit']),F('6.61375'))
        self.assertEqual(F(r['cooperative_totals']['owner_profit']),F('6.92875'))
        self.assertEqual(F(r['nash_totals']['worker_income']),F('3.815'))
        self.assertEqual(F(r['cooperative_totals']['worker_income']),F('5.285'))
        self.assertEqual(F(r['profit_gap_vs_cooperative']),F('.315'))
        self.assertGreater(F(r['profit_change_vs_no_automation']),0)
        self.assertEqual(r['publication'],'BLOCK_PUBLICATION')
    def test_interior_wedge_and_tax(self):
        r=self.calc()
        self.assertEqual(r['rate_gap'],['3/10']*2)
        self.assertEqual(r['tax_or_subsidy'],'3/10')
        self.assertEqual(r['tax_current_recycling'],'21/65')
        self.assertEqual(r['corrected_rate_precommitted_rebate'],r['cooperative'])
    def test_monopoly(self):
        r=self.calc(n=1)
        self.assertEqual(r['nash'],r['cooperative'])
        self.assertEqual(r['marginal_externality'],'0')
        self.assertIsNone(self.calc(n=1,spending=1)['tax_current_recycling'])
    def test_sign_reversal(self):
        self.assertEqual(self.calc(replacement=1)['rate_gap'],['0','0'])
        r=self.calc(replacement='1.2')
        self.assertLess(F(r['rate_gap'][0]),0)
        self.assertLess(F(r['tax_or_subsidy']),0)
        self.assertEqual(r['corrected_rate_precommitted_rebate'],r['cooperative'])
    def test_corners(self):
        self.assertEqual(self.calc(cost=1)['nash'],['0','0'])
        r=self.calc(cost=0,friction='.2')
        self.assertTrue(r['both_full'])
        self.assertEqual(r['rate_gap'],['0','0'])
        self.assertEqual(r['marginal_externality'],'3/10')
        self.assertIsNone(r['interior_gap_formula'])
    def test_frictionless(self):
        r=self.calc(cost='.8',friction=0)
        self.assertTrue(r['prisoners_dilemma_frictionless'])
        self.assertEqual(r['nash'],['1','1'])
        self.assertEqual(r['cooperative'],['0','0'])
        self.assertEqual(self.calc(cost='.95',friction=0)['nash'],['0','1'])
        self.assertIsNone(self.calc(cost='.95',friction=0)['nash_totals'])
    def test_planner(self):
        self.assertEqual(self.calc(worker_weight=1)['weighted_planner'],['0','0'])
        self.assertEqual(self.calc(worker_weight=1,replacement=1)['weighted_planner'],['0','1'])
        self.assertEqual(self.calc(worker_weight=1,replacement='1.2')['weighted_planner'],['1','1'])
    def test_coalitions(self):
        self.assertEqual(self.calc(coalition_size=4)['coalition_rate'],['1/2']*2)
        self.assertEqual(self.calc(coalition_size=7)['coalition_rate'],self.calc()['cooperative'])
    def test_recycling(self):
        r=self.calc(profit_share='.8',capital_recycling='.4')
        self.assertEqual(r['worker_sharing']['effective_n'],'23/5')
        self.assertEqual(r['worker_sharing']['nash'],r['capital_recycling']['nash'])
        self.assertLess(F(r['worker_sharing']['nash'][0]),F(r['nash'][0]))
    def test_productivity(self):
        r=self.calc(productivity='1.25')['productivity_extension']
        lo,hi=map(F,r['nash'])
        self.assertLessEqual(hi-lo,F(1,2**64))
        self.assertAlmostEqual(float((lo+hi)/2),.9288,places=3)
        self.assertEqual(self.calc(productivity=2)['productivity_extension']['nash'],['1','1'])
    def test_wages(self):
        r=self.calc(wage_decline='.5')['wage_extension']
        self.assertAlmostEqual(float(F(r['nash'][0])),.4406779661,places=9)
        self.assertAlmostEqual(float(F(r['cooperative'][0])),.2641509434,places=9)
    def test_weighted_wages(self):
        r=self.calc(wage_decline='.5',worker_weight='.3')['wage_extension']
        self.assertAlmostEqual(float(F(r['weighted_planner'][0])),.04255319149,places=9)
        self.assertIsNone(self.calc(wage_decline='.5',worker_weight='.99')['wage_extension']['weighted_planner'])
    def test_recycling_domain(self):
        with self.assertRaisesRegex(ValueError,'RECYCLING_NONNEGATIVE_PROFIT_DOMAIN'):
            self.calc(autonomous=0,profit_share='.1')
    def test_grid_invariants(self):
        for n in (1,2,7,50):
            for k in ('0','.2','1'):
                for c in ('0','.3','.8','1'):
                    for eta in ('0','.3','1','1.2'):
                        r=self.calc(n=n,friction=k,cost=c,replacement=eta)
                        self.assertEqual(r['corrected_rate_precommitted_rebate'],r['cooperative'])
                        ne,co=map(lambda a:tuple(map(F,a)),(r['nash'],r['cooperative']))
                        self.assertTrue(all(0<=a<=1 for a in ne+co))
                        if ne[0]==ne[1] and co[0]==co[1]:
                            self.assertGreaterEqual(F(r['profit_gap_vs_cooperative']),0)
                            if F(eta)<1: self.assertGreaterEqual(ne[0],co[0])
                            elif F(eta)>1: self.assertLessEqual(ne[0],co[0])
    def test_entry(self):
        args=dict(labor=1,wage=1,cost='.7',friction=0,spending=1,replacement='.2',autonomous=10,entry_cost='2.9',scope='synthetic P7')
        r=free_entry(**args)
        self.assertEqual(r['n'],2)
        self.assertTrue(r['entry_deterred_by_automation'])
        self.assertEqual(r['automation'],['0','0'])
        self.assertEqual(free_entry(**(args|{'entry_cost':'1'}))['n'],6)
        self.assertEqual(free_entry(**(args|{'friction':'.2'}))['n'],3)
    def test_reject_invalid(self):
        for kw in [dict(n=True),dict(cost=.3),dict(scope=''),dict(profit_share=1),dict(capital_recycling=1),dict(replacement='1.2',productivity=2),dict(wage_decline=1),dict(spending=0)]:
            with self.assertRaises((ValueError,TypeError)):
                self.calc(**kw)

if __name__=='__main__': unittest.main()
