"""Conditional reference calculations for Falk & Tsoukalas, arXiv:2603.20617v4.
Not a calibrated market, employment forecast, fiscal recommendation or production route.
Exact rational inputs/outputs; independent extensions are not silently combined.
"""
from fractions import Fraction as F

SOURCE = "https://arxiv.org/abs/2603.20617v4"


def exact(value):
    if type(value) not in (int, str) or len(str(value)) > 128:
        raise ValueError("EXACT_INPUT_REQUIRED")
    try:
        return F(value)
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("INVALID_SCENARIO_INPUT") from exc


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def bounded(x, lo=0, hi=1):
    return max(F(lo), min(F(hi), x))


def optimum(linear, curvature):
    """Set of maximizers of linear*x - curvature*x²/2 over [0,1]."""
    if curvature == 0:
        if linear == 0:
            return F(0), F(1)
        point = F(int(linear > 0))
    else:
        point = bounded(linear / curvature)
    return point, point


def pack(x):
    if isinstance(x, F):
        return str(x)
    if isinstance(x, tuple):
        return [pack(v) for v in x]
    if isinstance(x, dict):
        return {key: pack(v) for key, v in x.items()}
    return x


def decreasing_root(fn):
    """Guaranteed enclosure for a continuous strictly decreasing marginal gain."""
    if fn(F(0)) <= 0:
        return F(0), F(0)
    if fn(F(1)) >= 0:
        return F(1), F(1)
    lo, hi = F(0), F(1)
    for _ in range(64):
        mid = (lo + hi) / 2
        v = fn(mid)
        if not v:
            return mid, mid
        if v > 0:
            lo = mid
        else:
            hi = mid
    return lo, hi


def reference(*, n, labor, wage, cost, friction, spending, replacement, autonomous,
              scope, worker_weight="0", coalition_size=1, profit_share="0",
              capital_recycling="0", productivity="1", wage_decline="0"):
    """P1–P6, P9–P10, corollaries 1–3; each extension is a separate comparison.

    Rates are closed intervals: equal endpoints mean a unique exact solution.
    Productivity/wage roots are enclosed by rational bisection (width <= 2^-64).
    Monetary quantities must use one common currency, time and task perimeter.
    Replacement >1 is allowed for baseline sign reversal only; extensions retain
    their paper restrictions. No measured parameters, rights or release implied.
    """
    check(type(n) is int and 1 <= n <= 10**9, "FIRM_COUNT")
    check(type(coalition_size) is int and 1 <= coalition_size <= n, "COALITION_SIZE")
    check(isinstance(scope, str) and bool(scope.strip()) and len(scope) <= 500, "SCOPE_REQUIRED")
    L, w, c, k, lam, eta, A, mu, eps, rho, phi, b = map(exact, (
        labor, wage, cost, friction, spending, replacement, autonomous,
        worker_weight, profit_share, capital_recycling, productivity, wage_decline))
    check(L > 0 and w > 0 and 0 <= c <= w and k >= 0 and A >= 0, "COST_DOMAIN")
    check(0 < lam <= 1 and eta >= 0 and 0 <= mu <= 1, "INCOME_DOMAIN")
    check(0 <= eps < 1 and 0 <= rho < 1 and phi >= 1 and b >= 0, "EXTENSION_DOMAIN")
    check(not (eta > 1 and (eps or rho or phi != 1 or b)), "SIGN_REVERSAL_BASELINE_ONLY")
    check(not b or (k > 0 and w-b > c), "WAGE_TAKING_DOMAIN")
    check(phi == 1 or (k > 0 and n > 1), "PRODUCTIVITY_DOMAIN")
    s, ell = w-c, lam*(1-eta)*w
    ne, co = optimum(s-ell/n, k), optimum(s-ell, k)
    sp = optimum(-(1-eta)*w, F(0)) if mu == 1 else optimum(s-ell-mu*(1-eta)*w/(1-mu), k)
    tau = ell*(1-F(1,n))
    def totals(a):
        D = A + lam*w*L*n - ell*L*n*a
        W = w*L*n*(1-(1-eta)*a)
        K = D - L*n*(w-s*a+k*a*a/2)
        return {"demand": D, "worker_income": W, "owner_profit": K,
                "weighted_nominal_objective": mu*W+(1-mu)*K,
                "nonnegative_owner_profit": K >= 0}
    def at(interval):
        return totals(interval[0]) if interval[0] == interval[1] else None
    K0, Kn, Kc = totals(F(0)), at(ne), at(co)
    # Revenue recycling is a distinct policy, not combined with other extensions.
    # For monopoly lambda=1, the current-rebate formula is 0/0: no identified rate.
    recycle_denom = 1-lam/n
    result = {"source": SOURCE, "scope": scope, "evidence_type": "CONDITIONAL_SCENARIO",
        "publication": "BLOCK_PUBLICATION", "inputs": {"n": n, "labor": L,
        "wage": w, "cost": c, "friction": k, "spending": lam, "replacement": eta,
        "autonomous": A, "worker_weight": mu, "coalition_size": coalition_size,
        "profit_share": eps, "capital_recycling": rho, "productivity": phi, "wage_decline": b},
        "saving": s, "demand_loss": ell, "marginal_externality": tau,
        "entry_threshold_n": ell/s if s else None, "nash": ne, "cooperative": co,
        "weighted_planner": sp, "rate_gap": (ne[0]-co[1], ne[1]-co[0]),
        "interior_gap_formula": tau/k if k and 0 < ne[0] < 1 and 0 < co[0] < 1 else None,
        "baseline_totals": K0, "nash_totals": Kn, "cooperative_totals": Kc,
        "profit_gap_vs_cooperative": Kc["owner_profit"]-Kn["owner_profit"] if Kn and Kc else None,
        "profit_change_vs_no_automation": Kn["owner_profit"]-K0["owner_profit"] if Kn else None,
        "prisoners_dilemma_frictionless": k == 0 and ell/n < s < ell,
        "both_full": ne == co == (F(1), F(1)),
        "tax_or_subsidy": tau, "tax_current_recycling": tau/recycle_denom if recycle_denom else None,
        "corrected_rate_precommitted_rebate": optimum(s-tau-ell/n, k),
        "coalition_rate": optimum(s-ell*F(coalition_size,n), k),
        "limitations": ["symmetric firms, fixed output baseline, one sector/period, nominal income flows",
            "task substitution assumed to displace paid work; not an observed headcount",
            "tax/subsidy targets only this profit benchmark, not real welfare or legal incidence",
            "recovery and spending exogenous; no empirical calibration or cross-extension composition"]}
    # Proposition 3 / 10: only under nonnegative profits across relevant profiles.
    # Concavity in own rate and affine rivals imply the corner minimum below.
    min_pi = A/n+(lam-1)*w*L + L*(min(F(0),s-ell/n-k/2) - max(F(0),ell)*(n-1)/n)
    if eps or rho:
        check(min_pi >= 0, "RECYCLING_NONNEGATIVE_PROFIT_DOMAIN")
    for label, rate in (("worker_sharing",lam*eps),("capital_recycling",rho)):
        effective = n-rate*(n-1)
        result[label] = {"effective_n": effective, "nash": optimum(s-ell/effective,k),
                         "cooperative": co, "nonnegative_profit_domain_verified": min_pi >= 0}
    if phi != 1:
        q = phi-1
        check(A+lam*w*L*n-ell*L*n > 0, "POSITIVE_DEMAND_DOMAIN")
        def marginal(a):
            D = A+lam*w*L*n-ell*L*n*a
            return s-ell/n + D*q*(n-1)/(n*n*L*(1+q*a))-k*a
        rate = decreasing_root(marginal)
        result["productivity_extension"] = {"nash": rate, "cooperative": co,
            "output_at_bounds": tuple(L*n*(1+q*a) for a in rate),
            "price_at_bounds": tuple((A+lam*w*L*n-ell*L*n*a)/(L*n*(1+q*a)) for a in rate),
            "real_welfare_not_measured": True}
    if b:
        # w(a)=w-b*a, wage taking on both sides; no general planner wage feedback.
        result["wage_extension"] = {"nash": decreasing_root(lambda a:(w-b*a)*(1-lam*(1-eta)/n)-c-k*a),
            "cooperative": decreasing_root(lambda a:(w-b*a)*(1-lam*(1-eta))-c-k*a),
            "wage_taking_benchmark": True}
        if mu == 1:
            result["wage_extension"]["weighted_planner"] = optimum(-(1-eta), F(0))
        else:
            coefficient = 1-(1-eta)*(lam+mu/(1-mu))
            if k+b*coefficient > 0:
                result["wage_extension"]["weighted_planner"] = decreasing_root(
                    lambda a:(w-b*a)*coefficient-c-k*a)
            else:
                result["wage_extension"]["weighted_planner"] = None
                result["wage_extension"]["planner_limitation"] = "MONOTONICITY_NOT_ESTABLISHED"
    return pack(result)


def free_entry(*, labor, wage, cost, friction, spending, replacement, autonomous, entry_cost, scope):
    """P7/P8 restricted ell>s, s>0; integer equilibrium, not market prediction."""
    L,w,c,k,lam,eta,A,kap=map(exact,(labor,wage,cost,friction,spending,replacement,autonomous,entry_cost))
    check(isinstance(scope,str) and bool(scope.strip()) and len(scope)<=500,"SCOPE_REQUIRED")
    check(L>0 and w>c>=0 and k>=0 and 0<lam<=1 and 0<=eta<1 and A>0 and kap>0,"ENTRY_DOMAIN")
    s,ell=w-c,lam*(1-eta)*w
    check(ell>s,"ENTRY_REQUIRES_LOSS_GT_SAVING")
    threshold=ell/s
    check(k>0 or (lam==1 and threshold.denominator!=1),"FRICTIONLESS_ENTRY_DOMAIN")
    check(A+(lam-1)*w*L>=kap,"NO_VIABLE_MARKET")
    # Profit strictly decreases in N under ell>s; binary search finite upper bound.
    def profit(n):
        a=optimum(s-ell/n,k)[0]
        return A/n+(lam-1)*w*L+L*((s-ell)*a-k*a*a/2)
    lo,hi=1,int(A/kap)+1
    check(hi<=10**12,"ENTRY_SEARCH_BOUND")
    while hi-lo>1:
        mid=(lo+hi)//2
        if profit(mid)>=kap: lo=mid
        else: hi=mid
    return pack({"source":SOURCE,"scope":scope,"evidence_type":"CONDITIONAL_SCENARIO",
        "publication":"BLOCK_PUBLICATION","n":lo,"threshold":threshold,"automation":optimum(s-ell/lo,k),
        "profit":profit(lo),"next_entrant_profit":profit(lo+1),"entry_cost":kap,
        "entry_deterred_by_automation":lo<=threshold<lo+1 and A/(lo+1)+(lam-1)*w*L>=kap and profit(lo+1)<kap})
