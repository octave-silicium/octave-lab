"""G3 reference replay of Bastani & Cachon, SSRN 5962739, 2026-04-06.
Conditional theoretical scenarios, not wages, employment predictions or calibrated costs.
"""
from fractions import Fraction as F
from math import exp, log, sqrt, isfinite

BLOCK = 'BLOCK_PUBLICATION'

def _f(x):
    if type(x) not in (int,str,F): raise ValueError('EXACT_DECLARED_INPUT_REQUIRED')
    v=F(x)
    if v<0: raise ValueError('NONNEGATIVE_REQUIRED')
    return v

def _best(payoffs):
    return sorted(k for k,v in payoffs.items() if v==max(payoffs.values()))

def base(*,p,c0,c1,ch,r,l,ban_possible):
    """Sections 3–4, eqs. 1–3 and props. 1–4. Preserve ties. p in (0,1)."""
    p,c0,c1,ch,r,l=map(_f,(p,c0,c1,ch,r,l))
    if not 0<p<1 or min(ch,r,l)<=0 or type(ban_possible) is not bool: raise ValueError('BASE_DOMAIN')
    effort=c0+p*c1; w=effort/p; d=r+l
    if effort>=ch: raise ValueError('ASSUMPTION_1_NOT_MET')
    v={'H':r-ch,'HAI':r-effort,'AI':r-p*d}
    pi={'H':r-ch,'HAI':r-w,'AI':r-p*d}
    available=pi if ban_possible else {k:pi[k] for k in ('AI','HAI')}
    # The paper's strict proposition regimes; equality and outside focus retained.
    prop=None
    if effort<p*d:
        if d>w/p and ch<w: prop=1
        elif ch/p<d<w/p: prop=2
        elif w<d<min(ch/p,w/p): prop=3
        elif d>w/p and ch>w: prop=4
    return {'effort':effort,'success_wage':w,'agent_rent':w-effort,'system':v,'principal':pi,
            'system_best':_best(v),'principal_best':_best(available),'strict_proposition':prop,
            'principal_hai_dp':c0/p**2,'system_hai_dp':-c1,
            'scope':'CONDITIONAL_REFERENCE_MODEL','publication':BLOCK}

def selective(*,pl,ph,epsilon,c0,c1,r,l):
    """Sections 5.2, Lemmas 5–6 and Props 6–7; equal type priors.
    Comparisons are AI only, full inspection and selective inspection, not H.
    Marginal results only inside strict Assumption 1.
    """
    pl,ph,e,c0,c1,r,l=map(_f,(pl,ph,epsilon,c0,c1,r,l))
    if not 0<pl<ph<1 or not 0<=e<F(1,2) or min(c0,r,l)<=0:raise ValueError('SELECTIVE_DOMAIN')
    p=(pl+ph)/2; a=(ph-pl)/2; lo=(1-e)*pl+e*ph; hi=(1-e)*ph+e*pl; d=r+l
    w=c0/hi+c1; full=c0/lo+c1
    pi={'AI':r-p*d,'HAI':r-full,'SI':r-lo*d/2-(2-lo)*w/2}
    lower=(2-lo)*w/hi; upper=(2*full-(2-lo)*w)/lo
    strict=lower<d<upper
    marg=None
    if strict:
        marg={'inspection':(2-lo)/(2*hi),'repair':(2-lo)/2,
              'discernment':a*(d-c1+2*c0*(1-p)/hi**2),'inspection_to_repair':1/hi,
              'inspection_repair_cross':F(0),'inspection_discernment_cross':-2*a*(1-p)/hi**2,
              'repair_discernment_cross':a,
              'dprofit_da':(1-2*e)*(d-c1+2*c0*(1-p)/hi**2)/2,
              'dprofit_depsilon':-a*(d-c1+2*c0*(1-p)/hi**2)}
    # Six weak incentive constraints (5)-(10), report-independent contract.
    u_h=w-c0-hi*c1; u_l_ai=(1-lo)*w
    ic=[u_h-(1-hi)*w,u_h-(1-hi)*w,F(0),u_l_ai-(w-c0-lo*c1),u_l_ai-(w-c0-lo*c1),F(0)]
    return {'posterior_low':lo,'posterior_high':hi,'mean_p':p,'variance':a*a,
            'success_wage':w,'failure_wage':F(0),'principal':pi,'best':_best(pi),
            'assumption_1':strict,'thresholds':(lower,upper),'ic_slacks':ic,
            'marginal':marg,'scope':'CONDITIONAL_REFERENCE_MODEL','publication':BLOCK}

def _sig(x):
    if x>=0:return 1/(1+exp(-x))
    z=exp(x);return z/(1+z)

def response(w,q,c,k):
    """Eq. 4, globally compare boundary and concave-branch stationary point.
    At a tie choose no effort as in Lemma 1; floating tolerance is explicit.
    """
    if any(not isfinite(x) for x in (w,q,c,k)) or w<0 or min(c,k)<=0:raise ValueError('RESPONSE_DOMAIN')
    x=q; initial=_sig(k*q); gain=0.
    if w*k>4*c:
        s=(1+sqrt(max(0,1-4*c/(w*k))))/2
        if s>=1:raise ValueError('NUMERICAL_RANGE')
        candidate=log(s/(1-s))/k
        delta=w*(s-initial)-c*(candidate-q)
        if candidate>q and delta>1e-12*max(1.,w): x,gain=candidate,delta
    return {'x':x,'effort':x-q,'success':_sig(k*x),'gain':gain}

def continuous(*,p,c0,c,k,ql,qh,r,l):
    """Section 5.1 numerical reference replay. No global empirical inference.
    Search over bounded principal wage [0,R+L] and separately solve IC by
    bisection; candidate branch optimizer with both sides of low-state cutoff.
    No optimum claim beyond the paper's stated quasi-concavity assumption.
    """
    if any(not isfinite(x) for x in (p,c0,c,k,ql,qh,r,l)) or not 0<p<1 or not ql<0<qh or qh<abs(ql) or min(c0,c,k,r,l)<=0:raise ValueError('CONTINUOUS_DOMAIN')
    d=r+l
    def stats(w):
        h=response(w,qh,c,k); low=response(w,ql,c,k)
        gain=(1-p)*h['gain']+p*low['gain']; s=(1-p)*h['success']+p*low['success']
        return gain,(d-w)*s-l,h,low
    # Root of delta(w)=C0; exact bracket retained, no silent infeasibility.
    upper=max(1.,d)
    for _ in range(80):
        if stats(upper)[0]>=c0:break
        upper*=2
    else:raise ValueError('IC_BRACKET')
    lower=0.
    for _ in range(100):
        mid=(upper+lower)/2
        if stats(mid)[0]>=c0:upper=mid
        else:lower=mid
    wic=upper
    # If w exceeds D, principal payoff below -L and decreasing on improving branches.
    # For unconstrained comparison also evaluate w=0 and the jump around low threshold.
    lo,hi=0.,d
    for _ in range(100):
        mid=(lo+hi)/2
        if response(mid,ql,c,k)['effort']>0:hi=mid
        else:lo=mid
    cutoff_lo,cutoff_hi=lo,hi
    sh=_sig(k*qh); cutoff_h=c/(k*sh*(1-sh))
    boundaries=sorted(set([0.,d,cutoff_lo,cutoff_hi,min(d,cutoff_h)]))
    candidates=list(boundaries)
    # Smooth pieces have the paper's single maximum; retain both endpoints.
    for a,b in zip(boundaries,boundaries[1:]):
        if b-a<=1e-12:continue
        left,right=a,b
        for _ in range(100):
            m1=left+(right-left)/3; m2=right-(right-left)/3
            if stats(m1)[1]<stats(m2)[1]:left=m1
            else:right=m2
        candidates.append((left+right)/2)
    wstar=max(candidates,key=lambda w:stats(w)[1]); w=max(wstar,wic)
    gain,pi,h,low=stats(w)
    regime='IC_SLACK_OR_TIE' if wstar>=wic-1e-8*max(1.,wic) else 'IC_BINDING_BOTH' if h['effort']>0 else 'IC_BINDING_LOW_ONLY'
    return {'unconstrained_wage':wstar,'ic_wage':wic,'ic_bracket':(lower,upper),'chosen_wage':w,'profit_hai':pi,
            'profit_ai':d*((1-p)*_sig(k*qh)+p*_sig(k*ql))-l,'ic_surplus':gain-c0,'high':h,'low':low,
            'regime':regime,'scope':'NUMERICAL_REFERENCE_APPROXIMATION','publication':BLOCK}
