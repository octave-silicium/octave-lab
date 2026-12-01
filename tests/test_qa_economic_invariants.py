"""QA-001: deterministic metamorphic and independent-objective checks.

Synthetic only. No scientific calibration, publication authorization or new gate.
"""
from fractions import Fraction as F
from itertools import product
import unittest

from pipeline.economic_automation_reference import reference
from pipeline.economic_calculations import labor_rebound


class EconomicQAInvariants(unittest.TestCase):
    def test_rebound_recomputed_from_hours_and_threshold(self):
        for q0, q1, a0, a1 in product((1, 7), (0, 1, 7, 14), (1, 3), (0, 1, 2, 4)):
            with self.subTest(q0=q0, q1=q1, a0=a0, a1=a1):
                r = labor_rebound(q0, q1, a0, a1, scope="synthetic QA")
                h0, h1 = q0*a0, q1*a1
                self.assertEqual(F(r["human_hours_ratio"]), F(h1, h0))
                self.assertEqual(F(r["human_hours_change"]), F(h1-h0, h0))
                if a1:
                    self.assertEqual(F(r["compensation_output_multiplier"]), F(a0, a1))
                    self.assertEqual(F(r["production_multiplier"])/F(r["productivity_multiplier"]), F(h1,h0))
                else:
                    self.assertIsNone(r["compensation_output_multiplier"])
                    self.assertFalse(r["compensation_possible_at_finite_output"])
                if a1 < a0:
                    expected = F((q1-q0)*a1, q0*(a0-a1))
                    self.assertEqual(F(r["rebound_fraction"]), expected)
                    self.assertEqual(expected > 1, h1 > h0)
                else:
                    self.assertIsNone(r["rebound_fraction"])
                self.assertEqual(r["publication"], "BLOCK_PUBLICATION")

    def test_rebound_scale_and_null_shock(self):
        for q0,q1,a0,a1 in product((2,5),(0,3,11),(2,5),(0,1,6)):
            r = labor_rebound(q0,q1,a0,a1,scope="synthetic QA")
            scaled = labor_rebound(13*q0,13*q1,7*a0,7*a1,scope="synthetic QA")
            for key in ("human_hours_ratio","human_hours_change","rebound_fraction",
                        "compensation_output_multiplier","rebound_regime"):
                self.assertEqual(r[key],scaled[key],key)
            self.assertEqual(F(scaled["baseline_human_hours"]),91*F(r["baseline_human_hours"]))
        null = labor_rebound(7,7,3,3,scope="synthetic QA")
        self.assertEqual(F(null["human_hours_ratio"]),1)
        self.assertEqual(F(null["human_hours_change"]),0)
        self.assertFalse(null["rebound_defined"])

    def test_reference_rates_against_direct_payoff(self):
        # Independent payoff evaluation on a fixed grid; no call to the production optimizer.
        # This verifies candidate dominance on the tested grid, not a proof over all profiles.
        grid = tuple(F(i,16) for i in range(17))
        for n,k,c,eta in product((1,2,7),(0,1),(F(0),F(1,2),F(1)),(F(0),F(1),F(6,5))):
            with self.subTest(n=n,k=k,c=c,eta=eta):
                L,w,lam,A = F(2),F(1),F(1,2),F(30)
                r = reference(n=n,labor=str(L),wage=str(w),cost=str(c),
                              friction=k,spending=str(lam),replacement=str(eta),
                              autonomous=str(A),scope="synthetic QA")
                def profits(profile):
                    demand = A+lam*w*L*sum(1-(1-eta)*a for a in profile)
                    return tuple(demand/n-L*(w*(1-a)+c*a+F(k)*a*a/2) for a in profile)
                ne,co = [tuple(map(F,r[key])) for key in ("nash","cooperative")]
                for a in set(ne+(sum(ne)/2,)):
                    candidate = profits((a,)*n)[0]
                    self.assertTrue(all(candidate >= profits((b,)+(a,)*(n-1))[0] for b in grid))
                for a in set(co+(sum(co)/2,)):
                    candidate = sum(profits((a,)*n))
                    self.assertTrue(all(candidate >= sum(profits((b,)*n)) for b in grid))
                self.assertEqual(r["publication"],"BLOCK_PUBLICATION")

    def test_reference_currency_scaling(self):
        base=dict(n=7,labor=2,wage=3,cost=1,friction=2,spending="1/2",
                  replacement="1/3",autonomous=70,scope="synthetic QA")
        a=reference(**base)
        b=reference(**(base|{key:11*base[key] for key in ("wage","cost","friction","autonomous")}))
        for key in ("nash","cooperative","rate_gap","weighted_planner"):
            self.assertEqual(a[key],b[key])
        for key in ("saving","demand_loss","marginal_externality","profit_gap_vs_cooperative"):
            self.assertEqual(F(b[key]),11*F(a[key]))
        for scenario in ("baseline_totals","nash_totals","cooperative_totals"):
            for key in ("demand","worker_income","owner_profit"):
                self.assertEqual(F(b[scenario][key]),11*F(a[scenario][key]))


if __name__ == "__main__":
    unittest.main()
