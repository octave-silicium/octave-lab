import copy,unittest
from fractions import Fraction as F
from pipeline.experiment_cost import native_api_usage,supervised_cohort_cost,integration_cost_allocation,integration_firm_inputs
from pipeline.vertical_process_cost import TARIFFS
from test_experiment_cost import fixture

OPENAI={'input_tokens':12000,'input_tokens_details':{'cached_tokens':4000,'cache_write_tokens':7000,'cache_write_tokens_details':{'ttl_30m_tokens':3000,'ttl_12h_tokens':4000}}}
CLAUDE={'input_tokens':2048,'cache_read_input_tokens':1800,'cache_creation_input_tokens':248,'output_tokens':503,'cache_creation':{'ephemeral_5m_input_tokens':148,'ephemeral_1h_input_tokens':100}}
def calc(n,t,s,tools=None):return native_api_usage(n,t,schema=s,tools=tools,reference='documentary or synthetic fixture',basis='ASSUMPTION',meter_complete=True)
def cohort():
    f=fixture();f['cases']=[{**copy.deepcopy(f['cases'][0]),'id':x} for x in 'ABCD'];r=[{'id':x,'initial_correct':a,'flagged':b,'released':True,'final_correct':c,'reference':'fixture','truth_reference':'independent synthetic truth'} for x,a,b,c in [('A',False,True,True),('B',False,False,False),('C',True,True,True),('D',True,False,True)]];return f,r
class Native(unittest.TestCase):
    def test_openai_original_input_example(self):
        t=copy.deepcopy(TARIFFS[0]);t['rates_per_million'].update(uncached_input='1',cache_read='0.1',cache_write_short='1.25',cache_write_long='2.5');r=calc(OPENAI,t,'OPENAI_RESPONSES_TEXT');self.assertEqual(sum(F(v) for k,v in r['cost']['token_costs'].items() if k!='output'),F('0.01515'));self.assertIsNone(r['cost']['total'])
    def test_anthropic_original_example(self):
        r=calc(CLAUDE,TARIFFS[1],'ANTHROPIC_MESSAGES_TEXT');self.assertEqual(r['normalized_usage']['total_input_tokens'],4096);self.assertEqual(sum(F(v) for v in r['cost']['token_costs'].values()),F('0.010076'));self.assertIsNone(r['cost']['total'])
    def test_reasoning_not_added(self):
        n=copy.deepcopy(OPENAI);n.update(output_tokens=1000,output_tokens_details={'reasoning_tokens':800},total_tokens=13000);r=calc(n,TARIFFS[0],'OPENAI_RESPONSES_TEXT',[]);self.assertEqual(r['cost']['token_costs']['output'],'1/100');self.assertEqual(r['reasoning_tokens_subset'],800);self.assertTrue(r['cost']['complete'])
    def test_missing_cache_split(self):
        n=copy.deepcopy(CLAUDE);del n['cache_creation'];self.assertIsNone(calc(n,TARIFFS[1],'ANTHROPIC_MESSAGES_TEXT',[])['cost']['total'])
    def test_zero_cache(self):
        n={'input_tokens':10,'cache_read_input_tokens':0,'cache_creation_input_tokens':0,'output_tokens':2};self.assertTrue(calc(n,TARIFFS[1],'ANTHROPIC_MESSAGES_TEXT',[])['cost']['complete'])
    def test_mismatch(self):
        n=copy.deepcopy(CLAUDE);n['cache_creation_input_tokens']=247;self.assertRaisesRegex(ValueError,'CACHE_SPLIT',calc,n,TARIFFS[1],'ANTHROPIC_MESSAGES_TEXT')
        n=copy.deepcopy(OPENAI);n['input_tokens']=100;self.assertRaisesRegex(ValueError,'OVERLAP',calc,n,TARIFFS[0],'OPENAI_RESPONSES_TEXT')
        self.assertRaisesRegex(ValueError,'PROVIDER',calc,CLAUDE,TARIFFS[0],'ANTHROPIC_MESSAGES_TEXT')
    def test_native_tool_meter_incomplete(self):
        n=copy.deepcopy(CLAUDE);n['server_tool_use']={'web_search_requests':2};self.assertIsNone(calc(n,TARIFFS[1],'ANTHROPIC_MESSAGES_TEXT',[])['cost']['total'])
        n['iterations']=[];self.assertRaisesRegex(ValueError,'ITERATIONS',calc,n,TARIFFS[1],'ANTHROPIC_MESSAGES_TEXT')
    def test_missing_write_total(self):
        n=copy.deepcopy(OPENAI);del n['input_tokens_details']['cache_write_tokens'];n['output_tokens']=100;self.assertIsNone(calc(n,TARIFFS[0],'OPENAI_RESPONSES_TEXT',[])['cost']['total'])
class Review(unittest.TestCase):
    def test_false_acceptance(self):
        f,r=cohort();x=supervised_cohort_cost(list('ABCD'),r,f,'same');self.assertEqual(x['review_matrix'],dict(caught_error=1,missed_error=1,false_alarm=1,correct_clear=1,unknown=0));self.assertEqual(x['delivered_quality'],'3/4');self.assertEqual(x['allocated_cost_per_correct_release_eur'],'5');self.assertEqual(x['accepted_cost']['allocated_cost_per_accepted_output_eur'],'15/4')
    def test_missing_truth(self):
        f,r=cohort();r[1]['final_correct']=None;x=supervised_cohort_cost(list('ABCD'),r,f,'same');self.assertIsNone(x['delivered_quality']);self.assertIsNone(x['allocated_cost_per_correct_release_eur'])
    def test_missing_decision(self):
        f,r=cohort();r[0].update(released=None,final_correct=None);x=supervised_cohort_cost(list('ABCD'),r,f,'same');self.assertIsNone(x['accepted_cost']['accepted_outputs']);self.assertIsNone(x['delivered_quality'])
    def test_reject_retains_costs(self):
        f,r=cohort();r[1].update(released=False,final_correct=None);x=supervised_cohort_cost(list('ABCD'),r,f,'same');self.assertEqual(x['delivered_quality'],'1');self.assertEqual(x['allocated_cost_per_correct_release_eur'],'5')
    def test_missing_cost(self):
        f,r=cohort();del f['cases'][1]['direct_costs']['compute'];self.assertIsNone(supervised_cohort_cost(list('ABCD'),r,f,'same')['allocated_cost_per_correct_release_eur'])
    def test_truth_reference(self):
        f,r=cohort();del r[0]['truth_reference'];self.assertRaisesRegex(ValueError,'TRUTH_REFERENCE',supervised_cohort_cost,list('ABCD'),r,f,'same')
class Integration(unittest.TestCase):
    def items(self):return [{'id':k,'class':k,'currency':'EUR','basis':'ASSUMPTION','value':v,'reference':'synthetic'} for k,v in [('capital','12000'),('transition','3000'),('recurring','2400')]]
    def run_budget(self,items):return integration_cost_allocation(items,years=3,annual_volume='1200',scope='synthetic')
    def test_distinct_cash_allocation(self):
        r=self.run_budget(self.items());self.assertEqual(r['initial_cash_outlay_eur'],'15000');self.assertEqual(r['annual_recurring_plus_capital_allocation_eur'],'6400');self.assertEqual(r['undiscounted_lifecycle_cash_eur'],'22200');self.assertEqual(r['recurring_allocated_cost_per_attempt_eur'],'16/3')
    def test_no_missing_zero(self):
        r=self.run_budget(self.items()[:-1]);self.assertEqual(r['missing_classes'],['recurring']);self.assertIsNone(r['undiscounted_lifecycle_cash_eur']);self.assertIsNone(r['recurring_allocated_cost_per_attempt_eur'])
    def test_firm_bridge_exact_cents(self):
        r=integration_firm_inputs(self.items(),years=3,annual_volume='1200',scope='synthetic',periods_per_year=12);self.assertEqual(r['firm_inputs']['investment_cents'],1200000);self.assertEqual(r['firm_inputs']['transition_cents'],300000);self.assertEqual(r['firm_inputs']['fixed_cash_costs'],(('integration_recurring',20000),));self.assertNotIn('depreciation',r['firm_inputs'])
        self.assertIsNone(integration_firm_inputs(self.items()[:-1],years=3,annual_volume='1200',scope='synthetic',periods_per_year=12)['firm_inputs'])
        self.assertRaisesRegex(ValueError,'CENT_REPRESENTATION',integration_firm_inputs,self.items(),years=3,annual_volume='1200',scope='synthetic',periods_per_year=7)
    def test_duplicate(self):
        a=self.items();self.assertRaisesRegex(ValueError,'INTEGRATION_LINE',self.run_budget,a+[a[0]])
if __name__=='__main__':unittest.main()
