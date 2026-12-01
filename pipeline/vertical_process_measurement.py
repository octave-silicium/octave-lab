"""Private VERTICAL-001: replay dated empirical developer measurements, no field transfer.
Dependency-free OLS for the exact published three-regressor specification.
"""
import csv, io, json, math, hashlib
from collections import Counter, defaultdict
from statistics import mean

BLOCK='BLOCK_PUBLICATION'
PINS={'early':'1493fc46dc379b15d2c39273fa7a7ee98767ff0d90dea113f300d7338f165746','late':'fa238b373596d5c7538f4203dd1cb316f66c1b460b11485eded6bc74430b3ceb','context':'25e4653500d13870aefc3046b7278e5153d9b056927b66573de2198bd2987445'}
COMMITS={'early':'7ff2d7670235f531dff77eff58355bd77392f396','late':'55f007216a26493f0a9b7650ab3191cad7fb9e7f'}
Z=1.959963984540054

def need(ok,msg):
    if not ok: raise ValueError(msg)

def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def pinned(raw,key):
    need(hashlib.sha256(raw).hexdigest()==PINS[key],'MEASUREMENT_PIN:'+key)
    return raw

def table(raw,key):
    return list(csv.DictReader(io.StringIO(pinned(raw,key).decode('utf-8-sig'),newline='')))

def number(x):
    if x is None or x=='':return None
    n=float(x);need(math.isfinite(n),'NONFINITE');return n

def invert(m):
    a=[list(r)+[float(i==j) for j in range(len(m))] for i,r in enumerate(m)]
    for i in range(len(m)):
        k=max(range(i,len(m)),key=lambda j:abs(a[j][i]));a[i],a[k]=a[k],a[i]
        v=a[i][i];need(abs(v)>1e-12,'SINGULAR_DESIGN');a[i]=[x/v for x in a[i]]
        for j in range(len(m)):
            if j!=i:
                v=a[j][i];a[j]=[x-v*y for x,y in zip(a[j],a[i])]
    return [r[len(m):] for r in a]

def dot(x,y):return sum(a*b for a,b in zip(x,y))

def fit(rows):
    """Rows: developer ID, assignment (0/1), pre-randomization predicted time, actual time.
    Effect = exp(beta)-1 in time, not change in tasks completed per hour.
    """
    n=len(rows);k=3;need(n>k,'REGRESSION_N')
    need(all(t in (0,1) and p>0 and y>0 and math.isfinite(p) and math.isfinite(y) for _,t,p,y in rows),'REGRESSION_DOMAIN')
    x=[[1.,float(t),math.log(p)] for _,t,p,_ in rows];y=[math.log(r[3]) for r in rows]
    inv=invert([[sum(r[i]*r[j] for r in x) for j in range(k)] for i in range(k)])
    beta=[dot(r,[sum(a[i]*b for a,b in zip(x,y)) for i in range(k)]) for r in inv]
    errors=[b-dot(a,beta) for a,b in zip(x,y)];h=[dot(a,[dot(r,a) for r in inv]) for a in x];need(all(v<1 for v in h),'LEVERAGE')
    influence=[dot(inv[1],a)*e for a,e in zip(x,errors)]
    cluster=defaultdict(float)
    for r,v in zip(rows,influence):cluster[r[0]]+=v
    G=len(cluster);need(G>1,'REGRESSION_CLUSTERS')
    variances={'nonrobust':sum(e*e for e in errors)/(n-k)*inv[1][1],'HC3':sum((v/(1-l))**2 for v,l in zip(influence,h)),'cluster_developer':sum(v*v for v in cluster.values())*G/(G-1)*(n-1)/(n-k)}
    return {'n':n,'developers':G,'time_effect':math.expm1(beta[1]),'ci95':{key:[math.expm1(beta[1]-Z*math.sqrt(v)),math.expm1(beta[1]+Z*math.sqrt(v))] for key,v in variances.items()}}

def early(raw):
    rows=table(raw,'early');need(len(rows)==246 and len({r['issue_id'] for r in rows})==246,'EARLY_ROWS')
    a=[];summary=[]
    for t in (0,1):
        g=[r for r in rows if number(r['ai_treatment'])==t];observed=[number(r['post_review_implementation_time']) for r in g if r['post_review_implementation_time']!=''];m=mean(observed)
        totals=[]
        for r in g:
            init=number(r['initial_implementation_time']);post=number(r['post_review_implementation_time']);total=init+(m if post is None else post);totals.append(total);a.append((r['dev_id'],t,number(r['predicted_time_no_ai']),total))
        summary.append({'assignment':t,'n':len(g),'missing_post_review':len(g)-len(observed),'initial_mean_minutes':mean(number(r['initial_implementation_time']) for r in g),'observed_post_review_mean_minutes':m,'total_mean_minutes_imputed':mean(totals)})
    need(len(a)==len(rows),'EARLY_ASSIGNMENT');return {'study':'METR early 2025','period':'2025-02 to 2025-06','source_sha256':PINS['early'],'commit':COMMITS['early'],'estimand':'exp(log-time treatment coefficient)-1; completed tasks, AI allowed vs disallowed','imputation':'Missing post-review time: observed mean of assignment group','groups':summary,'regression':fit(a),'transfer':'CONTEXT_ONLY'}

def late(raw):
    rows=table(raw,'late');need(len({r['id'] for r in rows})==len(rows),'LATE_DUPLICATE');counts=Counter((r['treatmentAssignment'],r['status']) for r in rows)
    need(all(r['treatmentAssignment'] in ('AI-allowed','AI-disallowed') and r['status'] in ('complete','incomplete','ditched','corrupted','cheating') and r['isPanelDeveloper'] in ('True','False') for r in rows),'LATE_ENUM')
    selected={'complete':[],'started':[]};started_clean=[];missing=0
    for r in rows:
        if r['status']=='ditched':continue
        init=number(r['initialImplementationTime']);post=number(r['postReviewImplementationTime']);p=number(r['estimatedTimeWithoutAI']);missing+=post is None
        if init is None or p is None or p<=0:continue
        total=init+(0 if post is None else post);q=(r['developerId'],int(r['treatmentAssignment']=='AI-allowed'),p,total,r['isPanelDeveloper'])
        if r['status']=='complete' and total>0:selected['complete'].append(q)
        if init!=0:
            need(total>0,'LATE_STARTED_TIME');selected['started'].append(q)
            if r['status'] not in ('cheating','corrupted'):started_clean.append(q)
    results={}
    for name,g in selected.items():
        results[name]={scope:fit([r[:4] for r in g if scope=='all' or r[4]==('True' if scope=='panel' else 'False')]) for scope in ('all','panel','new')}
    return {'study':'METR late 2025','period':'started August 2025; published 2026-02-24','source_sha256':PINS['late'],'commit':COMMITS['late'],'rows':len(rows),'developers':len({r['developerId'] for r in rows}),'status_counts':[{'assignment':a,'status':s,'n':n} for (a,s),n in sorted(counts.items())],'missing_post_review_non_ditched':missing,'imputation':'Source script zero-fills missing post-review time; not same method as early study','estimand':'exp(log-time treatment coefficient)-1; source started subset also uses total recorded time, not initial-only time','regressions':results,'started_excluding_flagged_sensitivity':{scope:fit([r[:4] for r in started_clean if scope=='all' or r[4]==('True' if scope=='panel' else 'False')]) for scope in ('all','panel','new')},'flagged_rows_in_source_started':len(selected['started'])-len(started_clean),'selection_warning':'Recruitment, task selection, differential completion, compensation change and parallel agent time measurement; authors regard point estimate as unreliable for current uplift.','transfer':'CONTEXT_ONLY'}

# Public document observations; not native imported datasets or process measurements.
CONTEXT=[
 {'id':'cui-2026','source':'https://doi.org/10.1287/mnsc.2025.00535','locator':'Published online 2026-02-27, abstract; June 2025 author manuscript table 3 separately','metric':'weekly completed-task relative change; pooled W-IV (LATE among adopters)','value':26.08,'se':10.3,'unit':'percent','n':4867,'scope':'Three companies; Copilot access randomization; imperfect compliance','limit':'Not elapsed time, acceptance rate, French productivity or autonomous replacement.','admission':'DOCUMENTARY_ONLY'},
 {'id':'cui-2025-build','source':'https://www.mertdemirer.com/Papers/Demirer_AI_productivity.pdf','locator':'June 2025 manuscript, Table 3, p.12, pooled W-IV build success rate','metric':'relative change in build success rate','value':-5.53,'se':3.64,'unit':'percent of control mean, NOT percentage points','scope':'Microsoft and Accenture measurements; no measure at anonymous company','limit':'Different outcome from completed tasks, no final delivered-output quality; manuscript version, not independently replicated.','admission':'DOCUMENTARY_ONLY'},
 {'id':'koreis-2024','source':'https://doi.org/10.1108/IJLM-03-2023-0127','locator':'Publisher abstract, Findings and Design/methodology','metric':'maximum reported reduction in picking task time','value':-33.57,'unit':'percent','n':2086260,'scope':'Longitudinal retail warehouse pilot; robot follows human picker; 57239 hybrid visits, 2029021 manual','limit':'Observational context, maximum effect not average; not autonomous sorting, no complete costs; full text and microdata not reviewed.','admission':'ABSTRACT_ONLY'},
 {'id':'insee-2025','source':'https://www.insee.fr/fr/statistiques/9036065','locator':'Table France, 2025, published 2026-09-18; Eurostat extraction 2026-08-28','metric':'hourly labour cost','value':44.7,'unit':'EUR/hour','scope':'France, market B–N, firms >=10 employees, FTE hourly average','limit':'Not hourly cost for a specific occupation or workflow; not NACE J only. Original XLSX not recovered.','admission':'DOCUMENTARY_ONLY'},
 {'id':'insee-ict-j-2026','source':'https://www.insee.fr/fr/statistiques/9050412','locator':'Detailed ICT labour cost table, Information, communication, annual change Q2 2026','metric':'nominal hourly labour cost year-on-year change','value':3.3,'unit':'percent','scope':'France, information and communication, CVS-CJO, Q2 2026','limit':'Index change, not euro level; cannot be combined with broad B–N level to infer J cost.','admission':'DOCUMENTARY_ONLY'},
]

def project(context_raw,early_raw,late_raw):
    base=json.loads(pinned(context_raw,'context'));p=base['result'];need(base['sha256']==digest(p) and p['publication']==BLOCK,'CONTEXT_DIGEST')
    need(len(p['processes'])==9 and len({r['id'] for r in p['processes']})==9,'CONTEXT_SCOPE')
    e=early(early_raw);l=late(late_raw);out=[]
    for r in p['processes']:
        need(r['publication']==BLOCK and r['task_equivalence']=='NOT_ESTABLISHED' and r['technology_eligibility'] is None and r['economic_impact'] is None and all(v is None for v in r['economic_inputs'].values()),'CONTEXT_NO_TRANSFER')
        digital=r['modality']=='DIGITAL';need(digital or r['modality']=='PHYSICAL','MODALITY')
        related=['METR early 2025','METR late 2025','cui-2026','cui-2025-build'] if digital else ['koreis-2024'] if r['id'].endswith('sort-rigid-products') else []
        out.append({'id':r['id'],'modality':r['modality'],'label':r['label'],'context_evidence':related+['insee-2025']+(['insee-ict-j-2026'] if digital else []),'evidence_scope':'RELATED_CONTEXT_NOT_CALIBRATION','economic_inputs':r['economic_inputs'],'technology_eligibility':None,'economic_impact':None,'publication':BLOCK})
    result={'publication':BLOCK,'prior_context_sha256':PINS['context'],'measurements':[e,l],'documentary_context':CONTEXT,'processes':out,'audit':{'processes':len(out),'replayed_source_datasets':2,'replayed_regressions':7,'additional_sensitivity_regressions':3,'original_inputs_missing':sum(len(r['economic_inputs']) for r in out),'target_empirical_inputs_filled':0,'impact_estimates':0},'limits':['No comparison of METR cohorts as a clean technology time trend.','All study outcomes remain native; no general conversion between completed work and time or transfer to French jobs.','No complete per-process costs, target acceptance denominator, field capacity, demand or workplace evidence; no quantitative economic propagation.']}
    return {'result':result,'sha256':digest(result)}
