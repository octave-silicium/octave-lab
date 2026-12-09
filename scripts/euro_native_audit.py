"""Pinned native ROME and ESCO structural audit; no inferred equivalence or weights."""
import csv, io, zipfile, hashlib, json, re, sys
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal
from graphlib import TopologicalSorter, CycleError
PINS={'rome':'ae63cf9155c59710175ed214b9ad4310e5d52c88582eb9a8c90e8505cacf7fcb','fr':'84fe49774fad90bdfd27d080440ffb1fdef1fbd62939f6436d2fc21f4d58d4e8','en':'f9761b0b52be1828b38a3e5e0ae59a93a7b0ce358bc800f52f57a8b002adeb3e','delta':'d6fae397cb49ef6f21665369100e162e567c1c7339095733808fac009dd829c9'}
# Delta pin is observed in this run, not independently authenticated historical pin.
def sha(b):return hashlib.sha256(b).hexdigest()
def load(path,kind):
 b=Path(path).read_bytes()
 if sha(b)!=PINS[kind]:raise ValueError('ARCHIVE_PIN')
 tables={}; manifest={};csv.field_size_limit(2_000_000)
 with zipfile.ZipFile(io.BytesIO(b)) as z:
  infos=[i for i in z.infolist() if not i.is_dir()]
  if len(infos)>100 or sum(i.file_size for i in infos)>250_000_000 or len(set(i.filename for i in infos))!=len(infos) or z.testzip() is not None:raise ValueError('ZIP')
  for i in infos:
   raw=z.read(i);name=i.filename
   m={'sha256':sha(raw),'bytes':len(raw)};manifest[name]=m
   if not name.endswith('.csv'):
    if kind=='rome' and name=='version.txt':m['declared_header']=raw.decode('utf-8-sig').splitlines()[:7]
    continue
   try:s=raw.decode('utf-8-sig');enc='utf-8-sig'
   except UnicodeDecodeError:
    if kind!='rome':raise
    s=raw.decode('cp1252');enc='cp1252'
   strict_error=None; strict_line=None
   strict_reader=csv.reader(io.StringIO(s,newline=''),strict=True)
   try:
    for _ in strict_reader:pass
   except csv.Error as exc:
    if kind!='rome' or name!='unix_arborescence_thematique_v462_utf8.csv':raise
    strict_error=str(exc); strict_line=strict_reader.line_num
   rr=csv.reader(io.StringIO(s,newline=''),strict=strict_error is None);h=next(rr)
   if len(h)!=len(set(h)):raise ValueError('HEADER')
   rows=[];width=Counter();maxfield=0;blank_records=0
   for row in rr:
    if not row:
     blank_records+=1;continue
    width[len(row)]+=1;maxfield=max(maxfield,max(map(len,row),default=0))
    if len(row)!=len(h):
     # Only omit trailing hierarchy code columns; no silent padding with empty strings.
     if not (kind in ('fr','en') and name.startswith('skillsHierarchy_') and 11<=len(row)<14 and len(h)==14):raise ValueError('ROW_WIDTH:'+name)
    rows.append(dict(zip(h,row)))
   if kind=='rome':key=re.fullmatch(r'unix_(.+)_v462_utf8.csv',name)[1]
   elif kind in ('fr','en'):key=name.removesuffix('_'+kind+'.csv')
   else:key=name
   tables[key]=rows;m.update(rows=len(rows),columns=h,widths=dict(width),encoding=enc,max_field=maxfield,role=role(kind,key),strict_csv_error=strict_error,strict_error_physical_line=strict_line,blank_records=blank_records)
 return tables,{'sha256':sha(b),'bytes':len(b),'members':manifest}
def role(kind,k):
 if kind=='delta':return 'VERSION_CHANGE_LOG'
 if kind in ('fr','en'):
  if k in ('occupations','skills','ISCOGroups','skillGroups'):return 'NATIVE_IDENTITY_AND_DESCRIPTION'
  if k in ('broaderRelationsOccPillar','broaderRelationsSkillPillar','occupationSkillRelations','skillSkillRelations'):return 'NATIVE_TYPED_RELATION'
  if k.endswith('Collection'):return 'THEMATIC_MEMBERSHIP'
  if k=='greenShareOcc':return 'DERIVED_GREEN_SKILL_SHARE_NOT_TIME_SHARE'
  return 'REFERENCE_OR_HIERARCHY_VIEW'
 if k.startswith('arborescence_'):return 'NATIVE_RELATION_OR_HIERARCHY'
 if k in ('referentiel_code_rome','referentiel_competence','referentiel_savoir','referentiel_contexte_travail','item'):return 'NATIVE_IDENTITY'
 if k=='referentiel_appellation':return 'TITLE_AND_NATIVE_FLAGS'
 if k in ('coherence_item','liens_rome_referentiels'):return 'NATIVE_TYPED_RELATION'
 if k=='rubrique_mobilite':return 'DIRECTED_RANKED_MOBILITY_NOT_TRANSITION_PROBABILITY'
 if k=='texte':return 'NATIVE_DESCRIPTION'
 if k.endswith('riasec'):return 'INTEREST_CLASSIFICATION_NOT_CAPABILITY'
 if k=='type_referentiel':return 'EMPTY_NATIVE_REFERENCE_RETAINED'
 return 'REFERENCE_OR_CLASSIFICATION'
def key(rows,*cols):return Counter(tuple(r[c] for c in cols) for r in rows)
def endpoints(rows,col,ids):return sum(r[col] not in ids for r in rows)
def pair_stats(pairs):
 p=set(pairs); return {'rows':len(pairs),'distinct':len(p),'duplicates':len(pairs)-len(p),'self_links':sum(a==b for a,b in p),'reciprocal_directed_links':sum((b,a) in p for a,b in p)}
def esco(t):
 out={};ids={n:{r['conceptUri'] for r in t[n]} for n in ('occupations','skills','ISCOGroups','skillGroups')};allids=set.union(*ids.values())
 for n,s in ids.items():
  g=defaultdict(list)
  for r in t[n]:g[r['conceptUri']].append(r)
  out[n]={'rows':len(t[n]),'unique_uris':len(s),'repeated_uri_rows':len(t[n])-len(s),'repeated_uris':sum(len(v)>1 for v in g.values()),'identical_full_duplicate_rows':len(t[n])-len({tuple(r.items()) for r in t[n]}),'repeated_uri_distinct_nondate_fields':sum(len({tuple((k,v) for k,v in r.items() if k!='modifiedDate') for r in group})>1 for group in g.values())}
 for n,c,a,b,A,B in [('occupationSkillRelations','relationType','occupationUri','skillUri',ids['occupations'],ids['skills']),('skillSkillRelations','relationType','originalSkillUri','relatedSkillUri',ids['skills'],ids['skills']),('broaderRelationsOccPillar','broaderType','conceptUri','broaderUri',ids['occupations']|ids['ISCOGroups'],ids['occupations']|ids['ISCOGroups']),('broaderRelationsSkillPillar','broaderType','conceptUri','broaderUri',ids['skills']|ids['skillGroups'],ids['skills']|ids['skillGroups'])]:
  rr=t[n];k=key(rr,a,b,c);p=pair_stats([(r[a],r[b]) for r in rr]);p.update(typed_distinct=len(k),typed_duplicates=len(rr)-len(k),orphan_source=endpoints(rr,a,A),orphan_target=endpoints(rr,b,B),relation_types=dict(Counter(r[c] for r in rr)))
  if n.startswith('broader'):
   graph=TopologicalSorter()
   for r in rr:graph.add(r[a],r[b])
   try:tuple(graph.static_order());p['cycle_detected']=False
   except CycleError:p['cycle_detected']=True
  out[n]=p
 for n,rr in t.items():
  if n.endswith('Collection'):
   a=ids['occupations'] if n=='researchOccupationsCollection' else ids['skills'];out[n]={'rows':len(rr),'distinct_uris':len({r['conceptUri'] for r in rr}),'orphan_members':endpoints(rr,'conceptUri',a)}
 out['skillSkillRelations']['self_link_record_ordinals']=[i for i,r in enumerate(t['skillSkillRelations'],2) if r['originalSkillUri']==r['relatedSkillUri']]
 out['greenShareOcc']={'rows':len(t['greenShareOcc']),'orphans':endpoints(t['greenShareOcc'],'conceptUri',allids),'out_of_range':sum(not Decimal(0)<=Decimal(r['greenShare'])<=Decimal(1) for r in t['greenShareOcc'])}
 out['skillsHierarchy']={'rows':len(t['skillsHierarchy']),'short_rows':sum(len(r)<14 for r in t['skillsHierarchy']),'omitted_code_for_nonempty_uri':sum(f'Level {i} code' not in r and bool(r.get(f'Level {i} URI')) for r in t['skillsHierarchy'] for i in range(4)),'orphan_nonempty_level_uris':sum(r.get(f'Level {i} URI','') not in allids for r in t['skillsHierarchy'] for i in range(4) if r.get(f'Level {i} URI'))}
 out['native_skill_types']=dict(Counter(r['skillType'] for r in t['skills']));out['native_reuse_levels']=dict(Counter(r['reuseLevel'] for r in t['skills']))
 return out

def bilingual(fr,en):
 fields={'occupations':('conceptUri','iscoGroup','code','status','modifiedDate','regulatedProfessionNote','naceCode'),'skills':('conceptUri','skillType','reuseLevel','status','modifiedDate'),'ISCOGroups':('conceptUri','code','status'),'skillGroups':('conceptUri','code','status'),'occupationSkillRelations':('occupationUri','skillUri','relationType','skillType'),'skillSkillRelations':('originalSkillUri','relatedSkillUri','relationType','originalSkillType','relatedSkillType'),'broaderRelationsOccPillar':('conceptUri','broaderUri','conceptType','broaderType'),'broaderRelationsSkillPillar':('conceptUri','broaderUri','conceptType','broaderType'),'greenShareOcc':('conceptUri','greenShare','code','conceptType')}
 for n in fr:
  if n.endswith('Collection'):fields[n]=('conceptUri','broaderConceptUri','conceptType','status')
 out={}
 for n,f in fields.items():
  a,b=key(fr[n],*f),key(en[n],*f);out[n]={'fr_only_occurrences':sum((a-b).values()),'en_only_occurrences':sum((b-a).values()),'fields':f}
 out['only_fr_tables']=sorted(set(fr)-set(en));out['only_en_tables']=sorted(set(en)-set(fr));return out

def rome(t):
 occ={r['code_rome']:r for r in t['referentiel_code_rome']};app={r['code_ogr']:r for r in t['referentiel_appellation']};c={r['code_ogr']:r for r in t['referentiel_competence']};s={r['code_ogr_savoir']:r for r in t['referentiel_savoir']};ct={r['code_ogr']:r for r in t['referentiel_contexte_travail']};it={r['code_ogr']:r for r in t['item']};macro={k:r for k,r in c.items() if r['code_macro_comp']}
 l=t['liens_rome_referentiels'];co=t['coherence_item'];pairs=[(r['code_rome'],r['code_ogr']) for r in l if r['code_compo_bloc'] in ('5','6')];cp=[(r['code_rome'],r['code_ogr']) for r in co];mob=t['rubrique_mobilite'];typed=Counter();unresolved=Counter()
 for r in l:
  a,k,block=r['code_rome'],r['code_ogr'],r['code_compo_bloc']
  if block=='1':matches=['identity'] if a in occ and occ[a]['code_ogr']==k else []
  elif block=='2':matches=['title'] if k in app and app[k]['code_rome']==a else []
  else:matches=[n for n,m in [('competence',c),('knowledge',s),('context',ct)] if k in m]
  typed['+'.join(matches) or 'UNRESOLVED']+=1
  if len(matches)!=1:unresolved[block]+=1
 out={'occupation_count':len(occ),'parent_count':len({r['code_rome_parent'] for r in occ.values()}),'identities':{'appellation':len(app),'competence':len(c),'knowledge':len(s),'context':len(ct),'item':len(it),'macro_competence':len(macro)},'typed_link_counts':dict(typed),'ambiguous_or_unresolved_by_block':dict(unresolved),'link_candidate_key_duplicates':len(l)-len(key(l,'code_rome','code_compo_bloc','code_rubrique','code_ogr')),'link_occupation_orphans':endpoints(l,'code_rome',occ),'coherence':{**pair_stats(cp),'items_used':len({b for a,b in cp}),'link_only_pairs':len(set(pairs)-set(cp)),'coherence_only_pairs':len(set(cp)-set(pairs)),'item_orphans':endpoints(co,'code_ogr',it),'native_core_flags':dict(Counter(r['coeur_metier'] for r in co))},'mobility':{**pair_stats([(r['code_rome'],r['code_rome_cible']) for r in mob]),'origin_orphans':endpoints(mob,'code_rome',occ),'target_orphans':endpoints(mob,'code_rome_cible',occ),'rank_key_duplicates':len(mob)-len(key(mob,'code_rome','numero_ordre'))},'competence_hierarchy':{'domain':len({r['code_domaine_competence'] for r in t['arborescence_competences']}),'enjeu':len({r['code_enjeu'] for r in t['arborescence_competences']}),'objectif':len({r['code_objectif'] for r in t['arborescence_competences']}),'macro':len({r['code_ogr_macro_competence'] for r in t['arborescence_competences']}),'empty_leaf_rows':sum(not r['code_ogr_competence'] for r in t['arborescence_competences']),'macro_orphans':endpoints(t['arborescence_competences'],'code_ogr_macro_competence',macro),'nonempty_leaf_orphans':sum(r['code_ogr_competence'] not in c for r in t['arborescence_competences'] if r['code_ogr_competence'])},'occupation_fk':{n:endpoints(rr,'code_rome',occ) for n,rr in t.items() if rr and 'code_rome' in rr[0]}}
 out['native_transition_flags']={f:dict(Counter(r[f] for r in occ.values())) for f in ('transition_eco','transition_num','transition_demo','emploi_reglemente','emploi_cadre')}
 return out

FAP_PIN='aa4fc948a59309879a297ed40165fcf1f67e1cbd92a6ca7d8dbfce8429f62d13'
def fap_check(path,rome_rows):
 b=Path(path).read_bytes()
 if sha(b)!=FAP_PIN:raise ValueError('FAP_PIN')
 try: text=b.decode('utf-8-sig'); encoding='utf-8-sig'
 except UnicodeDecodeError:text=b.decode('cp1252');encoding='cp1252'
 rows=list(csv.DictReader(io.StringIO(text,newline=''),delimiter=';',strict=True))
 if any(None in r or None in r.values() for r in rows):raise ValueError('FAP_WIDTH')
 keys=key(rows,'ROME','Qualif');by_parent=defaultdict(set);counts=Counter()
 for r in rows:by_parent[r['ROME']].add(r['FAP341']);counts[r['ROME']]+=1
 return {'bytes':len(b),'sha256':sha(b),'rows':len(rows),'encoding':encoding,'duplicate_conditional_keys':len(rows)-len(keys),'parent_codes':len(by_parent),'groups':len({r['FAP341'] for r in rows}),'qualification_sensitive_parents':sum(len(v)>1 for v in by_parent.values()),'current_rome_coverage':sum(r['code_rome_parent'] in by_parent for r in rome_rows),'candidate_paths':sum(counts[r['code_rome_parent']] for r in rome_rows),'scope':'CONDITIONAL_PARENT_CODE_ONLY_NOT_INDIVIDUAL_EQUIVALENCE','employment_weights':None}

def run(root):
 root=Path(root);names={'rome':'RefRomeCsv.zip','fr':'ESCO_v1.2.1_FR_exact_backup.zip','en':'ESCO_v1.2.1_EN_exact_backup.zip','delta':'ESCO_v1.2.1_delta_exact_backup.zip'};tables={};man={}
 for k,n in names.items():tables[k],man[k]=load(root/n,k)
 d=tables['delta']['/delta.csv'];return {'scope':'NATIVE_STRUCTURAL_AND_SEMANTIC_LINK_DIAGNOSTICS_ONLY','publication':'BLOCK_PUBLICATION','target_calibration':False,'archives':man,'fap':fap_check(root/'Dares_Table_passage_ROME_Qualif_to_FAP2021_pour_programme.csv',tables['rome']['referentiel_code_rome']),'rome':rome(tables['rome']),'esco_fr':esco(tables['fr']),'esco_en':esco(tables['en']),'bilingual':bilingual(tables['fr'],tables['en']),'delta':{'rows':len(d),'distinct_uris':len({r['concept URI'] for r in d}),'actions':dict(Counter(r['action'] for r in d)),'fields':dict(Counter(r['field'] for r in d)),'languages':dict(Counter(r['language'] for r in d)),'automatic_application':False}}
if __name__=='__main__':print(json.dumps(run(sys.argv[1]),ensure_ascii=True,sort_keys=True,indent=2))
