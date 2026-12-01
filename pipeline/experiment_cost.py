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
