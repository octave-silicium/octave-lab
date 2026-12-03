"""QA-001: synthetic end-to-end contract checks for VERTICAL-001's public code.
No private values, live data, independent review or release authorization.
"""
import json
import unittest
from dataclasses import replace
from fractions import Fraction as F
from itertools import product

from pipeline.economic_core import canonical, digest
from pipeline.vertical_scenarios import BASE, CASES, compare, run
from pipeline.vertical_mmo import PINS, digest as mmo_digest
from pipeline.vertical_v2b3 import integrate


class VerticalContractQA(unittest.TestCase):
    def test_scenario_accounting_against_direct_oracle(self):
        for h,x,ai,rho,e,cap,floor in product(
            ("0","1/2","1"),(0,150),(0,5),("0","1"),(0,4),(0,1001,2500),(0,1000)):
            c=replace(BASE,hours_per_unit=h,extra_hours=str(x),ai_cost_per_unit=str(ai),
                      pass_through=rho,elasticity=str(e),capacity=cap,paid_floor=str(floor),
                      upfront_eur="123")
            with self.subTest(case=c):
                z=run(c)
                # Independent aggregate oracle: no allocation routine or helper from the engine.
                p=100+F(rho)*(40*F(h)+ai-40)
                d=min(5000,max(0,int(1000*(1-e*(p/100-1))+F(1,2))))
                q=min(d,cap)
                active=q*F(h)+x
                paid=max(active,floor)
                surplus=q*p-40*paid-q*(20+ai)-10000
                self.assertEqual((z["quantity"],z["desired_quantity"],z["unserved"]),(q,d,d-q))
                for key,val in (("price_eur",p),("active_hours",active),("paid_hours",paid),
                                ("payroll_eur",40*paid),("cash_surplus_eur",surplus),
                                ("paid_hours_delta",paid-1000),("cash_surplus_delta_eur",surplus-30000)):
                    self.assertEqual(F(z[key]),val,key)
                self.assertEqual(sum(map(F,z["incidence_eur"].values())),q*p-100000)
                self.assertIsNone(z["actual_jobs"])
                self.assertIsNone(z["consumer_surplus"])
                self.assertIsNone(z["economic_rent"])
                self.assertEqual(z["status"],"CONDITIONAL_NOT_EMPIRICAL")

    def test_cash_npv_and_payroll_floor(self):
        c=replace(CASES[1],paid_floor="1000",upfront_eur="125")
        z=run(c)
        delta=F(z["cash_surplus_delta_eur"])
        expected=-125+delta*(1-F(50,51)**12)/F(1,50)
        self.assertEqual(F(z["incremental_npv_eur"]),expected)
        self.assertEqual(F(z["paid_hours"]),1000)
        self.assertLess(F(z["active_hours"]),1000)
        self.assertIsNone(z["actual_jobs"])

    def test_scenario_receipt_digest_and_no_empirical_claim(self):
        a,b=compare(),compare()
        self.assertEqual(a,b)
        self.assertEqual(a["sha256"],digest(canonical(a["result"])))
        self.assertEqual(a["result"]["publication"],"BLOCK_PUBLICATION")
        self.assertTrue(all(x["quality_status"]=="ASSUMED_EQUAL_NOT_TESTED"
                            for x in a["result"]["scenarios"]))
        self.assertEqual(len(a["result"]["scenarios"]),8)
        self.assertEqual(len(a["result"]["sensitivity"]),21)

    def test_invalid_scenario_limits(self):
        for change in (dict(capacity=True),dict(capacity=-1),dict(capacity=10001),
                       dict(hours_per_unit="-1"),dict(extra_hours="10001"),
                       dict(elasticity="11"),dict(pass_through="2"),dict(paid_floor="-1")):
            with self.subTest(change=change),self.assertRaises(ValueError):
                run(replace(BASE,**change))

    def test_mmo_rejects_rehashed_wrong_scope_or_pins(self):
        base={"phase":"V2b2","publication":"BLOCK_PUBLICATION"}
        mmo={"phase":"V2b3-MMO","publication":"BLOCK_PUBLICATION",
             "sources":{k:{"sha256":v} for k,v in PINS.items()}}
        b=lambda x:{"result":x,"sha256":digest(canonical(x))}
        m=lambda x:{"result":x,"sha256":mmo_digest(x)}
        for key,value in (("phase","OTHER"),("publication","ALLOW")):
            with self.subTest(base_key=key),self.assertRaisesRegex(ValueError,"BASE_SCOPE"):
                integrate(b(base|{key:value}),m(mmo))
            with self.subTest(mmo_key=key),self.assertRaisesRegex(ValueError,"MMO_SCOPE"):
                integrate(b(base),m(mmo|{key:value}))
        bad=json.loads(json.dumps(mmo))
        bad["sources"][next(iter(PINS))]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"MMO_PINS"):
            integrate(b(base),m(bad))
        with self.assertRaisesRegex(ValueError,"MMO_HASH"):
            integrate(b(base),{"result":mmo,"sha256":"bad"})


if __name__=="__main__":
    unittest.main()
