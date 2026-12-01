"""Robotic cell cost/capacity adapter for G3.3, conditional scenarios only."""
from fractions import Fraction as F
from .experiment_cost import _exact_cost

TIME = ("running", "planned_stop", "fault", "waiting_human", "idle")
CAPITAL = ("robot", "tooling", "cell_safety", "installation")
RECUR = ("maintenance", "software", "other_fixed", "human_paid", "consumables", "scrap_rework")
def robot_cell_cost(row):
    """Same declared cell, year, currency, product and quality contract.
    Time states are disjoint scheduled hours. Running includes failed attempts.
    Separate paid labor from active person-hours; never infer wages from uptime.
    Explicit zero required; missing inputs block dependent outputs.
    Straight-line economic allocation, not accounting advice or discounted NPV.
    """
    for k in ("cell_id","period","output_contract","reference"):
        if not isinstance(row.get(k),str) or not row[k].strip(): raise ValueError("SCOPE:"+k)
    if row.get("currency") not in ("EUR","USD") or row.get("basis") not in ("ASSUMPTION","DECLARED_MEASUREMENT"): raise ValueError("BASIS")
    def n(v): return None if v is None else _exact_cost(v)
    def group(key, names):
        d=row.get(key,{})
        if not isinstance(d,dict) or not set(d)<=set(names): raise ValueError("COMPONENT:"+key)
        return {k:n(d.get(k)) for k in names}
    def total(xs): return None if any(x is None for x in xs) else sum(xs,F(0))
    def ratio(a,b): return None if a is None or b is None or b==0 else a/b
    def fmt(x): return None if x is None else str(x)
    time=group("hours",TIME); scheduled=n(row.get("scheduled_hours"))
    time_sum=total(list(time.values()))
    if scheduled is not None and (sum(x for x in time.values() if x is not None)>scheduled or (time_sum is not None and time_sum!=scheduled)): raise ValueError("TIME_RECONCILIATION")
    cap=total(list(group("capital",CAPITAL).values()))
    recurring=total(list(group("recurring",RECUR).values()))
    transition=n(row.get("transition_expense")); life=n(row.get("economic_life_years")); residual=n(row.get("residual_value"))
    if life is not None and life<=0: raise ValueError("LIFE")
    if cap is not None and residual is not None and residual>cap: raise ValueError("RESIDUAL")
    allocation=None if None in (cap,residual,life) else (cap-residual)/life
    power=group("kw_by_state",TIME)
    energy=total([None if None in (time[k],power[k]) else time[k]*power[k] for k in TIME])
    tariff=n(row.get("energy_price_per_kwh"))
    energy_cost=None if None in (energy,tariff) else energy*tariff
    attempts=n(row.get("attempted_units")); delivered=n(row.get("delivered_units")); good=n(row.get("correct_delivered_units"))
    for v in (attempts,delivered,good):
        if v is not None and v.denominator!=1: raise ValueError("UNIT_COUNT")
    for a,b in ((delivered,attempts),(good,delivered),(good,attempts)):
        if None not in (a,b) and a>b: raise ValueError("OUTPUT_RECONCILIATION")
    if time["running"]==0 and attempts not in (None,0): raise ValueError("ZERO_RUNNING")
    ideal=n(row.get("ideal_cycle_seconds"))
    if ideal==0: raise ValueError("CYCLE")
    theoretical=None if None in (ideal,time["running"]) else time["running"]*3600/ideal
    active=n(row.get("human_active_person_hours")); paid=n(row.get("human_paid_person_hours"))
    if None not in (active,paid) and active>paid: raise ValueError("HUMAN_HOURS")
    teleop=n(row.get("teleoperation_person_hours")); interventions=n(row.get("intervention_count"))
    if None not in (teleop,active) and teleop>active: raise ValueError("TELEOP_HOURS")
    if interventions is not None and interventions.denominator!=1: raise ValueError("INTERVENTION_COUNT")
    available=None if None in (scheduled,time["planned_stop"],time["fault"],time["waiting_human"]) else scheduled-time["planned_stop"]-time["fault"]-time["waiting_human"]
    annual=total([allocation,recurring,energy_cost]); initial=total([cap,transition])
    # Constant annual output and operating cash across the declared economic life only.
    lifecycle=total([cap,transition,None if None in (life,recurring,energy_cost) else life*(recurring+energy_cost)])
    lifecycle=None if None in (lifecycle,residual) else lifecycle-residual
    lifetime_good=None if None in (life,good) else life*good
    return {"lifecycle_net_cash_undiscounted_constant_year":fmt(lifecycle),"lifecycle_cash_per_correct_unit_constant_year":fmt(ratio(lifecycle,lifetime_good)),"interventions_per_scheduled_hour":fmt(ratio(interventions,scheduled)),"teleoperation_person_hours":fmt(teleop),"active_person_hours_per_correct_unit":fmt(ratio(active,good)),"basis":row["basis"],"currency":row["currency"],"scheduled_hours":fmt(scheduled),"available_fraction":fmt(ratio(available,scheduled)),"running_fraction":fmt(ratio(time["running"],scheduled)),"attempts_per_running_hour":fmt(ratio(attempts,time["running"])),"correct_fraction_of_delivered":fmt(ratio(good,delivered)),"correct_per_scheduled_hour":fmt(ratio(good,scheduled)),"ideal_running_capacity_units":fmt(theoretical),"energy_kwh":fmt(energy),"energy_cost":fmt(energy_cost),"initial_cash":fmt(initial),"annual_capital_allocation":fmt(allocation),"annual_operating_cash":fmt(total([recurring,energy_cost])),"annual_allocated_cost":fmt(annual),"allocated_cost_per_correct_unit":fmt(ratio(annual,good)),"human_active_person_hours":fmt(active),"human_paid_person_hours":fmt(paid),"scope":"DECLARED_CELL_SCENARIO_NOT_CALIBRATED_TCO","publication":"BLOCK_PUBLICATION"}
