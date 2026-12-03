"""Private VERTICAL-001 process projection, reusing METH-003 and native TES views.
Proposals only: no workplace execution, sector join, impact or publication.
"""
from dataclasses import asdict
from collections import Counter
from hashlib import sha256
import json
from .l01_context_bridge import ContextBridge, BLOCK, require, pin
from .work_actions import Action, Evidence, Modality, Status
from .work_process import Process, Step, Transition
from .vertical_value_chain import view as chain_view, digest

# Analyst-authored target acceptance requirements, NOT field observations.
# Retain the original benchmark analogy and native task labels separately.
REVIEW = {
    'sort-rigid-products': ('Tri de produits au poste de préparation', 'Geometry, mass, gripping, damage, packaging and exceptions'),
    'sort-by-size': ('Tri de production par taille', 'Part variability, measurement tolerance, lighting, cycle time and safety'),
    'sort-by-appearance': ('Tri selon un attribut visuel', 'Product specification, defect criteria, color tolerance and quality acceptance'),
    'position-for-test': ('Positionnement d’un composant pour essai', 'Fixture geometry, force, preparation, positioning tolerance and test validity'),
    'handle-flexible-cable': ('Manipulation de câble flexible', 'Routing, tension, reach, site access and electrical safety; no live work implied'),
    'modify-code-candidate': ('Modification logicielle', 'Authorized repository, regression tests, hidden requirements, security and change approval'),
    'diagnose-code-candidate': ('Diagnostic initial d’un défaut logiciel', 'Authorized logs, configurations, reproducibility, diagnosis validity and security'),
    'checkpoint-fix-candidate': ('Correction de code de sauvegarde d’état', 'Reproduction, checkpoint integrity, recovery tests, security and regression acceptance'),
    'fix-code-candidate': ('Maintenance corrective logicielle', 'Original V3e process preserved; regression, security and release requirements'),
}
ORIGINAL = 'octave:action:fix-code-candidate@1'
PINS = {'context':'883116ff9bf1ac7cd503bfa2d5557ceb4e9b0d693d790cfd33adcf7877bfde08',
        'prior':'09b9676b2783ec4da7bc14680bcc5c135fb2d3a451d06c611064521c6319b464',
        'tes':'7894f90661e52c24fe9391c2b3c986e5ab8133a82206b71f24f69325a6b0bfcd'}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def decode(raw, expected):
    require(isinstance(raw,bytes) and pin(expected) and sha256(raw).hexdigest()==expected,'PRIVATE_INPUT_PIN')
    value=json.loads(raw)
    require(isinstance(value,dict) and set(value)=={'result','sha256'} and value['sha256']==digest(value['result']),'PRIVATE_BUNDLE_DIGEST')
    require(value['result']['publication']==BLOCK,'PRIVATE_BUNDLE_PUBLICATION')
    return value


def action(row):
    a=row['action']
    require(row['publication']==BLOCK and row['relation']=='RELATED' and row['eligibility']=='NOT_ESTABLISHED' and row['employment_impact'] is None,'PROPOSED_ONLY')
    require(a['status']=='PROPOSED' and a['duration_seconds'] is None and a['duration_evidence'] is None,'ACTION_NOT_MEASURED')
    require(tuple(a['parent_refs'])==(row['task_ref'],) and row['action_ref']==f"{a['id']}@{a['revision']}",'ACTION_SCOPE')
    return Action(a['id'],a['revision'],tuple(a['parent_refs']),a['verb'],a['object'],a['context'],tuple(a['inputs']),tuple(a['outputs']),tuple(a['acceptance']),Modality(a['modality']),tuple(a['constraints']),tuple(Evidence(**e) for e in a['evidence']),Status.PROPOSED)


def propose(row, context_sha):
    """One exclusive-path review candidate. The original L01 action is unchanged."""
    a=action(row);key=a.id.rsplit(':',1)[1]
    require(key in REVIEW and row['action_ref']!=ORIGINAL and pin(context_sha),'PROCESS_REVIEW_SCOPE')
    label,criteria=REVIEW[key]
    physical=a.modality==Modality.PHYSICAL
    require(physical or a.modality==Modality.DIGITAL,'PROCESS_MODALITY')
    ev=Evidence('L01/L02 context projection','Analyst-authored review workflow for '+row['action_ref'],context_sha,'REFERENCE')
    prefix='portfolio-'+key+'-'
    request=(prefix+'work request',);decision=(prefix+'precondition decision',);review=(prefix+'review decision',)
    require(not set(request+decision+review)&set(a.inputs+a.outputs),'PROCESS_RESERVED_INPUT')
    control=('Human responsibility and target-context validation; no operational authorization granted here',criteria)
    if physical:
        control+=('Risk assessment, safe isolation, safeguards, manual fallback and incident response to be reviewed',)
    else:
        control+=('Authorized isolated workspace, access controls, data protection and rollback to be reviewed',)
    def extra(step,verb,ins,outs,accept):
        return Action('octave:action:'+prefix+step,1,(row['task_ref'],),verb,a.object,a.context,ins,outs,accept,a.modality,control,(ev,),Status.PROPOSED)
    intake=extra('intake','Qualify',request,a.inputs+decision,('Human verifies permissions, specification, readiness and missing conditions',criteria))
    deny=extra('deny','Stop',decision,(prefix+'hold before action',),('No attempt with unresolved permissions or safeguards',))
    failed=extra('failure','Contain and escalate',decision,(prefix+'failure record',),('No output presumed available; secure work item and request human remediation',))
    verify=extra('verify','Verify',a.outputs+decision,review,('Human reviews actual target acceptance evidence',criteria))
    release=extra('release','Approve',review,(prefix+'accepted output',),('Accountable human decision; no automatic release',))
    escalate=extra('escalate','Reject or escalate',review,(prefix+'remediation record',),('Do not accept nonconforming or uncertain output',))
    p=Process('octave:process:'+prefix.rstrip('-'),1,'Analyst-authored proposed workflow in '+a.context+'; no observed workplace or French sector mapping','intake',(
        Step('intake',intake,'human','qualification'),Step('deny',deny,'human','hold before attempt'),
        Step('candidate',a,'human or candidate system after qualification','unqualified target system'),
        Step('failed',failed,'human','safe fallback'),Step('verify',verify,'human','target acceptance review'),
        Step('release',release,'human','controlled approval'),Step('escalate',escalate,'human','remediation queue')),
        (Transition('intake','deny','preconditions missing or denied'),Transition('intake','candidate','preconditions confirmed'),
         Transition('candidate','failed','no usable output or safe stop'),Transition('candidate','verify','candidate output available'),
         Transition('verify','release','accepted by accountable human'),Transition('verify','escalate','rejected or uncertain')),
        ('deny','failed','release','escalate'),request)
    # The failure branch uses the precondition record, not hypothetical output.
    return {'definition':asdict(p),'audit':p.audit(),'source_action_ref':row['action_ref'],'native_task_ref':row['task_ref'],'benchmark_id':row['benchmark_id'],'context_sha256':context_sha,'unqualified_fields':row['unqualified_fields'],'scope_transfer':'NOT_ESTABLISHED','publication':BLOCK}


def build(graph, context_raw, prior_raw, tes_raw, pins=None):
    pins=PINS if pins is None else pins
    require(set(pins)==set(PINS),'PORTFOLIO_PINS')
    bridge=ContextBridge(graph,context_raw,pins['context'])
    prior=decode(prior_raw,pins['prior']);tes=decode(tes_raw,pins['tes'])
    existing=prior['result']['process']
    require(existing['source_action_ref']==ORIGINAL and existing['context_sha256']==pins['context'] and existing['scope_transfer']=='NOT_ESTABLISHED' and existing['publication']==BLOCK,'PRIOR_PROCESS_SCOPE')
    require(existing['audit']['observed_process'] is False and existing['audit']['employment_impact'] is None,'PRIOR_PROCESS_STATUS')
    require(tes['result']['occupation_sector_join']=='NOT_ESTABLISHED' and tes['result']['process_sector_join']=='NOT_ESTABLISHED' and tes['result']['economic_impact'] is None,'TES_NO_JOIN')
    rows=sorted((r for rs in bridge.by_task.values() for r in rs),key=lambda r:r['action_ref'])
    require({r['action_ref'] for r in rows}=={'octave:action:'+k+'@1' for k in REVIEW} and len(rows)==len(REVIEW),'PORTFOLIO_ACTION_SET')
    processes=[]
    for r in rows:
        key=r['action']['id'].rsplit(':',1)[1];a=action(r);b=bridge.detail(r['benchmark_id'],limit=100)
        require(b['next_offset'] is None,'BENCHMARK_PAGINATION_REQUIRED')
        if r['action_ref']==ORIGINAL:
            proc=existing
            candidate=next(s['action'] for s in proc['definition']['steps'] if s['id']=='candidate')
            require(canonical(candidate)==canonical(asdict(a)) and proc['native_task_ref']==r['task_ref'] and proc['benchmark_id']==r['benchmark_id'],'PRIOR_ACTION_DRIFT')
        else:proc=propose(r,pins['context'])
        native=bridge.task(r['task_ref']);occ=graph.occupations[r['occupation_code']]
        processes.append({'id':proc['audit']['id'],'label_fr':REVIEW[key][0],'review_requirements':REVIEW[key][1],
            'origin':'PRESERVED_PRIOR_PROCESS' if r['action_ref']==ORIGINAL else 'NEW_PROPOSED_REVIEW_WORKFLOW',
            'modality':a.modality.value,'native_occupation':occ,'native_task':native['task'],'native_usage':native['usage'],
            'action_link':r,'benchmark':b['benchmark'],'benchmark_results':b['results'],'process':proc,
            'field_eligibility':'NOT_ESTABLISHED','workplace_success':None,'economic_impact':None,'publication':BLOCK})
    require(len({x['id'] for x in processes})==len(processes),'DUPLICATE_PROCESS')
    p={'study':'VERTICAL-001','phase':'PRIVATE_PROCESS_PORTFOLIO','publication':BLOCK,'input_pins':dict(pins),
       'processes':processes,'tes_context':{'bundle_sha256':tes['sha256'],'source_sha256':tes['result']['source_sha256'],'codes':tes['result']['codes'],'year':tes['result']['year'],'geography':tes['result']['geography']},
       'audit':{'processes':len(processes),'new_processes':sum(x['origin']=='NEW_PROPOSED_REVIEW_WORKFLOW' for x in processes),'modalities':dict(Counter(x['modality'] for x in processes)),
                'steps':sum(x['process']['audit']['steps'] for x in processes),'transitions':sum(x['process']['audit']['transitions'] for x in processes),
                'native_tasks':len({x['native_task']['id'] for x in processes}),'occupations':len({x['native_occupation']['id'] for x in processes}),
                'unique_benchmarks':len({x['benchmark']['id'] for x in processes}),'observed_processes':0,'qualified_actions':0,'impact_estimates':0},
       'limits':['O*NET US and France A38 are distinct populations. User-selected TES context does not create a crosswalk.',
                 'Analyst-authored candidate review paths, not observed workflows, task equivalence, feasibility, safety assessment or operational permission.',
                 'Benchmark results remain by configuration; provider usage is neither adoption nor labor-time share.',
                 'No durations, probabilities, capacity, complete costs, causal identification or economic propagation. Exclusive paths only.']}
    p=json.loads(canonical(p));return {'result':p,'sha256':digest(p)}


def contextualize(portfolio, tes_raw, process_id, axis, code, origin='ALL'):
    """Independent context selected by a reader, never an inferred sector link."""
    p=portfolio['result'];require(portfolio['sha256']==digest(p) and p['publication']==BLOCK,'PORTFOLIO_PIN')
    tes=decode(tes_raw,p['input_pins']['tes']);require(tes['sha256']==p['tes_context']['bundle_sha256'],'TES_CONTEXT_PIN')
    selected=[x for x in p['processes'] if x['id']==process_id];require(len(selected)==1,'UNKNOWN_PROCESS')
    return {'process':selected[0],'sector_context':chain_view(tes,axis,code,origin),
            'relation':'READER_SELECTED_CONTEXT_ONLY','sector_process_crosswalk':'NOT_ESTABLISHED',
            'sector_rate_transfer':'FORBIDDEN','economic_impact':None,'publication':BLOCK}
