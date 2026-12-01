"""VERTICAL-001: pinned G1 context + G2 proposals + existing process/prospect contracts.
No sector-task join, occupational eligibility, or empirical scenario calibration.
"""
from dataclasses import asdict,replace
from decimal import Decimal
from . import economic_core as core, economic_prospective as prospect
from .work_actions import Action, Evidence, Modality, Status
from .work_process import Process,Step,Transition
from .vertical_adoption import build as adoption_build
from .vertical_scenarios import compare
from .l01_context_bridge import ContextBridge

BLOCK='BLOCK_PUBLICATION'
PINS={'size':'5c8d7f499bc36b74cbc2e8598fdff24e5c51087cffd99d0c829d2b12da95f9a7','nace':'0c701942ea3d15bd1350e6938b27a5713f9d39f366b620723995b98077a469a8','context':'883116ff9bf1ac7cd503bfa2d5557ceb4e9b0d693d790cfd33adcf7877bfde08'}

def make_process(row,source_sha):
    core.require(row['eligibility']=='NOT_ESTABLISHED' and row['relation']=='RELATED','PROPOSED_ONLY')
    a=row['action'];ev=tuple(Evidence(**e) for e in a['evidence']);parent=(row['task_ref'],)
    candidate=Action(a['id'],a['revision'],parent,a['verb'],a['object'],a['context'],tuple(a['inputs']),tuple(a['outputs']),tuple(a['acceptance']),Modality(a['modality']),tuple(a['constraints']),ev,Status.PROPOSED)
    # The other actions are explicitly authored proposals, not native O*NET statements.
    provenance=Evidence('L01/L02 context projection','proposed process decomposition; '+row['action_ref'],source_sha,'REFERENCE')
    def extra(key,verb,inputs,outputs,acceptance):
        return Action('octave:action:'+key,1,parent,verb,'software change','Hypothetical authorized software maintenance process',inputs,outputs,acceptance,Modality.DIGITAL,('Human responsibility, access and security review required',),(provenance,),Status.PROPOSED)
    intake=extra('triage-change','Qualify',('reported issue',),candidate.inputs,('Scope and authorized access confirmed',))
    review=extra('verify-change','Verify',candidate.outputs,('review decision',),('Regression tests, quality and security acceptance',))
    release=extra('release-change','Approve',('review decision',),('accepted change',),('Human approval and controlled release',))
    escalate=extra('escalate-change','Escalate',('review decision',),('human remediation request',),('No unapproved release',))
    p=Process('octave:process:software-maintenance-candidate',1,'Proposed workflow; not observed in a firm or mapped to French NACE J','intake',(Step('intake',intake,'human','authorized repository'),Step('candidate',candidate,'human or candidate system','unqualified target system'),Step('verify',review,'human','test environment'),Step('release',release,'human','release control'),Step('escalate',escalate,'human','remediation queue')),(Transition('intake','candidate','authorized'),Transition('candidate','verify','candidate output available'),Transition('verify','release','accepted'),Transition('verify','escalate','rejected or uncertain')),('release','escalate'),('reported issue',))
    return {'definition':asdict(p),'audit':p.audit(),'source_action_ref':row['action_ref'],'native_task_ref':row['task_ref'],'benchmark_id':row['benchmark_id'],'context_sha256':source_sha,'unqualified_fields':row['unqualified_fields'],'scope_transfer':'NOT_ESTABLISHED','publication':BLOCK}

def structural(process,source_sha):
    # Scope is the hypothetical process, NEVER the French survey population.
    s=core.Scope('Hypothetical software maintenance service','FR illustrative only','No verified NACE/occupation crosswalk','2026-12-01','2026-12-01','nominal EUR, hypothetical')
    ev=core.Evidence('vp:reference',1,'REFERENCE','L01/L02 private context',process['source_action_ref'],source_sha,'2026-12-01','2026-12-01',None,'UNQUALIFIED','REFERENCE_ONLY')
    assumptions={'adoption':'0.5','zero':'0'}
    ae=core.Evidence('vp:assumption',1,'ASSUMPTION','Analyst-authored illustrative assumptions','adoption alternatives, not Eurostat rates',core.digest(core.canonical(assumptions)),'2026-12-01','2026-12-01',None,'INTERNAL_ONLY','ASSUMED')
    pars=[core.Parameter('vp:'+k,1,s,core.Quantity(Decimal(v),'FRACTION'),'ASSUMPTION',(ae.key,),'Hypothetical adoption; not survey-derived') for k,v in assumptions.items()]
    initial=core.Claim('vp:initial',1,'NON_IDENTIFIABLE','Target process timing, eligibility and firm adoption are unknown','Determine what must be measured before estimating impact',s,None,(ev.key,),(),'Proposed process only','No firm observation','No change or alternative process','Obtain matched process measurements',())
    kinds={'technology':'TECHNOLOGY','action':'ACTION','process':'PROCESS','firm':'FIRM','market':'MARKET','labor':'ROLE','supplier':'FIRM','households':'POPULATION'}
    nodes={k:core.Entity('vp:'+k,1,t,k,process['source_action_ref'] if k=='action' else 'hypothetical process scenario') for k,t in kinds.items()}
    specs=[('technology','action',('M001','M004','M007'),'Candidate system meets target context quality and permissions','Test paired human and system outcomes'),('action','process',('M014','M017','M018'),'Verification, rework and bottlenecks determine net process time','Measure all steps and failed outputs'),('process','firm',('M027','M032','M033'),'Net cost and capacity change only if output quality and demand hold','Measure cost, capacity and paid hours'),('firm','market',('M035','M036','M038'),'Pass-through and demand response can expand volume or compress margins','Observe prices, orders and competitors'),('firm','labor',('M008','M009','M033'),'Payroll adjustment competes with new tasks and retained capacity','Measure paid hours, roles and vacancies'),('market','labor',('M036','M041','M033'),'Extra demand can offset direct hours reduction','Compare volume and labor intensity'),('firm','supplier',('M043','M044'),'Purchased technology changes input expenditure and supplier dependencies','Measure actual supplier spending and substitution'),('labor','households',('M042','M053'),'Labor income may alter household demand, subject to income distribution','Measure income, transfers and consumption')]
    claims=[initial];edges=[]
    for i,(a,b,ms,condition,test) in enumerate(specs):
        c=core.Claim('vp:claim:'+str(i),1,'MECHANISM_HYPOTHESIS',condition,'Identify conditions and rival effects',s,None,(ev.key,),ms,'Structural conditional path only','Magnitude and timing unknown','Weak demand, retained payroll, quality or integration constraint',test,())
        claims.append(c);edges.append(core.Assertion('vp:edge:'+str(i),1,nodes[a].key,nodes[b].key,'CAUSAL_HYPOTHESIS',c.key,condition,None,'UNKNOWN'))
    g=core.Graph(core.Requirements(),entities=tuple(nodes.values()),evidence=(ev,ae),parameters=tuple(pars),claims=tuple(claims),assertions=tuple(edges))
    base=prospect.Trajectory('vp:base',1,'NO_SHOCK',None,'Compare process pathways',s,(initial.key,),(),(),(),('short','medium','long'),'quarter','No real firm or sector calibration',('quality','cost','paid hours','volume'),'Unknown; no probabilities','Field process and market measures')
    no=replace(base,id='vp:noad',mode='NO_ADOPTION',baseline_ref=base.key,shock_refs=(nodes['technology'].key,),assumption_refs=(pars[1].key,),adoption_parameter_ref=pars[1].key)
    yes=replace(no,id='vp:conditional',mode='CONDITIONAL',intervention_refs=(nodes['process'].key,),assumption_refs=(pars[0].key,),adoption_parameter_ref=pars[0].key)
    def branch(name,idx):
        contexts=[];prior=initial.key
        for i in idx:
            actor={'action':'firm','process':'firm','firm':'firm','market':'market','labor':'labor','supplier':'supplier','households':'households'}[specs[i][1]]
            contexts.append(prospect.Context(nodes[actor].key,(prior,),(pars[0].key,),'UNKNOWN','Hypothesis, no magnitude or identified effect'))
            prior=edges[i].claim_ref
        return prospect.Branch('vp:'+name,1,yes.key,nodes['technology'].key,tuple(edges[i].key for i in idx),tuple(contexts),'MISSING_EVIDENCE','Target context measurements, costs and market evidence required')
    paths=(prospect.Branch('vp:stop',1,no.key,nodes['technology'].key,(),(),'NO_ADOPTION','No adoption in this scenario'),branch('direct',(0,1,2,4)),branch('rebound',(0,1,2,3,5)),branch('supplier-path',(0,1,2,6)),branch('income',(0,1,2,4,7)))
    interactions=(prospect.Interaction('vp:rivals',1,'COMPETING',(paths[1].key,paths[2].key),claims[5].key,'Direct paid-hours adjustment versus induced demand','Compare measured labor intensity and output volume; no summation'),)
    f=tuple((name,(base.key,) if i==0 else (no.key,) if i==1 else (yes.key,) if i in (2,3,4,5,6) else (), 'Structural hypothesis only; not calibrated' if i in (2,3,4,5,6) else 'Reference / no adoption or not instantiated in this tranche') for i,name in enumerate(prospect.families()))
    out=prospect.build(g,(base,no,yes),paths,interactions,f)
    inverse=prospect.inverse(out,nodes['labor'].key,(prospect.Rival(paths[1].key,'Measure paid hours and new tasks'),prospect.Rival(paths[2].key,'Measure volume and labor intensity')))
    return {'graph':g.snapshot(),'prospective':out,'inverse':inverse,'publication':BLOCK}

def build(graph,context_raw,size_raw,nace_raw,vintage='2026-12-01T06:02:00+00:00',pins=None):
    pins=PINS if pins is None else pins
    core.require(set(pins)==set(PINS),'PINS')
    bridge=ContextBridge(graph,context_raw,pins['context'])
    adoption=adoption_build(size_raw,pins['size'],nace_raw,pins['nace'],vintage)
    selected=[r for rows in bridge.by_task.values() for r in rows if r['action_ref']=='octave:action:fix-code-candidate@1']
    core.require(len(selected)==1,'PROCESS_ANCHOR')
    row=selected[0];proc=make_process(row,pins['context']);proof=bridge.detail(row['benchmark_id']);usage=bridge.task(row['task_ref'])
    result={'study':'VERTICAL-001','phase':'G1-G2-PROCESS-PROSPECTIVE-CANDIDATE','publication':BLOCK,'sector_context':adoption,'technology_evidence':proof,'native_task_evidence':usage,'process':proc,'structural':structural(proc,pins['context']),'illustrative_economics':compare(),'separation':{'native_sector_occupation_join':'NOT_ESTABLISHED','sector_rate_to_task_adoption':'FORBIDDEN','benchmark_to_workplace_success':'NOT_ESTABLISHED','scenario_parameters':'ILLUSTRATIVE_NOT_DERIVED_FROM_OBSERVATIONS','economic_impact':None,'qualified_action_count':0},'limits':['France NACE J sector adoption is context only; O*NET US tasks and provider usage are separate populations.','Proposed exclusive-path process, not observed; unknown quality, time, cost, safety, adoption.','Structural paths are hypotheses, not numerical propagation. Existing service-market scenarios are independent illustrative calculations, not a sector forecast.','No scientific admission, publication or source promotion.']}
    result=__import__('json').loads(core.canonical(result));return {'result':result,'sha256':core.digest(core.canonical(result))}
