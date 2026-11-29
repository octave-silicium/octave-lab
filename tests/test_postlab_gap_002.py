import unittest
from pipeline.economic_calculations import labor_rebound
class Gap002(unittest.TestCase):
    def r(self,q1,a1):return labor_rebound(100,q1,10,a1,scope="synthetic same product and period")
    def test_partial(self):
        r=self.r(200,1);self.assertEqual(r["human_hours_ratio"],"1/5");self.assertEqual(r["compensation_output_multiplier"],"10");self.assertEqual(r["rebound_fraction"],"1/9");self.assertEqual(r["rebound_regime"],"PARTIAL")
    def test_full(self):self.assertEqual(self.r(1000,1)["rebound_regime"],"FULL")
    def test_backfire(self):self.assertEqual(self.r(2000,1)["rebound_regime"],"BACKFIRE")
    def test_no_rebound(self):self.assertEqual(self.r(100,1)["rebound_regime"],"NONE")
    def test_negative(self):self.assertEqual(self.r(0,1)["rebound_regime"],"NEGATIVE")
    def test_no_efficiency(self):self.assertFalse(self.r(200,10)["rebound_defined"])
    def test_zero_human_labor(self):
        r=self.r(100000,0);self.assertEqual(r["human_hours_ratio"],"0");self.assertIsNone(r["compensation_output_multiplier"]);self.assertFalse(r["compensation_possible_at_finite_output"])
    def test_reject_bad_inputs(self):
        for q,a in [(-1,1),(1,True),(1,0.5),(1,"NaN")]:
            with self.assertRaises(ValueError):self.r(q,a)
        with self.assertRaises(ValueError):labor_rebound(0,1,1,1,scope="test")
        with self.assertRaises(ValueError):labor_rebound(1,1,1,1,scope="")
