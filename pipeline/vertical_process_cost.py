"""VERTICAL-001 cost evidence adapter, not a second economics engine.
Audit the exact historical METR raw runs, reconcile source estimator and a
single-attempt fallback accounting counter-test; no economic transfer.
"""
import json, hashlib
from collections import Counter, defaultdict
from fractions import Fraction as F
from .experiment_cost import one_attempt_fallback

BLOCK='BLOCK_PUBLICATION'
PINS={'runs':'609f904f4b6ae32129388da89d036e00bac511ad94223d2be1e58fc2b45b55cd','measurement':'66aac5bb16709198649c3f02a83e989706afaa70f799f1c3f89f136a3aa3b8b8'}
COMMIT='52cb829c7a2efb2d659285c4b1768d191d97f8d2'
SOURCE_BLOB='a30ed74f2db6f407394a76f24e14c26fc5747759'
CONFIG=('alias','model','scaffold','task_id','task_version','time_limit','human_source','task_source')


def need(ok,msg):
    if not ok:raise ValueError(msg)

def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def pinned(raw,key):
    need(hashlib.sha256(raw).hexdigest()==PINS[key],'COST_PIN:'+key);return raw

def cost_state(c):
    if c is None:return 'MISSING'
    need(type(c) in (int,F) and c>=0,'COST_DOMAIN')
    return 'ZERO_UNQUALIFIED' if c==0 else 'POSITIVE_RECORDED'

def group(v):
    n=len(v);s=sum(x['score_binarized'] for x in v);p=F(s,n);states=Counter(cost_state(x['generation_cost']) for x in v)
    h={x['human_cost'] for x in v};need(len(h)==1 and next(iter(h))>0 and len({x['human_minutes'] for x in v})==1,'HUMAN_COST_HETEROGENEITY');H=next(iter(h))
    out={'attempts':n,'successes':s,'fatal_errors':sum(x['fatal_error_from'] is not None for x in v),'cost_states':dict(sorted(states.items())),'reference_human_cost':str(H),'reference_human_minutes':str(v[0]['human_minutes']),'mean_generation_cost':None,'source_formula_cost':None,'single_attempt_fallback_partial_cost':None,'failed_generation_sum':None,'total_generation_sum':None,'full_target_cost':None}
    if states=={'POSITIVE_RECORDED':n}:
        total=sum(x['generation_cost'] for x in v);c=F(total,n)
        # All costs use the source's native common monetary units. The source
        # paper assumes 143.61 USD/h, not a measured French employer wage.
        cf=one_attempt_fallback(generation_cost=str(c),success_fraction=str(p),fallback_human_cost=str(H),validation_cost=None,other_cost=None,currency='NATIVE_COST_UNIT',scope='historical METR benchmark, single attempt')
        need(cf['declared_total_cost'] is None,'NO_COMPLETE_COST')
        out.update(mean_generation_cost=str(c),source_formula_cost=str(p*c+(1-p)*H),single_attempt_fallback_partial_cost=cf['attempt_and_fallback_cost'],failed_generation_sum=str(sum(x['generation_cost'] for x in v if not x['score_binarized'])),total_generation_sum=str(total))
    return out

def audit_runs(raw):
    rows=[json.loads(line,parse_float=F) for line in pinned(raw,'runs').splitlines()]
    need(len(rows)==24008 and len({r['run_id'] for r in rows})==len(rows),'COST_RUNS')
    need(all(type(r['score_binarized']) is int and r['score_binarized'] in (0,1) and r['human_minutes']>0 and r['human_cost']>0 for r in rows),'COST_SCORE_DOMAIN')
    human=[r for r in rows if r['alias']=='human'];agents=[r for r in rows if r['alias']!='human']
    configs=defaultdict(list);by_alias_task=defaultdict(list);alias_rows=defaultdict(list)
    for r in agents:
        configs[tuple(r[k] for k in CONFIG)].append(r);by_alias_task[r['alias'],r['task_id']].append(r);alias_rows[r['alias']].append(r)
    details=[]
    for key,v in sorted(configs.items(),key=lambda z:repr(z[0])):
        details.append({'configuration':{k:None if x is None else str(x) for k,x in zip(CONFIG,key)},**group(v)})
    a=[]
    for alias,rr in sorted(alias_rows.items()):
        groups=[v for (k,_),v in by_alias_task.items() if k==alias]
        state=Counter(cost_state(r['generation_cost']) for r in rr)
        z={'alias':alias,'attempts':len(rr),'successes':sum(r['score_binarized'] for r in rr),'fatal_errors':sum(r['fatal_error_from'] is not None for r in rr),'cost_states':dict(sorted(state.items())),'tasks':len(groups),'source_formula_ratio':None,'single_attempt_fallback_ratio':None,'difference_percentage_points':None,'failed_generation_share':None,'zero_success_tasks':sum(not any(r['score_binarized'] for r in v) for v in groups),'full_target_cost':None}
        if state=={'POSITIVE_RECORDED':len(rr)}:
            # Source aggregates one group per alias/task. Refuse comparison if
            # that group merges different configurations or human cost anchors.
            need(all(len({tuple(r[k] for k in CONFIG) for r in v})==1 for v in groups),'ALIAS_TASK_CONFIG_MIX')
            gs=[group(v) for v in groups];h=sum(F(v['reference_human_cost']) for v in gs);src=sum(F(v['source_formula_cost']) for v in gs)/h;alt=sum(F(v['single_attempt_fallback_partial_cost']) for v in gs)/h
            cost=sum(F(v['total_generation_sum']) for v in gs);failed=sum(F(v['failed_generation_sum']) for v in gs)
            z.update(source_formula_ratio=str(src),single_attempt_fallback_ratio=str(alt),difference_percentage_points=str(100*(alt-src)),failed_generation_share=str(failed/cost))
        a.append(z)
    state=Counter(cost_state(r['generation_cost']) for r in agents)
    return {'source_commit':COMMIT,'source_script_blob':SOURCE_BLOB,'raw_sha256':PINS['runs'],'all_rows':len(rows),'human_rows':len(human),'agent_rows':len(agents),'agent_cost_states':dict(sorted(state.items())),'agent_aliases':len(a),'configurations':len(details),'positive_cost_configurations':sum(x['mean_generation_cost'] is not None for x in details),'fatal_errors':dict(Counter(r['fatal_error_from'] or 'NONE' for r in rows)),'tokens_missing_agent':sum(r['tokens_count'] is None for r in agents),'human_cost_hourly_rate_min':str(min(r['human_cost']/r['human_minutes']*60 for r in rows)),'human_cost_hourly_rate_max':str(max(r['human_cost']/r['human_minutes']*60 for r in rows)),'aliases':a,'configuration_rows':details,'status':'HISTORICAL_BENCHMARK_CONTEXT_ONLY'}

# Public price-table observations, not native billing data, full original HTML
# archive, or current tariffs guaranteed beyond the stated access date.
TARIFFS=[
 {'provider':'OpenAI','model':'gpt-6.2-sol','service_tier':'Standard, short context','context_rule':'short context table; actual threshold must be qualified','cache_rule':'30m/12h cache writes, cached read','as_of':'2026-12-01','source':'https://developers.openai.com/api/docs/pricing','currency':'USD','rates_per_million':{'uncached_input':'2','cache_read':'0.10','cache_write_short':'2.50','cache_write_long':'5','output':'10'},'admission':'DOCUMENTARY_ONLY'},
 {'provider':'Anthropic','model':'Claude Sonnet 5.5','service_tier':'Standard first-party global','context_rule':'full listed standard context except model-specific modifiers','cache_rule':'5m/1h cache writes, cache hits','as_of':'2026-12-01','source':'https://platform.claude.com/docs/en/about-claude/pricing','currency':'USD','rates_per_million':{'uncached_input':'2','cache_read':'0.10','cache_write_short':'2.50','cache_write_long':'4','output':'10'},'admission':'DOCUMENTARY_ONLY'}]

def project(measurement_raw,runs_raw):
    b=json.loads(pinned(measurement_raw,'measurement'));p=b['result'];need(b['sha256']==digest(p) and p['publication']==BLOCK,'COST_MEASUREMENT')
    need(len(p['processes'])==9 and len({r['id'] for r in p['processes']})==9,'COST_PROCESS_COUNT')
    out=[]
    for r in p['processes']:
        need(r['publication']==BLOCK and r['technology_eligibility'] is None and r['economic_impact'] is None and all(v is None for v in r['economic_inputs'].values()),'COST_TARGET_SCOPE')
        out.append({'id':r['id'],'modality':r['modality'],'label':r['label'],'economic_inputs':r['economic_inputs'],'historical_cost_context':'METR TH1.1; no transfer' if r['modality']=='DIGITAL' else None,'technology_eligibility':None,'economic_impact':None,'publication':BLOCK})
    result={'publication':BLOCK,'prior_measurement_sha256':PINS['measurement'],'benchmark':audit_runs(runs_raw),'tariff_context':TARIFFS,'processes':out,'audit':{'processes':len(out),'target_empirical_inputs_filled':0,'impact_estimates':0,'unknown_target_inputs':sum(len(r['economic_inputs']) for r in out)},'limits':['Source recorded zeros not interpreted as free inference; exact meaning unresolved.','Positive historical generation costs are recorded values, not verified invoices.','Source formula and single-attempt fallback are distinct estimands; fallback assumes perfect detection and successful full human realization; excludes validation, integration, fixed and other costs.','Human reference costs imputed using approximately 143.61 native monetary units/hour; paper reports USD; no French wage transfer or currency conversion.','No retry independence, quality equivalence, target calibration, economic transmission or publication.','Provider price tables documentary only, no usage meter or invoice.']}
    return {'result':result,'sha256':digest(result)}
