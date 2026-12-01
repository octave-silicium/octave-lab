"""Private L01/L02 context projection for the existing G2 WorkExplorer.
Exact native usage links, controlled benchmark observations, explicitly proposed action
relations. No automatic transfer of reliability, time, cost, or employment effects.
"""
from collections import defaultdict, Counter
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from datetime import date
import hashlib, json, re
from pathlib import Path
from .work_actions import Action, Evidence, Crosswalk, Modality, Status
from .work_query import bounded, norm

SHA=re.compile(r'[0-9a-f]{64}')
UNKNOWN_FIELDS=('target_context_validation','target_quality','target_reliability','human_intervention','productive_time','full_cost','safety_and_permissions','field_adoption')
BLOCK='BLOCK_PUBLICATION'
def require(ok, reason):
    if not ok: raise ValueError(reason)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def words(x):return isinstance(x,str) and bool(x.strip())
def pin(x):return isinstance(x,str) and SHA.fullmatch(x) is not None

def fraction(v):
    try:d=Decimal(str(v))
    except (InvalidOperation,ValueError):raise ValueError('METRIC') from None
    require(d.is_finite() and 0<=d<=100,'METRIC');return str(d)

def source_evidence(source,locator,sha):return Evidence(source,locator,sha,'REFERENCE')

class ContextBridge:
    @classmethod
    def from_manifest(cls,graph,spec):
        require(isinstance(spec,dict) and set(spec)=={'path','sha256'} and words(spec['path']) and pin(spec['sha256']),'CONTEXT_MANIFEST')
        path=Path(spec['path']).expanduser().resolve();root=Path(__file__).resolve().parents[1]
        require(path!=root and root not in path.parents,'CONTEXT_PRIVATE_PATH')
        return cls(graph,path.read_bytes(),spec['sha256'])
    def __init__(self,graph,raw,expected_sha):
        require(pin(expected_sha) and digest(raw)==expected_sha,'CONTEXT_PIN')
        require(graph is not None,'CONTEXT_REQUIRES_ONET')
        p=json.loads(raw);require(p['schema']=='L01-L02-private-context-v1' and p['publication']==BLOCK,'CONTEXT_SCHEMA')
        require(p['onet_task_sha256']==graph.manifest.get('task_statements',{}).get('sha256'),'CONTEXT_ONET_PIN')
        self.graph=graph;self.sha=expected_sha;self.sources=p['source_pins'];self.bench={};self.by_task=defaultdict(list);self.by_bench=defaultdict(list);self.usage=defaultdict(list)
        require(all(words(k) and pin(v) for k,v in self.sources.items()),'CONTEXT_SOURCE_PINS')
        for b in p['benchmarks']:
            require(words(b['id']) and b['id'] not in self.bench and words(b['label']) and words(b['protocol']) and words(b['context']) and words(b['locator']) and words(b['vintage']),'BENCH_ID')
            require(b['source'] in self.sources and b['source_sha256']==self.sources[b['source']],'BENCH_PIN')
            require(b['modality'] in ('DIGITAL','PHYSICAL') and b['evidence_type']=='OBSERVED_CONTROLLED_BENCHMARK' and b['publication']==BLOCK,'BENCH_TYPE')
            require(isinstance(b['results'],list) and b['results'],'BENCH_RESULTS')
            ids=set()
            for r in b['results']:
                require(words(r['system']) and words(r['configuration']) and words(r['result_definition']) and words(r['locator']),'SYSTEM_CONTEXT')
                k=(r['system'],r['configuration']);require(k not in ids,'DUPLICATE_CONFIGURATION');ids.add(k)
                n=r['attempts'];s=r['successes'];f=r['failures'];u=r['unscored'];e=r['fatal_error_present']
                require(all(type(x) is int and x>=0 for x in (n,s,f,u)) and n>0 and s+f+u==n,'COUNTS')
                require(e is None or type(e) is int and 0<=e<=n,'ERROR_COUNT')
            self.bench[b['id']]=b
        actions=set()
        for m in p['proposals']:
            b=self.bench[m['benchmark_id']];n=self._task(m['task_ref']);require(n['label']==m['native_task_label'],'TASK_TEXT_DRIFT')
            require(m['relation']=='RELATED' and words(m['rationale']) and words(m['transfer_gap']),'MAPPING_RELATION')
            source=source_evidence(b['source'],b['locator'],b['source_sha256'])
            native=source_evidence('O*NET 31.0 task_statements',f"CSV row {n['source_row']}",p['onet_task_sha256'])
            a=Action(m['id'],m['revision'],(m['task_ref'],),m['verb'],m['object'],m['context'],tuple(m['inputs']),tuple(m['outputs']),tuple(m['acceptance']),Modality(b['modality']),tuple(m['constraints']),(source,native),Status.PROPOSED)
            ar=f'{a.id}@{a.revision}';require(ar not in actions,'DUPLICATE_ACTION');actions.add(ar)
            cw=Crosswalk(ar,m['task_ref'],'RELATED',native,status='PROPOSED')
            # The action is a proposed sub-action in a job context. The benchmark is related evidence, not a validation.
            row={'action_ref':ar,'action':asdict(a),'crosswalk':asdict(cw),'benchmark_id':b['id'],'benchmark_label':b['label'],'task_ref':m['task_ref'],'native_task_label':n['label'],'occupation_code':n['native_id'].split(':')[0],'relation':'RELATED','rationale':m['rationale'],'transfer_gap':m['transfer_gap'],'eligibility':'NOT_ESTABLISHED','unqualified_fields':list(UNKNOWN_FIELDS),'employment_impact':None,'publication':BLOCK}
            self.by_task[m['task_ref']].append(row);self.by_bench[b['id']].append(row)
        seen=set()
        for r in p['usage']:
            n=self._task(r['task_ref']);require(n['label']==r['native_task_label'],'USAGE_TASK_DRIFT')
            require(r['source'] in self.sources and r['source_sha256']==self.sources[r['source']],'USAGE_SOURCE_PIN')
            require(r['geo'] in ('GLOBAL','FRA') and r['channel'] in ('CLAUDE_AI_CHAT_COWORK','ANTHROPIC_1P_API_EXCLUDING_CLAUDE_CODE') and (r['geo']!='FRA' or r['channel']=='CLAUDE_AI_CHAT_COWORK'),'USAGE_SCOPE')
            require(r['metric_id']=='pct' and r['link_status']=='NATIVE_ID_AND_TEXT' and r['evidence_type']=='OBSERVED_PROVIDER_USAGE','USAGE_TYPE')
            require(date.fromisoformat(r['period_start']).isoformat()==r['period_start'] and date.fromisoformat(r['period_end_exclusive']).isoformat()==r['period_end_exclusive'] and r['period_start']<r['period_end_exclusive'] and words(r['source_locator']),'USAGE_PERIOD')
            k=(r['task_ref'],r['source'],r['channel'],r['geo'],r['period_start'],r['metric_id']);require(k not in seen,'DUPLICATE_USAGE');seen.add(k)
            self.usage[r['task_ref']].append({**r,'value':fraction(r['value']),'capability_eligibility':'NOT_ESTABLISHED','population':'PROVIDER_SAMPLE_ONLY','publication':BLOCK})
    def _task(self,ref):
        n=self.graph.nodes.get(ref);require(n is not None and n['kind']=='task','UNKNOWN_NATIVE_TASK');return n
    def task(self,ref):
        n=self._task(ref);return {'task':n,'usage':sorted(self.usage.get(ref,[]),key=lambda r:(r['channel'],r['geo'],r['period_start'])),'proposed_actions':self.by_task.get(ref,[]),'benchmark_eligibility':'NOT_ESTABLISHED','impact_estimates':[],'scope':'O*NET US native task; provider geography is usage geography, not occupation equivalence.','publication':BLOCK}
    def discover(self,q='',limit=40,offset=0):
        bounded(q,limit,offset);terms=norm(q).split();rows=[]
        for b in self.bench.values():
            search=' '.join((b['id'],b['label'],b['modality'],b['protocol'],' '.join(r['system']+' '+r['configuration'] for r in b['results'])))
            if all(t in norm(search) for t in terms):rows.append({'id':b['id'],'label':b['label'],'modality':b['modality'],'configurations':len(b['results']),'proposed_links':len(self.by_bench.get(b['id'],[]))})
        rows.sort(key=lambda r:r['id']);return {'total':len(rows),'rows':rows[offset:offset+limit],'next_offset':offset+limit if offset+limit<len(rows) else None,'publication':BLOCK}
    def detail(self,id,limit=40,offset=0):
        bounded('',limit,offset);require(id in self.bench,'UNKNOWN_BENCHMARK');b=self.bench[id];rs=b['results']
        return {'benchmark':{k:v for k,v in b.items() if k!='results'},'results':rs[offset:offset+limit],'total':len(rs),'next_offset':offset+limit if offset+limit<len(rs) else None,'proposed_actions':self.by_bench.get(id,[]),'eligibility':'NOT_ESTABLISHED','impact_estimates':[],'publication':BLOCK}
    def audit(self):
        tasks=set(self.usage);bench=set(self.by_task);occ=lambda x:{self._task(t)['native_id'].split(':')[0] for t in x}
        return {'benchmarks':len(self.bench),'configurations':sum(len(x['results']) for x in self.bench.values()),'proposed_actions':sum(len(x) for x in self.by_task.values()),'proposed_native_tasks':len(bench),'proposed_occupations':len(occ(bench)),'usage_task_refs':len(tasks),'usage_occupations':len(occ(tasks)),'usage_rows':sum(len(x) for x in self.usage.values()),'usage_by_scope':dict(Counter(r['channel']+':'+r['geo'] for x in self.usage.values() for r in x)),'eligible_actions':0,'impact_estimates':0,'publication':BLOCK}
    def dispatch(self,path,q):
        if path=='/api/work/technology' and set(q)<={'q','limit','offset'}:return self.discover(q.get('q',''),int(q.get('limit','40')),int(q.get('offset','0')))
        if path=='/api/work/technology-task' and set(q)=={'id'}:return self.task(q['id'])
        if path=='/api/work/technology-evidence' and {'id'}<=set(q)<={'id','limit','offset'}:return self.detail(q['id'],int(q.get('limit','40')),int(q.get('offset','0')))
        raise ValueError('TECHNOLOGY_ROUTE')
