"""Read the four pinned historical archives using the audited native schemas.
Projection only. No raw-data redistribution, changes to G2, or public routes.
"""
import csv, io, hashlib, zipfile
from collections import defaultdict, Counter
from pathlib import Path
from .native_projection import Node, Proof, Edge, Revision, NativeProjection, require

PINS={
 'rome':'ae63cf9155c59710175ed214b9ad4310e5d52c88582eb9a8c90e8505cacf7fcb',
 'fr':'84fe49774fad90bdfd27d080440ffb1fdef1fbd62939f6436d2fc21f4d58d4e8',
 'en':'f9761b0b52be1828b38a3e5e0ae59a93a7b0ce358bc800f52f57a8b002adeb3e',
 'delta':'d6fae397cb49ef6f21665369100e162e567c1c7339095733808fac009dd829c9',
}
NAMES={'rome':'RefRomeCsv.zip','fr':'ESCO_v1.2.1_FR_exact_backup.zip','en':'ESCO_v1.2.1_EN_exact_backup.zip','delta':'ESCO_v1.2.1_delta_exact_backup.zip'}
# Delta is an observed pin from the preceding audit, not independently authenticated.
VERSIONS={'ESCO':'1.2.1','ROME':'4.0-v62'}

def sha(b):return hashlib.sha256(b).hexdigest()

def read_member(z,member,language,required):
    require(z.namelist().count(member)==1,'MEMBER_MISSING_OR_DUPLICATED')
    meta=z.getinfo(member);require(meta.file_size<=64*1024*1024,'MEMBER_SIZE_LIMIT')
    raw=z.read(member); h=sha(raw)
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    names=reader.fieldnames or []
    require(required<=set(names) and len(names)==len(set(names)),'SOURCE_SCHEMA')
    for i,r in enumerate(reader,2):
        require(None not in r and all(v is not None for v in r.values()),'SOURCE_WIDTH')
        yield r,Proof(member,h,i,language)

def esco_nodes(z,lang):
    result={}
    for name,kind in [('occupations','occupation'),('ISCOGroups','isco_group'),('skills','skill'),('skillGroups','skill_group')]:
        required={'conceptUri'}|({'skillType'} if name=='skills' else set())
        for r,p in read_member(z,f'{name}_{lang}.csv',lang,required):
            # Keep unknown or other skillType as the umbrella kind; no inference of subtype.
            k='knowledge' if kind=='skill' and r['skillType']=='knowledge' else kind
            node=Node('ESCO',VERSIONS['ESCO'],k,r['conceptUri'])
            require(node.native_id not in result or result[node.native_id]==node,'ESCO_ID_COLLISION')
            result[node.native_id]=node
    return result

def esco_edges(z,lang,nodes):
    result={}
    specs=[('broaderRelationsOccPillar','conceptUri','broaderUri','broaderType','OCCUPATION_BROADER'),('broaderRelationsSkillPillar','conceptUri','broaderUri','broaderType','SKILL_BROADER'),('skillSkillRelations','originalSkillUri','relatedSkillUri','relationType',None)]
    for table,a,b,t,rel in specs:
        for row,p in read_member(z,f'{table}_{lang}.csv',lang,{a,b,t}):
            require(row[a] in nodes and row[b] in nodes,'ESCO_ORPHAN')
            if rel is None:
                require(row[t] in {'essential','optional'},'ESCO_RELATION_TYPE')
                typ='SKILL_ESSENTIAL' if row[t]=='essential' else 'SKILL_OPTIONAL'
            else:
                allowed={'OCCUPATION_BROADER':{'ISCOGroup','Occupation'},'SKILL_BROADER':{'KnowledgeSkillCompetence','SkillGroup'}}[rel]
                require(row[t] in allowed,'ESCO_BROADER_TYPE');typ=rel
                actual=nodes[row[b]].kind
                expected={'ISCOGroup':{'isco_group'},'Occupation':{'occupation'},'KnowledgeSkillCompetence':{'skill','knowledge'},'SkillGroup':{'skill_group'}}[row[t]]
                require(actual in expected,'ESCO_BROADER_TARGET_KIND')
            key=nodes[row[a]],nodes[row[b]],typ
            require(key not in result,'ESCO_DUPLICATE_RELATION');result[key]=(row[t],p)
    return result

def rome_data(z):
    nodes={};edges=defaultdict(list);ranks={}
    def node(kind,id):
        key=kind,id
        if key not in nodes:nodes[key]=Node('ROME',VERSIONS['ROME'],kind,id)
        return nodes[key]
    def read(table,fields):return read_member(z,f'unix_{table}_v462_utf8.csv','fr',fields)
    for r,p in read('referentiel_code_rome',{'code_rome'}):
        require(('occupation',r['code_rome']) not in nodes,'ROME_DUPLICATE_OCCUPATION');node('occupation',r['code_rome'])
    for r,p in read('referentiel_competence',{'code_ogr','code_macro_comp'}):
        kind='macro' if r['code_macro_comp'] else 'competence';require(('macro',r['code_ogr']) not in nodes and ('competence',r['code_ogr']) not in nodes,'ROME_DUPLICATE_COMPETENCE');node(kind,r['code_ogr'])
    rank_seen=set()
    for r,p in read('rubrique_mobilite',{'code_rome','code_rome_cible','numero_ordre'}):
        a,b=r['code_rome'],r['code_rome_cible'];rank=r['numero_ordre'];require(('occupation',a) in nodes and ('occupation',b) in nodes,'ROME_MOBILITY_ORPHAN')
        key=nodes['occupation',a],nodes['occupation',b],'ROME_MOBILITY';require(key not in edges and (a,rank) not in rank_seen and bool(rank),'ROME_MOBILITY_DUPLICATE_OR_RANK');rank_seen.add((a,rank));edges[key].append(p);ranks[key]=rank
    cols={'code_domaine_competence','code_enjeu','code_objectif','code_ogr_macro_competence','code_ogr_competence'}
    for r,p in read('arborescence_competences',cols):
        domain=node('domain',r['code_domaine_competence']);enjeu=node('enjeu',r['code_enjeu']);obj=node('objective',r['code_objectif']);mid=r['code_ogr_macro_competence'];leaf=r['code_ogr_competence']
        require(('macro',mid) in nodes,'ROME_MACRO_ORPHAN');macro=nodes['macro',mid]
        for a,b in [(enjeu,domain),(obj,enjeu),(macro,obj)]:edges[a,b,'ROME_BROADER'].append(p)
        if leaf:
            require(('competence',leaf) in nodes,'ROME_LEAF_ORPHAN');edges[nodes['competence',leaf],macro,'ROME_BROADER'].append(p)
    return set(nodes.values()),[Edge(a,b,t,tuple(ps),ranks.get((a,b,t))) for (a,b,t),ps in edges.items()]

def delta_data(z):
    fields={'concept URI','concept prefLabel','field','old value','new value','action','language'}
    for r,p in read_member(z,'/delta.csv','',fields):
        # The table does not supply a starting version. Never manufacture it.
        yield Revision(None,VERSIONS['ESCO'],r['concept URI'],r['field'],r['action'],r['old value'],r['new value'],r['language'],p)

def load(root):
    root=Path(root);raw={k:(root/name).read_bytes() for k,name in NAMES.items()}
    for k,b in raw.items():require(sha(b)==PINS[k],'ARCHIVE_PIN_'+k)
    with zipfile.ZipFile(io.BytesIO(raw['fr'])) as fr,zipfile.ZipFile(io.BytesIO(raw['en'])) as en,zipfile.ZipFile(io.BytesIO(raw['rome'])) as ro,zipfile.ZipFile(io.BytesIO(raw['delta'])) as de:
        nf=esco_nodes(fr,'fr');ne=esco_nodes(en,'en');require(nf==ne,'ESCO_BILINGUAL_IDENTITIES')
        ef=esco_edges(fr,'fr',nf);ee=esco_edges(en,'en',ne);require(ef.keys()==ee.keys() and all(ef[k][0]==ee[k][0] for k in ef),'ESCO_BILINGUAL_RELATIONS')
        edges=[Edge(a,b,t,(ef[a,b,t][1],ee[a,b,t][1])) for a,b,t in ef]
        rn,re=rome_data(ro);g=NativeProjection(set(nf.values())|rn,edges+re,delta_data(de))
    audit=g.audit();counts=audit['counts'];expected={'OCCUPATION_BROADER':3648,'SKILL_BROADER':20819,'SKILL_ESSENTIAL':189,'SKILL_OPTIONAL':5629,'ROME_MOBILITY':18601}
    require(all(counts.get(k)==v for k,v in expected.items()) and audit['revisions']==163559 and audit['quarantined_edges']==1,'HISTORICAL_COUNTS_DRIFT')
    return g

if __name__=='__main__':
    import sys,json
    print(json.dumps(load(sys.argv[1]).audit(),ensure_ascii=False,sort_keys=True,indent=2))
