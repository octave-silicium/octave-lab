"""Cost and effort ledger. Measurements, allocations and assumptions remain distinct.
No observed labor cost is inferred from model runtime, and no missing cost is zero."""
from decimal import Decimal,InvalidOperation
from collections import defaultdict
import re
D=Decimal
ROLES={"operator","supervisor","reviewer"}
PHASES={"initial","supervision","correction","exception"}
DIRECT={"model_api","compute","other_variable"}
FIXED={"licenses","maintenance","integration_amortization"}
def number(v,positive=False):
    if not isinstance(v,str) or not re.fullmatch(r"\d{1,15}(?:\.\d{1,9})?",v):raise ValueError("DECIMAL_STRING_REQUIRED")
    n=D(v)
    if positive and n<=0:raise ValueError("POSITIVE_REQUIRED")
    return n
def evidence(r):
    if not isinstance(r.get("reference"),str) or not r["reference"].strip():raise ValueError("TRACE_REQUIRED")
def tagged(r,allowed):
    if not isinstance(r,dict) or r.get("basis") not in allowed:raise ValueError("BASIS")
    evidence(r)
    return number(r["value"])
def cost_ledger(case_ids,ledger):
    """One record per case, per-human intervals on common relative monotonic timeline.
    All monetary values EUR; time seconds; fixed annual allocations use declared volume."""
    if ledger.get("currency")!="EUR" or ledger.get("scope")!="DECLARED_PROCESS_BOUNDARY":raise ValueError("LEDGER_SCOPE")
    if not case_ids or len(case_ids)!=len(set(case_ids)):raise ValueError("CASE_IDS")
    records=ledger["cases"]
    if len(records)!=len(case_ids) or {r["id"] for r in records}!=set(case_ids):raise ValueError("LEDGER_COVERAGE")
    rates=ledger.get("hourly_rates",{})
    if not set(rates)<=ROLES:raise ValueError("ROLE")
    rates={k:tagged(v,{"ASSUMPTION","DOCUMENTED_RATE"}) for k,v in rates.items()}
    fixed=ledger.get("annual_fixed",{})
    if not set(fixed)<=FIXED:raise ValueError("FIXED_COMPONENT")
    fixed_values={k:tagged(v,{"ASSUMPTION","DOCUMENTED_COST"}) for k,v in fixed.items()}
    volume=ledger.get("annual_volume")
    if volume is not None:
        if volume.get("basis") not in {"ASSUMPTION","OBSERVED_VOLUME"}:raise ValueError("VOLUME_BASIS")
        evidence(volume);volume=number(volume["value"],True)
    fixed_per_case=sum(fixed_values.values(),D(0))/volume if set(fixed_values)==FIXED and volume is not None else None
    all_wall=[];all_human=[];all_labor=[];all_direct=[];all_error=[];all_full=[]
    phase_total=defaultdict(lambda:D(0));complete_phases=0
    for record in records:
        wall=None if record.get("wall_seconds") is None else tagged(record["wall_seconds"],{"MEASURED"})
        if wall is not None:all_wall.append(wall)
        intervals=record.get("human_intervals")
        labor=None
        if intervals is not None:
            if not isinstance(intervals,list) or record.get("human_time_complete") is not True:raise ValueError("HUMAN_TIME_COMPLETENESS")
            evidence(record)
            if wall is None:raise ValueError("WALL_REQUIRED")
            people=defaultdict(list);phases=defaultdict(lambda:D(0));role_time=defaultdict(lambda:D(0))
            for interval in intervals:
                evidence(interval)
                person=interval.get("person");role=interval.get("role");phase=interval.get("phase")
                if not isinstance(person,str) or not person or role not in ROLES or phase not in PHASES:raise ValueError("INTERVAL_ID")
                a,b=number(interval["start_seconds"]),number(interval["end_seconds"])
                if not a<b<=wall:raise ValueError("INTERVAL_RANGE")
                people[person].append((a,b))
                phases[phase]+=b-a;role_time[role]+=b-a
            for spans in people.values():
                spans.sort()
                if any(a[1]>b[0] for a,b in zip(spans,spans[1:])):raise ValueError("HUMAN_OVERLAP")
            human=sum(phases.values(),D(0));all_human.append(human);complete_phases+=1
            for phase,value in phases.items():phase_total[phase]+=value
            if set(role_time)<=set(rates):
                labor=sum((v*rates[k]/D(3600) for k,v in role_time.items()),D(0));all_labor.append(labor)
        direct=record.get("direct_costs",{})
        if not set(direct)<=DIRECT:raise ValueError("DIRECT_COMPONENT")
        direct_values={k:tagged(v,{"MEASURED","DOCUMENTED_COST","EXPLICIT_ZERO"}) for k,v in direct.items()}
        for k,v in direct.items():
            if v["basis"]=="EXPLICIT_ZERO" and direct_values[k]!=0:raise ValueError("ZERO_BASIS")
        variable=sum(direct_values.values(),D(0)) if set(direct_values)==DIRECT else None
        if variable is not None:all_direct.append(variable)
        error=record.get("error_cost")
        if error is not None:
            error_value=tagged(error,{"DOCUMENTED_COST","ASSUMPTION","EXPLICIT_ZERO"})
            if error["basis"]=="EXPLICIT_ZERO" and error_value!=0:raise ValueError("ZERO_BASIS")
            all_error.append(error_value)
        else:error_value=None
        if all(v is not None for v in (labor,variable,error_value,fixed_per_case)):
            all_full.append(labor+variable+error_value+fixed_per_case)
    n=len(case_ids)
    def metric(xs):
        return {"covered_cases":len(xs),"total":str(sum(xs,D(0))) if len(xs)==n else None}
    return {"scope":"DECLARED_MEASUREMENTS_AND_COST_ALLOCATION_NOT_AUTHENTICATED","cases":n,"wall_seconds":metric(all_wall),"human_person_seconds":metric(all_human),"human_seconds_by_phase":{p:str(phase_total[p]) for p in sorted(PHASES)} if complete_phases==n else None,"labor_cost_eur":metric(all_labor),"direct_variable_cost_eur":metric(all_direct),"error_cost_eur":metric(all_error),"fixed_cost_per_case_eur":str(fixed_per_case) if fixed_per_case is not None else None,"full_cost_eur":metric(all_full),"mean_full_cost_eur":str(sum(all_full,D(0))/n) if len(all_full)==n else None,"production_inference":False,"publication":"BLOCK_PUBLICATION"}


# G3 cost measurement extension: exact billing components and accepted-output
# denominator. Reuse the existing cost ledger; do not identify paid payroll
# savings from active labor (economic_firm retains that separate responsibility).
from fractions import Fraction as F


def _exact_cost(value):
    if type(value) not in (str,int) or len(str(value))>128:
        raise ValueError('EXACT_COST_REQUIRED')
    try:
        x=F(value)
    except (ValueError,ZeroDivisionError,OverflowError) as exc:
        raise ValueError('INVALID_COST') from exc
    if x<0:raise ValueError('NEGATIVE_COST')
    return x


def metered_api_cost(usage, tariff):
    """Disjoint input token buckets, separate output and explicit tool charges.

    One model, one service tier/context window, one currency and price vintage.
    Caller must reconcile these counters with the native usage schema and choose
    the applicable tariff BEFORE calling. No automatic FX, tier discounts, tax,
    long-context mapping, or extrapolation from aggregate total tokens.
    Unknown usage/charges are not zero. Result is a list-price computation,
    not a provider invoice or a fully loaded cost.
    """
    buckets={'uncached_input','cache_read','cache_write_short','cache_write_long','output'}
    if not isinstance(tariff,dict) or not isinstance(usage,dict):raise ValueError('API_SCOPE')
    required=('provider','model','service_tier','context_rule','cache_rule','as_of','source','currency')
    if any(not isinstance(tariff.get(k),str) or not tariff[k].strip() for k in required) or tariff['currency'] not in ('EUR','USD'):
        raise ValueError('TARIFF_SCOPE')
    if set(tariff.get('rates_per_million',{}))!=buckets or set(usage.get('tokens',{}))!=buckets:
        raise ValueError('TOKEN_BUCKET_COVERAGE')
    if usage.get('tariff_scope')!={k:tariff[k] for k in required}:
        raise ValueError('USAGE_TARIFF_SCOPE')
    if usage.get('basis') not in ('ASSUMPTION','DOCUMENTED_METER') or not isinstance(usage.get('reference'),str) or not usage['reference'].strip():
        raise ValueError('USAGE_EVIDENCE')
    counts=usage['tokens'];rates=tariff['rates_per_million']
    if any(x is not None and (type(x) is not int or not 0<=x<=10**12) for x in [*counts.values(),usage.get('total_input_tokens')]):
        raise ValueError('TOKEN_COUNT')
    vals={k:None if rates[k] is None else _exact_cost(rates[k]) for k in buckets}
    if all(counts[k] is not None for k in buckets-{'output'}) and usage.get('total_input_tokens') is not None:
        if sum(counts[k] for k in buckets-{'output'})!=usage['total_input_tokens']:raise ValueError('INPUT_TOKEN_RECONCILIATION')
    token_costs={k:(F(0) if counts[k]==0 else None if counts[k] is None or vals[k] is None else counts[k]*vals[k]/10**6) for k in sorted(buckets)}
    tools=usage.get('tools');tool_costs={}
    if tools is not None:
        if not isinstance(tools,list):raise ValueError('TOOL_METER')
        for line in tools:
            if not isinstance(line,dict) or not isinstance(line.get('id'),str) or not line['id'] or line['id'] in tool_costs or line.get('currency')!=tariff['currency'] or not isinstance(line.get('reference'),str) or not line['reference'].strip():
                raise ValueError('TOOL_SCOPE_OR_DUPLICATE')
            count=line.get('quantity');rate=line.get('rate');den=line.get('units_per_rate')
            if count is not None and (type(count) is not int or not 0<=count<=10**12):raise ValueError('TOOL_COUNT')
            if type(den) is not int or den<=0:raise ValueError('TOOL_DENOMINATOR')
            r=None if rate is None else _exact_cost(rate)
            tool_costs[line['id']]=F(0) if count==0 else None if count is None or r is None else count*r/den
    parts=[*token_costs.values(),*tool_costs.values()]
    complete=(usage.get('meter_complete') is True and usage.get('total_input_tokens') is not None and tools is not None and all(x is not None for x in parts))
    fmt=lambda x:None if x is None else str(x)
    return {'token_costs':{k:fmt(x) for k,x in token_costs.items()},'tool_costs':{k:fmt(x) for k,x in tool_costs.items()},'total':fmt(sum(parts,F(0))) if complete else None,'currency':tariff['currency'],'complete':complete,'basis':usage['basis'],'usage_reference':usage['reference'],'tariff_scope':{k:tariff[k] for k in required},'scope':'METERED_LIST_PRICE_NOT_INVOICE_OR_TCO','publication':'BLOCK_PUBLICATION'}


def accepted_cost_ledger(case_ids, accepted_case_ids, ledger, output_contract):
    """All attempt costs, including rejected/incomplete cases, divided by
    accepted results. One distinct attempted case yields at most one output.
    Unknown acceptance/zero accepted outputs do not become zero cost.
    Reuses existing active-effort/allocated cost ledger, NOT paid payroll.
    """
    if not isinstance(output_contract,str) or not output_contract.strip():raise ValueError('OUTPUT_CONTRACT')
    out=cost_ledger(case_ids,ledger)
    if accepted_case_ids is None:
        n=None
    else:
        if not isinstance(accepted_case_ids,(list,tuple)) or len(accepted_case_ids)!=len(set(accepted_case_ids)) or not set(accepted_case_ids)<=set(case_ids):raise ValueError('ACCEPTED_CASE_IDS')
        n=len(accepted_case_ids)
    total=out['full_cost_eur']['total']
    return {'ledger':out,'output_contract':output_contract,'accepted_outputs':n,'allocated_cost_per_accepted_output_eur':str(F(total)/n) if total is not None and n else None,'scope':'ACTIVE_EFFORT_AND_DECLARED_ALLOCATION_NOT_PAYROLL_OR_TCO','publication':'BLOCK_PUBLICATION'}


def one_attempt_fallback(*, generation_cost, success_fraction, fallback_human_cost, validation_cost, other_cost, currency, scope):
    """Conditional single attempt, then full human fallback on a detected fail.
    Assumes success/failure detection and fallback success. Every attempt is
    charged. Validation/other costs are required, not implicitly zero. Does not
    assume independent retries or transfer benchmark scores to workplaces.
    """
    if currency not in ('USD','EUR','NATIVE_COST_UNIT') or not isinstance(scope,str) or not scope.strip():raise ValueError('FALLBACK_SCOPE')
    inputs=[generation_cost,success_fraction,fallback_human_cost,validation_cost,other_cost]
    a,p,h,v,o=[None if x is None else _exact_cost(x) for x in inputs]
    if p is not None and p>1:raise ValueError('SUCCESS_FRACTION')
    partial=None if any(x is None for x in (a,p,h)) else a+(1-p)*h
    total=None if any(x is None for x in (partial,v,o)) else partial+v+o
    fmt=lambda x:None if x is None else str(x)
    return {'attempt_and_fallback_cost':fmt(partial),'declared_total_cost':fmt(total),'currency':currency,'scope':scope,'basis':'CONDITIONAL_SCENARIO','full_economic_cost_established':False,'publication':'BLOCK_PUBLICATION'}

# Provider-native usage reconciliation; explicit schema selection, no network.
def native_api_usage(native, tariff, *, schema, tools, reference, basis, meter_complete):
    """Normalize final, single-call TEXT usage; reject partial streaming and
    unsupported aggregate/media meters. Native examples are not invoices.
    Caller must independently match exact model, context, tier, vintage and tools.
    """
    if not isinstance(native,dict) or not isinstance(reference,str) or not reference.strip():
        raise ValueError('NATIVE_USAGE_SCOPE')
    def count(obj,key):
        if not isinstance(obj,dict):raise ValueError('NATIVE_USAGE_OBJECT')
        x=obj.get(key)
        if x is not None and (type(x) is not int or not 0<=x<=10**12):raise ValueError('NATIVE_COUNT:'+key)
        return x
    def split(total,a,b):
        if total is not None and a is not None and b is not None and a+b!=total:raise ValueError('NATIVE_CACHE_SPLIT')
        # A recorded zero total proves both disjoint subcounts are zero.
        if total==0:
            if any(x not in (0,None) for x in (a,b)):raise ValueError('NATIVE_CACHE_SPLIT')
            return 0,0
        return a,b
    # Nested per-iteration/provider media/tool usage needs its own reconciliation.
    # The native adapter is deliberately limited to one final text usage object.
    if native.get('iterations') is not None:raise ValueError('NATIVE_ITERATIONS_UNSUPPORTED')
    if native.get('server_tool_use'):
        # Do not silently drop native server tool charges; schema unqualified.
        meter_complete=False
    output=count(native,'output_tokens')
    if schema=='OPENAI_RESPONSES_TEXT':
        if tariff.get('provider')!='OpenAI':raise ValueError('NATIVE_PROVIDER')
        total=count(native,'input_tokens');detail=native.get('input_tokens_details') or {}
        read=count(detail,'cached_tokens');write=count(detail,'cache_write_tokens');ttl=detail.get('cache_write_tokens_details') or {}
        short,long=split(write,count(ttl,'ttl_30m_tokens'),count(ttl,'ttl_12h_tokens'))
        ordinary=None if None in (total,read,write) else total-read-write
        if ordinary is not None and ordinary<0:raise ValueError('NATIVE_INPUT_OVERLAP')
        reasoning=count(native.get('output_tokens_details') or {},'reasoning_tokens')
        if reasoning is not None and output is not None and reasoning>output:raise ValueError('NATIVE_OUTPUT_OVERLAP')
        all_tokens=count(native,'total_tokens')
        if None not in (all_tokens,total,output) and all_tokens!=total+output:raise ValueError('NATIVE_TOTAL_RECONCILIATION')
        # Reasoning is a subset of billed output; never add it again.
    elif schema=='ANTHROPIC_MESSAGES_TEXT':
        if tariff.get('provider')!='Anthropic':raise ValueError('NATIVE_PROVIDER')
        ordinary=count(native,'input_tokens');read=count(native,'cache_read_input_tokens');write=count(native,'cache_creation_input_tokens')
        ttl=native.get('cache_creation') or {}
        short,long=split(write,count(ttl,'ephemeral_5m_input_tokens'),count(ttl,'ephemeral_1h_input_tokens'))
        total=None if None in (ordinary,read,write) else ordinary+read+write
        reasoning=None
    else:raise ValueError('NATIVE_SCHEMA_UNSUPPORTED')
    buckets={'uncached_input':ordinary,'cache_read':read,'cache_write_short':short,'cache_write_long':long,'output':output}
    # Do not let a complete flag bypass a missing native write total.
    complete=meter_complete is True and write is not None and all(x is not None for x in buckets.values())
    usage={'tariff_scope':{k:tariff[k] for k in ('provider','model','service_tier','context_rule','cache_rule','as_of','source','currency')},'tokens':buckets,'total_input_tokens':total,'tools':tools,'reference':reference,'basis':basis,'meter_complete':complete}
    return {'schema':schema,'normalized_usage':usage,'reasoning_tokens_subset':reasoning,'cost':metered_api_cost(usage,tariff)}


def supervised_cohort_cost(case_ids, outcomes, ledger, output_contract):
    """Review flags are not ground truth. Final independently assessed validity
    is separate from release/acceptance. All attempted-case costs are retained.
    No inferred quality of unreleased cases, no causal or statistical model.
    """
    if not isinstance(outcomes,list) or len(outcomes)!=len(case_ids) or {r.get('id') for r in outcomes}!=set(case_ids):raise ValueError('REVIEW_COVERAGE')
    matrix={'caught_error':0,'missed_error':0,'false_alarm':0,'correct_clear':0,'unknown':0}
    released=[];good=[];wrong=[];unknown=[];not_released=[];decision_unknown=[]
    for r in outcomes:
        evidence(r)
        initial,flag,release,valid=(r.get(k) for k in ('initial_correct','flagged','released','final_correct'))
        if any(x is not None and type(x) is not bool for x in (initial,flag,release,valid)):raise ValueError('REVIEW_OUTCOME_TYPE')
        if (initial is not None or valid is not None) and (not isinstance(r.get('truth_reference'),str) or not r['truth_reference'].strip()):raise ValueError('TRUTH_REFERENCE')
        if release is not True and valid is not None:raise ValueError('FINAL_NOT_RELEASED')
        cell='unknown' if None in (initial,flag) else ('false_alarm' if flag else 'correct_clear') if initial else ('caught_error' if flag else 'missed_error')
        matrix[cell]+=1
        if release is True:
            released.append(r['id']);(good if valid is True else wrong if valid is False else unknown).append(r['id'])
        elif release is False:not_released.append(r['id'])
        else:decision_unknown.append(r['id'])
    alloc=accepted_cost_ledger(case_ids,None if decision_unknown else released,ledger,output_contract)
    complete_truth=not unknown and not decision_unknown
    errors=matrix['caught_error']+matrix['missed_error'];correct=matrix['false_alarm']+matrix['correct_clear']
    total=alloc['ledger']['full_cost_eur']['total']
    return {'review_matrix':matrix,'known_review_pairs':len(case_ids)-matrix['unknown'],'error_detection_rate_known_pairs':str(F(matrix['caught_error'],errors)) if errors else None,'false_alarm_rate_known_pairs':str(F(matrix['false_alarm'],correct)) if correct else None,'released':len(released),'correct_released':len(good),'incorrect_released':len(wrong),'unverified_released':len(unknown),'not_released':len(not_released),'release_unknown':len(decision_unknown),'delivered_quality':str(F(len(good),len(released))) if complete_truth and released else None,'allocated_cost_per_correct_release_eur':str(F(total)/len(good)) if complete_truth and total is not None and good else None,'accepted_cost':alloc,'scope':'DECLARED_COHORT_WITH_SEPARATE_TRUTH_NOT_AUTHENTICATED','publication':'BLOCK_PUBLICATION'}


def integration_cost_allocation(items, *, years, annual_volume, scope):
    """Disjoint declared integration budget. One-time transition expense and
    capital outlay are separate from recurring fixed cash and capital allocation.
    Straight-line capital allocation is not cash; never add both in a cash ledger.
    Annual constant volume/cost assumption, zero residual; no tax or FX.
    Returns parameters for existing G3.3, not a separate valuation engine.
    """
    classes={'transition','capital','recurring'}
    if type(years) is not int or not 1<=years<=30 or not isinstance(scope,str) or not scope.strip() or not isinstance(items,list):raise ValueError('INTEGRATION_SCOPE')
    volume=None if annual_volume is None else _exact_cost(annual_volume)
    if volume==0:raise ValueError('INTEGRATION_VOLUME')
    seen=set();totals={k:F(0) for k in classes};unknown=set();covered=set()
    for r in items:
        evidence(r);k=r.get('class');i=r.get('id')
        if k not in classes or not isinstance(i,str) or not i.strip() or i in seen or r.get('currency')!='EUR' or r.get('basis') not in ('ASSUMPTION','DOCUMENTED_COST','EXPLICIT_ZERO'):raise ValueError('INTEGRATION_LINE')
        seen.add(i);covered.add(k);v=r.get('value')
        if r['basis']=='EXPLICIT_ZERO' and (v is None or _exact_cost(v)!=0):raise ValueError('ZERO_BASIS')
        if v is None:unknown.add(k)
        else:totals[k]+=_exact_cost(v)
    t={k:totals[k] if k in covered and k not in unknown else None for k in classes}
    c,tr,rec=t['capital'],t['transition'],t['recurring'];alloc=None if c is None or rec is None else c/years+rec
    fmt=lambda x:None if x is None else str(x)
    return {'scope':scope,'years':years,'annual_attempt_volume':fmt(volume),'firm_parameters_eur':{'investment_eur':fmt(c),'transition_eur':fmt(tr),'recurring_fixed_cash_annual_eur':fmt(rec)},'initial_cash_outlay_eur':fmt(None if c is None or tr is None else c+tr),'annual_capital_allocation_eur':fmt(None if c is None else c/years),'annual_recurring_plus_capital_allocation_eur':fmt(alloc),'recurring_allocated_cost_per_attempt_eur':fmt(None if alloc is None or volume is None else alloc/volume),'undiscounted_lifecycle_cash_eur':fmt(None if None in (c,tr,rec) else c+tr+rec*years),'missing_classes':sorted(classes-covered|unknown),'basis':'DECLARED_COST_ALLOCATION_NOT_ACCOUNTING_CERTIFICATION','publication':'BLOCK_PUBLICATION'}


def integration_firm_inputs(items, *, years, annual_volume, scope, periods_per_year):
    """Prepare G3.3 Economics fields from the *same* budget. Requires exact
    cent representability, complete declared class coverage and identical period.
    Caller must replace (not add to) the corresponding existing cost categories;
    allocation/amortization is deliberately absent from the cash fields.
    """
    if type(periods_per_year) is not int or not 1<=periods_per_year<=10000:raise ValueError('INTEGRATION_PERIODS')
    r=integration_cost_allocation(items,years=years,annual_volume=annual_volume,scope=scope)
    t=r['firm_parameters_eur']
    if any(v is None for v in t.values()):return {'firm_inputs':None,'allocation':r,'publication':'BLOCK_PUBLICATION'}
    def cents(v):
        x=F(v)*100
        if x.denominator!=1 or not 0<=x<=10**12:raise ValueError('INTEGRATION_CENT_REPRESENTATION')
        return int(x)
    fields={'investment_cents':cents(t['investment_eur']),'transition_cents':cents(t['transition_eur']),'fixed_cash_costs':(('integration_recurring',cents(F(t['recurring_fixed_cash_annual_eur'])/periods_per_year)),),'years':years,'periods_per_year':periods_per_year,'residual_cents':0}
    return {'firm_inputs':fields,'allocation':r,'status':'PREPARED_NOT_APPLIED_REPLACE_EXISTING_CATEGORIES','publication':'BLOCK_PUBLICATION'}
