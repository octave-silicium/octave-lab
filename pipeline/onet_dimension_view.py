"""Pinned native O*NET read projection. No task rating imputation or publication.
Documentary paths are generated lazily in both directions from the same native edges.
"""
from collections import defaultdict, OrderedDict
from threading import RLock
from . import onet_dimensions as od
from . import work_graph as wg

FAMILIES={'abilities':'Abilities','essential_skills':'Essential Skills','transferable_skills':'Transferable Skills','work_styles':'Work Styles'}

def page(rows,limit,offset):
    if type(limit)!=int or not 1<=limit<=100 or type(offset)!=int or not 0<=offset<=20000:
        raise ValueError('QUERY')
    return {'total':len(rows),'rows':rows[offset:offset+limit], 'next_offset':offset+limit if offset+limit<len(rows) else None}

class DimensionView:
    @classmethod
    def from_archive(cls,graph,path,sha):
        t,m=od.read_archive(path,sha)
        q=od.audit(t,m)
        return cls(graph,t,m,q,sha)

    def __init__(self,graph,t,m,q,archive_sha):
        if set(t)!=set(od.KEYS) or set(m)!=set(t) or set(q['tables'])!=set(t):raise ValueError('TABLE_SET')
        if any(q['tables'][n]['issues'] or q['tables'][n]['sha256']!=m[n]['sha256'] for n in t):raise ValueError('QUALIFICATION_REQUIRED')
        if any(graph.manifest.get(n,{}).get('sha256')!=m[n]['sha256'] for n in wg.FILES):raise ValueError('GRAPH_SOURCE_MISMATCH')
        self.graph=graph;self.manifest=m;self.archive_sha=archive_sha
        self._reverse_cache=OrderedDict();self._cache_lock=RLock();self._cache_limit=16
        self.by_occ=defaultdict(lambda:defaultdict(list));self.elements={r[od.E]:r['Element Name'] for r in t['content_model_reference']}
        self.scales={r[od.S]:r for r in t['scales_reference']}
        self.categories={}
        for name in ('task_categories','education_categories','training_and_experience_categories','work_context_categories'):
            for i,r in enumerate(t[name],2):self.categories[(name,r.get(od.E),r[od.S],r[od.C])]=(i,r['Category Description'])
        self.tables={n:len(rows) for n,rows in t.items()};self.occ_tables={n for n,rows in t.items() if rows and od.O in rows[0]}
        for n in self.occ_tables:
            for i,r in enumerate(t[n],2):self.by_occ[r[od.O]][n].append((i,r))
        self.hierarchy=defaultdict(list);self.by_gwa=defaultdict(list);self.task_dwa=defaultdict(list);self.dwa_task=defaultdict(list);self.links=defaultdict(list);self.element_links=defaultdict(list)
        for i,r in enumerate(t['gwas_to_iwas_to_dwas'],2):
            d=r['DWA Element ID'];iw=r['IWA Element ID'];g=r['GWA Element ID'];self.hierarchy[d].append((iw,g,i));self.by_gwa[g].append((d,iw,i))
        for i,r in enumerate(t['tasks_to_dwas'],2):
            task='onet:31.0:task:'+r[od.O]+':'+r[od.T];d=r['DWA Element ID']
            if task not in graph.nodes or 'onet:31.0:dwa:'+d not in graph.nodes:raise ValueError('GRAPH_ID_MISMATCH')
            self.task_dwa[task].append((d,i));self.dwa_task[d].append((task,i))
        for family,prefix in FAMILIES.items():
            name=family+'_to_work_activities'
            for i,r in enumerate(t[name],2):
                g=r['Work Activities Element ID'];e=r[prefix+' Element ID'];self.links[g].append((family,e,i));self.element_links[family,e].append((g,i))

    def base(self):
        return {'source':'onet','version':'31.0','geography':'US','language':'en','archive_sha256':self.archive_sha,'attribution':wg.ATTRIBUTION,'license':wg.LICENSE,'publication':'BLOCK_PUBLICATION','automation_score':None,'task_time_weights':None,'target_calibration':False}
    def locator(self,n,i):return {'member':n+'.csv','row':i,'sha256':self.manifest[n]['sha256']}
    def project(self,n,i,r):
        out={'source':self.locator(n,i),'role':od.ROLES[n]}
        if n not in od.MEASURES:
            out['native']=dict(r);return out
        status=od.status(r);visible=status=='DESCRIPTIVE_ONLY'
        scale=self.scales[r[od.S]];cat=r.get(od.C) or None
        out.update({'scope':'TASK' if n=='task_ratings' else 'OCCUPATION','element':r.get(od.E),'element_label':r.get('Element Name'),'task_id':r.get(od.T),'scale':r[od.S],'scale_name':scale['Scale Name'],'scale_min':scale['Minimum'],'scale_max':scale['Maximum'],'category':cat,'status':status,'value':r['Data Value'] if visible else None,'updated':r.get('Date'),'observation_date':None,'domain_source':r.get('Domain Source'),'recommend_suppress':r.get('Recommend Suppress'),'not_relevant':r.get('Not Relevant')})
        for field in ('N','Standard Error','Lower CI Bound','Upper CI Bound'):
            out[field]=r.get(field) if visible and od.decimal(r.get(field)) is not None else None
        if cat:
            cname='task_categories' if n=='task_ratings' else n+'_categories'
            ci,label=self.categories[(cname,r.get(od.E),r[od.S],cat)];out['category_label']=label;out['category_source']=self.locator(cname,ci)
        return out
    def occupation(self,code,table=None,limit=50,offset=0):
        if code not in self.graph.occupations:raise ValueError('UNKNOWN_OCCUPATION')
        available=self.by_occ.get(code,{})
        if table is None:rows=[{'table':n,'role':od.ROLES[n],'count':len(available.get(n,[])),'coverage':'PRESENT' if available.get(n) else 'NOT_IN_SOURCE_FOR_OCCUPATION'} for n in sorted(self.occ_tables)]
        elif table not in self.occ_tables:raise ValueError('DIMENSION_TABLE')
        else:
            raw=available.get(table,[]);p=page(raw,limit,offset)
            p['rows']=[self.project(table,i,r) for i,r in p['rows']]
            return {**self.base(),'id':code,'table':table,'view':'dimensions',**p}
        return {**self.base(),'id':code,'view':'dimensions',**page(rows,limit,offset)}
    def path(self,d,iw,g,tr,hr,family,lr):
        return {'dwa':d,'iwa':iw,'gwa':g,'proof':[self.locator('tasks_to_dwas',tr),self.locator('gwas_to_iwas_to_dwas',hr),self.locator(family+'_to_work_activities',lr)]}
    def task(self,uid,table=None,limit=50,offset=0):
        if uid not in self.graph.nodes or self.graph.nodes[uid]['kind']!='task':raise ValueError('UNKNOWN_TASK')
        if table is not None and table not in FAMILIES:raise ValueError('DIMENSION_FAMILY')
        groups=defaultdict(list)
        for d,tr in self.task_dwa.get(uid,[]):
            for iw,g,hr in self.hierarchy[d]:
                for f,e,lr in self.links[g]:
                    if table is None or f==table:groups[f,e].append(self.path(d,iw,g,tr,hr,f,lr))
        rows=[{'table':f,'element':e,'label':self.elements[e],'paths':p,'relation':'DOCUMENTARY_PATH_ONLY','task_requirement_value':None} for (f,e),p in sorted(groups.items())]
        return {**self.base(),'id':uid,'view':'task-dimensions',**page(rows,limit,offset)}
    def reverse(self,element,table,limit=50,offset=0):
        if table not in FAMILIES or element not in self.elements:raise ValueError('DIMENSION_ELEMENT')
        # Cache compact path tuples, not mutable response dictionaries.
        page((),limit,offset)
        key=(table,element)
        with self._cache_lock:
            if key not in self._reverse_cache:
                groups=defaultdict(list)
                for g,lr in self.element_links.get(key,[]):
                    for d,iw,hr in self.by_gwa[g]:
                        for uid,tr in self.dwa_task[d]:groups[uid].append((d,iw,g,tr,hr,lr))
                self._reverse_cache[key]=(tuple(sorted(groups)),groups)
                if len(self._reverse_cache)>self._cache_limit:self._reverse_cache.popitem(last=False)
            self._reverse_cache.move_to_end(key)
            ids,groups=self._reverse_cache[key]
        p=page(ids,limit,offset)
        p['rows']=[{'id':uid,'label':self.graph.nodes[uid]['label'],'paths':[self.path(d,iw,g,tr,hr,table,lr) for d,iw,g,tr,hr,lr in groups[uid]],'relation':'DOCUMENTARY_PATH_ONLY','task_requirement_value':None} for uid in p['rows']]
        return {**self.base(),'id':element,'table':table,'view':'task-dimensions',**p}
    def dispatch(self,path,q):
        if not {'source','id','view'}<=set(q)<= {'source','id','view','table','limit','offset','lang'} or q['source']!='onet' or q.get('lang','en') not in ('en','fr'):raise ValueError('DIMENSION_QUERY')
        args={k:int(q[k]) for k in ('limit','offset') if k in q}
        if 'table' in q:args['table']=q['table']
        if path=='/api/work/profile' and q['view']=='dimensions':return self.occupation(q['id'],**args)
        if path=='/api/work/profile' and q['view']=='task-dimensions':return self.task(q['id'],**args)
        if path=='/api/work/reverse' and q['view']=='task-dimensions' and 'table' in q:return self.reverse(q['id'],**args)
        raise ValueError('DIMENSION_QUERY')
