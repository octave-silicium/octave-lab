"""Conservative conditional calculation receipts; no cross-scope or native-unit arithmetic."""
from dataclasses import dataclass,asdict
from decimal import Decimal,localcontext,ROUND_HALF_EVEN
from .economic_core import Quantity,require,identity,canonical,digest

# Explicit semantic operations, not merely dimension matching.
RULES={
    "LABOR_HOURS":(("MINUTE_PER_UNIT","UNIT"),"HOUR"),
    "LABOR_COST":(("HOUR","EUR_PER_HOUR"),"EUR"),
    "VARIABLE_COST":(("EUR_PER_UNIT","UNIT"),"EUR"),
    "UNIT_COST":(("EUR","UNIT"),"EUR_PER_UNIT"),
    "THROUGHPUT":(("UNIT","HOUR"),"UNIT_PER_HOUR"),
}
@dataclass(frozen=True)
class Calculation:
    id:str
    revision:int
    operation:str
    input_refs:tuple
    output_claim_ref:str
    @property
    def key(self):return identity(self.id,self.revision)

def calculate(graph,calc):
    calc.key
    require(calc.operation in RULES,"UNQUALIFIED_OPERATION")
    require(isinstance(calc.input_refs,tuple) and len(calc.input_refs)==2 and len(set(calc.input_refs))==2 and all(k in graph.parameters for k in calc.input_refs),"CALC_INPUTS")
    require(calc.output_claim_ref in graph.claims,"CALC_OUTPUT")
    a,b=(graph.parameters[k] for k in calc.input_refs)
    c=graph.claims[calc.output_claim_ref]
    types,out=RULES[calc.operation]
    require(c.claim_type=="CONDITIONAL_SCENARIO" and set(c.parameter_refs)==set(calc.input_refs) and not c.dependency_refs,"CALC_CONDITIONAL_ONLY")
    require(a.scope==b.scope==c.scope,"CALC_SCOPE")
    require(a.quantity.unit==types[0] and b.quantity.unit==types[1],"CALC_UNITS")
    require(a.basis=="ASSUMPTION" or b.basis=="ASSUMPTION","CALC_ASSUMPTION")
    require(all(p.quantity.value is not None and p.quantity.value>=0 and p.quantity.lower is None for p in (a,b)),"CALC_UNKNOWN_NEGATIVE_OR_BOUNDED")
    x,y=a.quantity.value,b.quantity.value
    with localcontext() as ctx:
        ctx.prec=34;ctx.rounding=ROUND_HALF_EVEN
        if calc.operation in {"UNIT_COST","THROUGHPUT"}:
            require(y>0,"ZERO_DENOMINATOR")
            value=x/y
        elif calc.operation=="LABOR_HOURS":value=x*y/Decimal(60)
        else:value=x*y
    require(c.quantity==Quantity(value,out),"CALC_RESULT_MISMATCH")
    return {"calculation_ref":calc.key,"operation":calc.operation,"input_refs":list(calc.input_refs),"output_claim_ref":c.key,"result":str(value),"unit":out,"precision":34,"rounding":"ROUND_HALF_EVEN","graph_sha256":graph.fingerprint,"publication":"BLOCK_PUBLICATION","evidence_type":"CONDITIONAL_SCENARIO"}


# POSTLAB-GAP-002: SH08 conditional labor-hours identity; no new engine.
def labor_rebound(q0, q1, a0, a1, *, scope):
    """Homogeneous quality-adjusted output Q and human hours/unit a; same scope.

    Inputs are explicit scenario values, exact integers or decimal/fraction strings.
    No employment/persons, causal estimate, market equilibrium or forecast.
    """
    from fractions import Fraction
    def exact(x):
        if type(x) not in (int,str):
            raise ValueError("EXACT_INPUT_REQUIRED")
        try:
            y=Fraction(x)
        except (ValueError, ZeroDivisionError, OverflowError) as exc:
            raise ValueError("INVALID_SCENARIO_INPUT") from exc
        if y<0:
            raise ValueError("NEGATIVE_INPUT")
        return y
    if not isinstance(scope,str) or not scope.strip():
        raise ValueError("SCOPE_REQUIRED")
    q0,q1,a0,a1=map(exact,(q0,q1,a0,a1))
    if q0==0 or a0==0:
        raise ValueError("POSITIVE_BASELINE_REQUIRED")
    h0,h1=q0*a0,q1*a1
    expected=q0*a1
    savings=h0-expected
    def fmt(x):return None if x is None else str(x)
    rebound=(h1-expected)/savings if savings>0 else None
    threshold=a0/a1 if a1 else None
    return {"scope":scope,"q0":fmt(q0),"q1":fmt(q1),"a0":fmt(a0),"a1":fmt(a1),
            "baseline_human_hours":fmt(h0),"scenario_human_hours":fmt(h1),
            "human_hours_ratio":fmt(h1/h0),"human_hours_change":fmt((h1-h0)/h0),
            "production_multiplier":fmt(q1/q0),"productivity_multiplier":fmt(threshold),
            "compensation_output_multiplier":fmt(threshold),
            "compensation_output_growth":fmt(threshold-1 if threshold is not None else None),
            "compensation_possible_at_finite_output":a1>0,
            "effective_compensation_ratio":fmt(h1/h0),"fixed_output_expected_hours":fmt(expected),
            "rebound_fraction":fmt(rebound),"rebound_defined":savings>0,
            "rebound_regime":("NOT_DEFINED" if rebound is None else "NEGATIVE" if rebound<0 else "NONE" if rebound==0 else "PARTIAL" if rebound<1 else "FULL" if rebound==1 else "BACKFIRE"),
            "evidence_type":"CONDITIONAL_SCENARIO","publication":"BLOCK_PUBLICATION",
            "limitations":["same homogeneous quality-adjusted output and period","human hours per unit exogenous; no fixed labor or indirect labor unless consistently included in input","zero unit human labor means no finite output restores positive baseline hours","rebound refers to human-hours savings, not compute or energy","no observed elasticities, indirect market effects or headcount inference"]}
