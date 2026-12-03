import json,os,unittest,copy
from fractions import Fraction as F
from pathlib import Path
from pipeline.experiment_cost import metered_api_cost, accepted_cost_ledger, one_attempt_fallback
from pipeline.vertical_process_cost import TARIFFS,project,digest,group,audit_runs
from test_experiment_cost import fixture


def usage(t):
    return {'tariff_scope':{k:t[k] for k in ('provider','model','service_tier','context_rule','cache_rule','as_of','source','currency')},'tokens':{'uncached_input':500000,'cache_read':200000,'cache_write_short':100000,'cache_write_long':0,'output':50000},'total_input_tokens':800000,'tools':[{'id':'search','quantity':100,'rate':'10','units_per_rate':1000,'currency':'USD','reference':'explicit synthetic test'}],'basis':'ASSUMPTION','reference':'synthetic meter fixture','meter_complete':True}

class CostExtension(unittest.TestCase):
    def test_api_exact(self):
        t=TARIFFS[0];r=metered_api_cost(usage(t),t);self.assertEqual(F(r['total']),F('2.77'));self.assertTrue(r['complete']);self.assertEqual(r['currency'],'USD')
    def test_api_cache_rates(self):
        a=usage(TARIFFS[0]);b=usage(TARIFFS[1]);
        for u in (a,b):u['tokens']['cache_write_long']=100000;u['total_input_tokens']+=100000
        self.assertEqual(F(metered_api_cost(a,TARIFFS[0])['total'])-F(metered_api_cost(b,TARIFFS[1])['total']),F('0.1'))
    def test_api_missing(self):
        t=TARIFFS[0]
        for k in ('output','cache_read'):
            u=usage(t);u['tokens'][k]=None;self.assertIsNone(metered_api_cost(u,t)['total'])
        for k in ('tools','total_input_tokens','meter_complete'):
            u=usage(t);u[k]=None;self.assertIsNone(metered_api_cost(u,t)['total'])
        u=usage(t);u['tools'][0]['rate']=None;self.assertIsNone(metered_api_cost(u,t)['total'])
    def test_api_overlap_and_scope(self):
        t=TARIFFS[0];u=usage(t);u['total_input_tokens']=900000
        with self.assertRaisesRegex(ValueError,'RECONCILIATION'):metered_api_cost(u,t)
        u=usage(t);u['tariff_scope']['currency']='EUR'
        with self.assertRaisesRegex(ValueError,'SCOPE'):metered_api_cost(u,t)
        u=usage(t);u['tools'].append(u['tools'][0]);self.assertRaises(ValueError,metered_api_cost,u,t)
    def test_api_bad_count_and_unknown_rate(self):
        t=copy.deepcopy(TARIFFS[0]);u=usage(t);u['tokens']['output']=True
        self.assertRaises(ValueError,metered_api_cost,u,t)
        u=usage(t);t['rates_per_million']['output']=None;self.assertIsNone(metered_api_cost(u,t)['total'])
        t['rates_per_million']['cache_write_long']=None;u['tokens']['output']=0;self.assertIsNotNone(metered_api_cost(u,t)['total'])
    def test_cost_per_accepted(self):
        f=fixture();f['cases'].append(copy.deepcopy(f['cases'][0]));f['cases'][1]['id']='B'
        r=accepted_cost_ledger(['A','B'],['A'],f,'same declared result');self.assertEqual(F(r['allocated_cost_per_accepted_output_eur']),F('7.5'))
        self.assertIsNone(accepted_cost_ledger(['A','B'],[],f,'same')['allocated_cost_per_accepted_output_eur'])
        self.assertIsNone(accepted_cost_ledger(['A','B'],None,f,'same')['allocated_cost_per_accepted_output_eur'])
        with self.assertRaisesRegex(ValueError,'ACCEPTED_CASE_IDS'):accepted_cost_ledger(['A','B'],['A','A'],f,'same')
        del f['cases'][1]['direct_costs']['compute'];self.assertIsNone(accepted_cost_ledger(['A','B'],['A'],f,'same')['allocated_cost_per_accepted_output_eur'])
    def test_fallback_all_attempts(self):
        d={'generation_cost':'10','success_fraction':'3/5','fallback_human_cost':'50','validation_cost':None,'other_cost':None,'currency':'USD','scope':'explicit scenario'}
        r=one_attempt_fallback(**d);self.assertEqual(F(r['attempt_and_fallback_cost']),30);self.assertIsNone(r['declared_total_cost'])
        r=one_attempt_fallback(**{**d,'validation_cost':'3','other_cost':'4'});self.assertEqual(F(r['declared_total_cost']),37);self.assertFalse(r['full_economic_cost_established'])
        self.assertEqual(F(one_attempt_fallback(**{**d,'success_fraction':'0'})['attempt_and_fallback_cost']),60)
        self.assertEqual(F(one_attempt_fallback(**{**d,'success_fraction':'1'})['attempt_and_fallback_cost']),10)
        self.assertRaises(ValueError,one_attempt_fallback,**{**d,'success_fraction':'1.1'})
    def test_unknown_zero_and_mixed_costs(self):
        r={'generation_cost':F(0),'score_binarized':1,'human_cost':F(10),'human_minutes':F(3),'fatal_error_from':None}
        self.assertIsNone(group([r])['mean_generation_cost']);self.assertIsNone(group([r,{**r,'generation_cost':F(1)}])['source_formula_cost'])
        self.assertIsNone(group([{**r,'generation_cost':None}])['single_attempt_fallback_partial_cost'])
    def test_tamper(self):
        with self.assertRaisesRegex(ValueError,'COST_PIN:runs'):audit_runs(b'invalid')

@unittest.skipUnless(os.getenv('OCTAVE_COST_TEST_DIR'),'Private pinned originals required')
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(os.environ['OCTAVE_COST_TEST_DIR']);cls.raw=(p/'runs.jsonl').read_bytes();cls.me=(p/'measurement.json').read_bytes();cls.b=project(cls.me,cls.raw);cls.a=cls.b['result']['benchmark']
    def test_coverage(self):
        a=self.a;self.assertEqual((a['all_rows'],a['agent_rows'],a['human_rows'],a['configurations'],a['positive_cost_configurations'],a['agent_aliases']),(24008,23235,773,4524,426,20));self.assertEqual(a['agent_cost_states'],{'ZERO_UNQUALIFIED':20173,'POSITIVE_RECORDED':3062});self.assertEqual(a['tokens_missing_agent'],1056);self.assertEqual(sum(a['fatal_errors'][k] for k in ('usageLimits','serverOrTask')),999)
        self.assertEqual(sum(x['attempts'] for x in a['configuration_rows']),23235)
    def test_source_and_countertest(self):
        a={r['alias']:r for r in self.a['aliases']};expected={'GPT-4 0314':(.9937928500229923,1.0558929638194996,1401,98),'o1-preview':(.9402715686414769,1.0033952899282592,1661,53)}
        for k,(src,alt,n,z) in expected.items():
            v=a[k];self.assertEqual((v['attempts'],v['tasks'],v['zero_success_tasks']),(n,213,z));self.assertAlmostEqual(float(F(v['source_formula_ratio'])),src,12);self.assertAlmostEqual(float(F(v['single_attempt_fallback_ratio'])),alt,12);self.assertGreater(F(v['single_attempt_fallback_ratio']),1);self.assertLess(F(v['source_formula_ratio']),1)
        self.assertEqual(sum(v['single_attempt_fallback_ratio'] is not None for v in a.values()),2)
    def test_no_transfer(self):
        p=self.b['result'];self.assertEqual(p['audit'],{'processes':9,'target_empirical_inputs_filled':0,'impact_estimates':0,'unknown_target_inputs':140});self.assertTrue(all(x['economic_impact'] is None and x['technology_eligibility'] is None and all(v is None for v in x['economic_inputs'].values()) for x in p['processes']));self.assertEqual(self.b['sha256'],digest(p))
    def test_stable_and_pin(self):
        self.assertEqual(self.b,project(self.me,self.raw));self.assertRaises(ValueError,project,self.me+b' ',self.raw)
