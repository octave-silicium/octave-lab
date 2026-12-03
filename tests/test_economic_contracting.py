import unittest
from fractions import Fraction as F
from pipeline.economic_contracting import base,selective,response,continuous

class Base(unittest.TestCase):
    def run_base(self,p='1/5',ch=20,d=100,ban=True,c0=1,c1=2):
        return base(p=p,c0=c0,c1=c1,ch=ch,r=d-1,l=1,ban_possible=ban)
    def test_props(self):
        for n,ch,d in [(1,5,100),(2,5,30),(3,20,20),(4,20,100)]:
            with self.subTest(n=n):self.assertEqual(self.run_base(ch=ch,d=d)['strict_proposition'],n)
    def test_ban(self):self.assertEqual(self.run_base(ch=5,ban=False)['principal_best'],['HAI'])
    def test_switch(self):
        for p,sys,firm in [('1/5','HAI','HAI'),('1/20','HAI','AI'),('1/200','AI','AI')]:
            x=self.run_base(p);self.assertEqual(x['system_best'],[sys]);self.assertEqual(x['principal_best'],[firm])
    def test_wage(self):
        self.assertEqual(self.run_base()['success_wage'],7)
        self.assertEqual(self.run_base('1/100')['success_wage'],102)
    def test_ties(self):self.assertEqual(self.run_base(d=35)['principal_best'],['AI','HAI'])
    def test_c0_zero_boundary(self):
        x=self.run_base('1/10',ch=2,d=5,c0=0,c1=1);self.assertEqual(x['system_best'],['HAI']);self.assertEqual(x['principal_best'],['AI']);self.assertEqual(x['principal_hai_dp'],0)
    def test_invalid(self):
        with self.assertRaises(ValueError):self.run_base('0')
        with self.assertRaises(ValueError):self.run_base(ch=1)
class Selective(unittest.TestCase):
    def s(self,**kwargs):
        d=dict(pl='1/20',ph='7/20',epsilon='1/10',c0=1,c1=2,r=79,l=1);d.update(kwargs);return selective(**d)
    def test_assumption(self):
        x=self.s();self.assertTrue(x['assumption_1']);self.assertEqual(x['best'],['SI']);self.assertTrue(all(v>=0 for v in x['ic_slacks']))
    def test_posteriors(self):
        x=self.s();self.assertEqual(x['posterior_low'],F('0.08'));self.assertEqual(x['posterior_high'],F('0.32'));self.assertEqual(x['mean_p'],F('0.2'))
    def test_marginal(self):
        x=self.s()['marginal'];self.assertEqual(x['inspection_to_repair'],F(25,8));self.assertLess(x['inspection_discernment_cross'],0);self.assertGreater(x['repair_discernment_cross'],0)
    def test_dispersion_noise(self):
        x=self.s()['principal']['SI'];self.assertGreater(self.s(pl='0.04',ph='0.36')['principal']['SI'],x);self.assertLess(self.s(epsilon='0.11')['principal']['SI'],x)
    def test_derivatives(self):
        x=self.s();h=F(1,1000000);y=self.s(c0=1-h);self.assertEqual((y['principal']['SI']-x['principal']['SI'])/h,x['marginal']['inspection'])
    def test_outside(self):self.assertIsNone(self.s(r=1)['marginal'])
class Continuous(unittest.TestCase):
    def s(self,**kwargs):
        d=dict(p=.2,c0=1.,c=1.,k=2.,ql=-1.,qh=1.,r=99.,l=1.);d.update(kwargs);return continuous(**d)
    def test_response(self):
        self.assertEqual(response(0,-1,1,2)['effort'],0)
        x=response(10,-1,1,2);self.assertGreater(x['effort'],0)
        self.assertAlmostEqual(10*2*x['success']*(1-x['success']),1,places=10)
    def test_ic(self):
        x=self.s();self.assertGreaterEqual(x['ic_surplus'],-1e-9);self.assertAlmostEqual(x['ic_bracket'][0],x['ic_wage'],places=9)
    def test_slack(self):
        x=self.s(c0=.01);self.assertEqual(x['regime'],'IC_SLACK_OR_TIE')
    def test_binding(self):
        x=self.s(c0=10,r=9);self.assertIn(x['regime'],('IC_BINDING_BOTH','IC_BINDING_LOW_ONLY'))
    def test_no_universal_paradox(self):
        a=self.s(c0=.01,p=.1);b=self.s(c0=.01,p=.2);self.assertGreaterEqual(a['profit_hai']+1e-8,b['profit_hai'])
    def test_binding_both_direction(self):
        a=self.s(c0=10,r=9,p=.2);b=self.s(c0=10,r=9,p=.20001)
        self.assertEqual(a['regime'],'IC_BINDING_BOTH');self.assertEqual(b['regime'],a['regime']);self.assertGreater(b['profit_hai'],a['profit_hai'])
    def test_binding_low_only_both_directions(self):
        for r,sign in [(2,1),(9,-1)]:
            args=dict(c0=.01,c=1.,k=2.,ql=-.5,qh=.5,r=r,l=1.)
            a=continuous(p=.2,**args);b=continuous(p=.20001,**args)
            self.assertEqual(a['regime'],'IC_BINDING_LOW_ONLY');self.assertEqual(b['regime'],a['regime']);self.assertGreater(sign*(b['profit_hai']-a['profit_hai']),0)
    def test_invalid(self):
        with self.assertRaises(ValueError):self.s(qh=.5)
if __name__=='__main__':unittest.main()
