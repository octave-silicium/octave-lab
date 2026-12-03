"""VERTICAL-001: documentary context of existing proposed processes, not task transfer."""
from collections import Counter, defaultdict
from hashlib import sha256
import csv, io, json, zipfile
from .international_crosswalk import InternationalCrosswalk, REF_PINS, BLOCK, need

PORTFOLIO_PIN = 'f262a537c6bcb156d93ff364f62943b60eba3e8a867eda76437e147a5405850a'
O = 'http://data.europa.eu/esco/occupation/'
S = 'http://data.europa.eu/esco/skill/'
# Analyst-selected review candidates, not an exhaustive semantic search or expert review.
# Each exact native occupation/skill pair must exist and be reachable from the original code.
DEV=('f2b15a0e-e65a-438a-affb-29b9d50b77d1','2522a6ce-3202-4ac8-9f5b-b9cb5a3a83a1')
TEST=('106f79e4-6264-45f1-9e7a-297435cd684b','2522a6ce-3202-4ac8-9f5b-b9cb5a3a83a1')
REVIEW={
 'checkpoint-fix-candidate': ([(DEV,'Débogage générique, pas sauvegarde ni restauration d’état')], [('M1861','300199','Développement générique, pas correction de checkpoint')]),
 'diagnose-code-candidate': ([(TEST,'Débogage logiciel, pas diagnostic validé à partir de journaux')], [('M1815','483288','Documentation des anomalies, pas identification certaine de la cause')]),
 'software-maintenance-candidate': ([(TEST,'Débogage logiciel, pas modification validée ni mise en production')], [('M1815','483289','Collaboration à la correction, pas responsabilité de livraison du code')]),
 'modify-code-candidate': ([(DEV,'Débogage générique, pas modification conforme à un cahier des charges')], [('M1861','300199','Développement logiciel générique, pas preuve de correction')]),
 'handle-flexible-cable': ([(('2ef000b1-8058-4e5a-9646-c5d4e7dbfdae','fd60bbcc-c3b6-4fa5-936c-eef5ae0a2d44'),'Installation basse tension, pas tirage en gaine ni sécurité terrain')], [('I1312','123277','Tirage de câbles documenté, géométrie, tension et site non validés')]),
 'position-for-test': ([(('cc8f929a-75fa-404d-aa17-3301fb494b4f','cd4b9e72-a18d-44bd-b227-14bbdd162dc1'),'Préparation d’échantillons, pas positionnement précis dans un montage')], [('H1528','485055','Contrôle qualité, pas positionnement mécanique')]),
 'sort-by-appearance': ([(('cc8f929a-75fa-404d-aa17-3301fb494b4f','1a3660c2-011c-4e96-9b1d-529afc305428'),'Contrôle qualité, pas tri robotique selon attribut visuel')], [('H3302','300262','Tri générique, pas critère visuel ni tolérance industrielle')]),
 'sort-by-size': ([], []),
 'sort-rigid-products': ([(('f5cb9901-86fc-48d0-9cde-667fbe8cef3a','667cbbaf-f377-46d8-8f2d-1f6d8a55d74a'),'Emballage, pas sélection ni tri par attribut')], [('H3302','300262','Tri générique, pas préhension ni cadence qualifiées'),('H3302','300265','Manutention, pas sélection robotique')]),
}
# Explicit missing quantities for empirical G3 readiness, not numerical defaults.
COMMON=('accepted_output_definition','baseline_human_seconds_per_accepted_output','target_human_seconds_per_accepted_output','target_system_seconds_per_attempt','target_first_pass_acceptance','target_rework_seconds','target_escalation_seconds','target_volume_and_mix','loaded_human_cost_per_hour','system_cost_per_attempt','integration_and_recurring_fixed_cost','capacity_and_bottleneck','demand_price_response')
EXTRA={'DIGITAL':('security_and_release_acceptance','software_access_permissions'), 'PHYSICAL':('site_safety_validation','setup_changeover_and_downtime','capital_utilization_and_maintenance')}

def digest(x):return sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def native(raw, key, member):
    need(sha256(raw).hexdigest()==REF_PINS[key],'CONTEXT_NATIVE_PIN')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(z.namelist().count(member)==1,'CONTEXT_MEMBER');b=z.read(member)
    h=sha256(b).hexdigest();r=csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''))
    return [(n,v,{'source':key,'archive_sha256':REF_PINS[key],'member':member,'member_sha256':h,'row':n}) for n,v in enumerate(r,2)]

def project(portfolio_raw, crosswalk, esco_raw, rome_raw):
    need(isinstance(crosswalk,InternationalCrosswalk),'CONTEXT_CROSSWALK')
    need(sha256(portfolio_raw).hexdigest()==PORTFOLIO_PIN,'CONTEXT_PORTFOLIO_PIN')
    p=json.loads(portfolio_raw);need(p['sha256']==digest(p['result']) and p['result']['publication']==BLOCK,'CONTEXT_PORTFOLIO')
    need(p['result']['audit']['processes']==9,'CONTEXT_PROCESS_COUNT')
    # Native FR skill table is the authoritative label; relation export labels can be English.
    es=defaultdict(list); er=defaultdict(list); rc=defaultdict(list); rr=defaultdict(list)
    for _,v,proof in native(esco_raw,'esco_fr','skills_fr.csv'):es[v['conceptUri']].append((v,proof))
    for _,v,proof in native(esco_raw,'esco_fr','occupationSkillRelations_fr.csv'):er[v['occupationUri'],v['skillUri']].append((v,proof))
    for _,v,proof in native(rome_raw,'rome','unix_referentiel_competence_v462_utf8.csv'):rc[v['code_ogr']].append((v,proof))
    for _,v,proof in native(rome_raw,'rome','unix_liens_rome_referentiels_v462_utf8.csv'):rr[v['code_rome'],v['code_ogr']].append((v,proof))
    out=[]; seen=set()
    for x in p['result']['processes']:
        k=x['id'].removeprefix('octave:process:portfolio-').removeprefix('octave:process:')
        need(k in REVIEW and k not in seen and x['publication']==BLOCK and x['field_eligibility']=='NOT_ESTABLISHED' and x['economic_impact'] is None,'CONTEXT_PROCESS');seen.add(k)
        code=x['action_link']['occupation_code'];need(x['native_occupation']['id']=='onet:31.0:occupation:'+code,'CONTEXT_OCCUPATION')
        oe=[a for a in crosswalk.onet_links.get(code,[]) if a['target_kind']=='ESCO_OCCUPATION' and a['esco_id_present'] and a['onet_id_present']]
        paths=crosswalk.paths(code);evidence=[]
        for (u,s),gap in REVIEW[k][0]:
            u=O+u;s=S+s;links=[a for a in oe if a['esco_uri']==u];rel=er[u,s];skills=es[s]
            need(bool(links) and bool(rel) and bool(skills) and len({v['preferredLabel'] for v,_ in skills})==1,'CONTEXT_ESCO_EVIDENCE')
            evidence.append({'source':'ESCO','occupation':u,'occupation_label':crosswalk.esco['fr'][u]['preferredLabel'],'competence':s,'label':skills[0][0]['preferredLabel'],'relation_rows':[{'native_relation':v['relationType'],'native_skill_type':v['skillType'],'native_export_label':v['skillLabel'],'proof':proof} for v,proof in rel],'definition_rows':[proof for _,proof in skills],'occupation_crosswalks':links,'review_gap':gap,'status':'PROPOSED_RELATED_CONTEXT_ONLY'})
        for c,s,gap in REVIEW[k][1]:
            links=[a for a in paths if a['current_rome_code']==c];rel=rr[c,s];skills=rc[s]
            need(bool(links) and bool(rel) and bool(skills) and len({v['libelle_competence'] for v,_ in skills})==1,'CONTEXT_ROME_EVIDENCE')
            evidence.append({'source':'ROME','occupation':c,'occupation_label':crosswalk.rome[c]['libelle_rome'],'competence':s,'label':skills[0][0]['libelle_competence'],'relation_rows':[{'native_bloc':v['code_compo_bloc'],'native_rubrique':v['code_rubrique'],'proof':proof} for v,proof in rel],'definition_rows':[proof for _,proof in skills],'occupation_crosswalks':links,'review_gap':gap,'status':'PROPOSED_RELATED_CONTEXT_ONLY'})
        out.append({'id':x['id'],'label':x['label_fr'],'modality':x['modality'],'native_task':x['native_task'],'benchmark_id':x['benchmark']['id'],'original_process_ref':x['process']['audit']['id'],'onet_code':code,'esco_candidates':oe,'rome_documentary_paths':paths,'reviewed_candidates':evidence,'review_scope':'ANALYST_SELECTED_NON_EXHAUSTIVE','context_status':'CANDIDATE_CONTEXT' if evidence else 'NO_SELECTED_SUPPORT_IN_SCOPE','economic_inputs':{k:None for k in COMMON+EXTRA[x['modality']]},'task_equivalence':'NOT_ESTABLISHED','technology_eligibility':None,'economic_impact':None,'publication':BLOCK})
    need(seen==set(REVIEW),'CONTEXT_COVERAGE')
    result={'publication':BLOCK,'portfolio_sha256':PORTFOLIO_PIN,'processes':out,'audit':{'processes':len(out),'with_selected_context':sum(bool(x['reviewed_candidates']) for x in out),'selected_context_links':dict(Counter(e['source'] for x in out for e in x['reviewed_candidates'])),'distinct_onet_codes':len({x['onet_code'] for x in out}),'paths_per_process_total':sum(len(x['rome_documentary_paths']) for x in out),'unique_documentary_paths':len({(a['onet_esco']['proof']['record'],a['esco_rome_appellation']['proof']['record']) for x in out for a in x['rome_documentary_paths']}),'empirical_inputs_supplied':0,'task_equivalences':0,'qualified_workplace_actions':0,'impact_estimates':0},'limits':['All selected links are analyst proposals, not validated action equivalence.','Occupation mappings use historical versions; native current identifiers alone do not qualify version compatibility.','No transfer of benchmark performance, provider usage, sector rates, hours or costs.','No selected support is not evidence that the action is absent from a profession.']}
    return {'result':result,'sha256':digest(result)}
