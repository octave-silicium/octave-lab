"""O*NET 31.0 native dimension audit and bounded offline occupation projection.
Not a new graph, a task-level requirement model, or a French exposure measure.
"""
import csv, io, zipfile, hashlib, re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation

O='O*NET-SOC Code'; E='Element ID'; S='Scale ID'; C='Category'; T='Task ID'
# Explicit review keys; these are candidate keys for this pinned release, not universal publisher PK claims.
MEASURES=('abilities','essential_skills','transferable_skills','knowledge','work_activities','work_context','education','training_and_experience','task_ratings','career_interest_types','specific_interest_areas','work_styles')
KEYS={n:(O,E,S)+( (C,) if n in ('work_context','education','training_and_experience') else ()) for n in MEASURES if n!='task_ratings'}
KEYS['task_ratings']=(O,T,S,C)
KEYS.update({'occupation_data':(O,), 'task_statements':(O,T), 'tasks_to_dwas':(O,T,'DWA Element ID'), 'gwas_to_iwas':('GWA Element ID','IWA Element ID'), 'gwas_to_iwas_to_dwas':('GWA Element ID','IWA Element ID','DWA Element ID'), 'content_model_reference':(E,), 'scales_reference':(S,), 'job_zone_reference':('Job Zone',), 'job_zones':(O,), 'related_occupations':(O,'Related O*NET-SOC Code'), 'job_titles':(O,'Job Title'), 'sample_of_reported_titles':(O,'Reported Job Title'), 'software_skills':(O,'Workplace Example',E), 'occupation_level_metadata':(O,'Item','Response','Date'), 'emerging_tasks':(O,'Task',C,'Original Task ID'), 'level_scale_anchors':(E,S,'Anchor Value'), 'survey_booklet_locations':(E,S,'Survey Item Number'), 'task_categories':(S,C), 'career_interest_type_keywords':(E,'Keyword','Keyword Type'), 'interests_illustrative_activities':(E,'Interest Type','Activity'), 'interests_illustrative_occupations':(E,'Interest Type',O), 'specific_interest_areas_to_career_interest_types':('Specific Interest Areas Element ID','Career Interest Types Element ID')})
for n in ('education','training_and_experience','work_context'):KEYS[n+'_categories']=(E,S,C)
for n,p in [('abilities','Abilities'),('essential_skills','Essential Skills'),('transferable_skills','Transferable Skills'),('work_styles','Work Styles')]:
    for suffix,q in [('work_activities','Work Activities'),('work_context','Work Context')]:KEYS[n+'_to_'+suffix]=(p+' Element ID',q+' Element ID')
# Proposed functional use; no source admission by this mapping.
ROLES={n:'OCCUPATION_NATIVE_MEASUREMENT' for n in MEASURES};ROLES['task_ratings']='TASK_NATIVE_MEASUREMENT'
ROLES.update({n:'NATIVE_GRAPH_RELATION' for n in ('tasks_to_dwas','gwas_to_iwas','gwas_to_iwas_to_dwas','related_occupations','specific_interest_areas_to_career_interest_types')})
ROLES.update({n:'NATIVE_SEMANTIC_RELATION' for n in KEYS if '_to_work_' in n})
ROLES.update({n:'REFERENCE' for n in ('content_model_reference','scales_reference','job_zone_reference','level_scale_anchors','survey_booklet_locations','task_categories','education_categories','training_and_experience_categories','work_context_categories','career_interest_type_keywords','interests_illustrative_activities','interests_illustrative_occupations')})
ROLES.update({'occupation_data':'NATIVE_IDENTITY','task_statements':'NATIVE_IDENTITY','job_titles':'SEARCH_ALIAS','sample_of_reported_titles':'SEARCH_ALIAS','software_skills':'TOOL_RELATION','job_zones':'PREPARATION_CLASS','occupation_level_metadata':'COLLECTION_METADATA','emerging_tasks':'REVISION_SIGNAL'})
assert set(KEYS)==set(ROLES) and len(KEYS)==45

def digest(b):return hashlib.sha256(b).hexdigest()
def read_archive(path, expected_sha):
    with open(path,'rb') as f:raw=f.read()
    if digest(raw)!=expected_sha:raise ValueError('ARCHIVE_PIN')
    tables={};manifest={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist();prefix='db_31_0_csv/'
        if len(set(names))!=len(names) or z.testzip() is not None:raise ValueError('ARCHIVE_INTEGRITY')
        if not z.read(prefix+'Read Me.txt').decode('utf-8-sig').startswith('O*NET 31.0 Database'):raise ValueError('VERSION')
        actual={n[len(prefix):-4] for n in names if n.startswith(prefix) and n.endswith('.csv')}
        if actual!=set(KEYS):raise ValueError('TABLE_SET')
        for n in sorted(actual):
            b=z.read(prefix+n+'.csv');reader=csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''))
            fields=reader.fieldnames or []
            if len(fields)!=len(set(fields)) or not set(KEYS[n])<=set(fields):raise ValueError('SCHEMA:'+n)
            rows=list(reader)
            if any(None in r or None in r.values() for r in rows):raise ValueError('WIDTH:'+n)
            tables[n]=rows;manifest[n]={'sha256':digest(b),'bytes':len(b),'rows':len(rows),'fields':fields}
    return tables,manifest

def decimal(s):
    if s is None or s.strip().lower() in ('','n/a','na','null'):return None
    x=Decimal(s)
    if not x.is_finite():raise ValueError('NONFINITE')
    return x

def status(r,invalid=False):
    if invalid:return 'REVIEW_REQUIRED'
    if r.get('Not Relevant')=='Y':return 'NOT_RELEVANT'
    if r.get('Recommend Suppress')=='Y':return 'WITHHELD_LOW_PRECISION'
    if decimal(r.get('Data Value')) is None:return 'MISSING'
    if 'Recommend Suppress' in r and r['Recommend Suppress']!='N':return 'REVIEW_REQUIRED_FLAG_ABSENT'
    if 'Recommend Suppress' not in r:return 'SOURCE_RATING_NO_PRECISION_FLAG'
    return 'DESCRIPTIVE_ONLY'

def audit(tables,manifest):
    occ={r[O]:r['Title'] for r in tables['occupation_data']}; elements={r[E]:r['Element Name'] for r in tables['content_model_reference']}
    tasks={(r[O],r[T]):r['Task'] for r in tables['task_statements']}; scales={r[S]:r for r in tables['scales_reference']}
    zones={r['Job Zone'] for r in tables['job_zone_reference']}; catsets={n:{tuple(r[k] for k in KEYS[n]) for r in tables[n]} for n in ('task_categories','education_categories','training_and_experience_categories','work_context_categories')}
    catindex={}
    for n,vals in catsets.items():
        index=defaultdict(set)
        for v in vals:index[v[:-1]].add(v[-1])
        catindex[n]=index
    out={};profiles=defaultdict(set)
    for n,rows in tables.items():
        key=KEYS[n]; seen=set(); issues=Counter(); flags=Counter(); src=Counter(); dates=Counter(); sc=Counter(); missing=Counter(); groups=defaultdict(list); codes=set()
        for r in rows:
            k=tuple(r[c] for c in key)
            if k in seen:issues['DUPLICATE_CANDIDATE_KEY']+=1
            seen.add(k)
            for col,v in r.items():
                if v=='':missing[col]+=1
                if col==O or col=='Related O*NET-SOC Code':
                    if v not in occ:issues['UNKNOWN_OCCUPATION:'+col]+=1
                    else:
                        lab='Title' if col==O else 'Related Title'
                        if lab in r and r[lab]!=occ[v]:issues['OCCUPATION_LABEL_MISMATCH:'+col]+=1
                if (col==E or col.endswith(' Element ID')) and v:
                    if v not in elements:issues['UNKNOWN_ELEMENT:'+col]+=1
                    else:
                        lab=col[:-2]+'Name'
                        if lab in r and r[lab]!=elements[v]:issues['ELEMENT_LABEL_MISMATCH:'+col]+=1
            if O in r:codes.add(r[O]);profiles[r[O]].add(n)
            if T in r and n!='task_statements':
                q=(r[O],r[T])
                if q not in tasks:issues['UNKNOWN_TASK']+=1
                elif r.get('Task')!=tasks[q]:issues['TASK_LABEL_MISMATCH']+=1
            if r.get('Original Task ID'):
                q=(r[O],r['Original Task ID'])
                if q not in tasks:issues['UNKNOWN_ORIGINAL_TASK']+=1
                elif r.get('Original Task')!=tasks[q]:issues['ORIGINAL_TASK_LABEL_MISMATCH']+=1
            if 'Job Zone' in r and r['Job Zone'] not in zones:issues['UNKNOWN_ZONE']+=1
            if 'Date' in r:dates[r['Date']]+=1
            if 'Domain Source' in r:src[r['Domain Source']]+=1
            if S in r:
                sc[r[S]]+=1
                if r[S] not in scales:issues['UNKNOWN_SCALE']+=1
                elif r.get('Scale Name')!=scales[r[S]]['Scale Name']:issues['SCALE_LABEL_MISMATCH']+=1
            if n not in MEASURES:continue
            invalid=False
            for flag in ('Recommend Suppress','Not Relevant'):
                if flag in r and r[flag] not in ('','Y','N'):
                    issues['UNKNOWN_FLAG:'+flag]+=1;invalid=True
            try:
                v=decimal(r.get('Data Value'));sample=decimal(r.get('N'));se=decimal(r.get('Standard Error'));lo=decimal(r.get('Lower CI Bound'));hi=decimal(r.get('Upper CI Bound'))
                if v is not None and r[S] in scales and not decimal(scales[r[S]]['Minimum'])<=v<=decimal(scales[r[S]]['Maximum']):issues['OUTSIDE_NATIVE_SCALE']+=1;invalid=True
                if sample is not None and (sample<0 or sample!=sample.to_integral_value()):issues['BAD_N']+=1;invalid=True
                if se is not None and se<0 or lo is not None and hi is not None and lo>hi:issues['BAD_UNCERTAINTY']+=1;invalid=True
                if r.get(C):
                    cn='task_categories' if n=='task_ratings' else n+'_categories'
                    if cn not in catsets or tuple(r[k] for k in KEYS[cn]) not in catsets[cn]:issues['UNKNOWN_CATEGORY']+=1;invalid=True
                    groups[tuple(r[k] for k in key if k!=C)].append((r[C],v,status(r,invalid)))
                flags[status(r,invalid)]+=1
            except (InvalidOperation,ValueError):issues['INVALID_NUMERIC']+=1;flags['REVIEW_REQUIRED']+=1
        dist=Counter()
        for k,vals in groups.items():
            cn='task_categories' if n=='task_ratings' else n+'_categories'
            base=dict(zip((c for c in key if c!=C),k))
            expected=catindex[cn].get(tuple(base[c] for c in KEYS[cn][:-1]),set())
            if {c for c,v,f in vals}!=expected or len(vals)!=len(expected):dist['CATEGORY_SET_INCOMPLETE_OR_DUPLICATED']+=1
            # Diagnostic of reported category percentages, not renormalization or a time share.
            if any(v is None for c,v,f in vals):dist['MISSING_VALUE']+=1;continue
            dist['SUM_WITHIN_0_1_PP' if abs(sum(v for c,v,f in vals)-100)<=Decimal('.1') else 'SUM_OUTSIDE_0_1_PP']+=1
            if any(f!='DESCRIPTIVE_ONLY' for c,v,f in vals):dist['NOT_ALL_VISIBLE']+=1
        out[n]={**manifest[n],'candidate_key':key,'role':ROLES[n],'unique_keys':len(seen),'issues':dict(issues),'occupation_count':len(codes),'blank_fields':dict(missing),'scale_counts':dict(sc),'domain_sources':dict(src),'update_dates':dict(dates),'rating_status':dict(flags),'distribution_diagnostics':dict(dist)}
    return {'version':'31.0','geography':'US','table_count':len(out),'rows':sum(v['rows'] for v in out.values()),'tables':out,'occupation_table_coverage':dict(Counter(len(v) for v in profiles.values())),'target_calibration':False,'publication':'BLOCK_PUBLICATION'}

def occupation_profile(tables,manifest,code,qualification):
    """Private native projection: keep rows and row locators; no task-level imputation."""
    if set(qualification['tables'])!=set(manifest) or any(v['issues'] or v['sha256']!=manifest[n]['sha256'] for n,v in qualification['tables'].items()):raise ValueError('QUALIFICATION_REQUIRED')
    if code not in {r[O] for r in tables['occupation_data']}:raise ValueError('UNKNOWN_OCCUPATION')
    result={}
    for n,rows in tables.items():
        selected=[]
        for i,r in enumerate(rows,2):
            if r.get(O)!=code:continue
            x={'row':i,'raw':dict(r)}
            if n in MEASURES:
                x['rating_status']=status(r)
            selected.append(x)
        if selected:result[n]={'sha256':manifest[n]['sha256'],'role':ROLES[n],'records':selected}
    return {'occupation':'onet:31.0:occupation:'+code,'geography':'US','scope':'NATIVE_PRIVATE_REVIEW_ONLY','tables':result,'task_time_weights':None,'automation_score':None,'publication':'BLOCK_PUBLICATION'}
