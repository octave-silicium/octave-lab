"""Private G2 extension: ROME parent/FAP conditional mapping and native sector links.
No cross-system identity, occupation-industry employment weights or rate transfer.
"""
import csv, io, json, re, zipfile, hashlib
from pathlib import Path
from collections import defaultdict, Counter
from .work_query import bounded

BLOCK = 'BLOCK_PUBLICATION'
PINS = {'rome':'ae63cf9155c59710175ed214b9ad4310e5d52c88582eb9a8c90e8505cacf7fcb',
        'esco_fr':'84fe49774fad90bdfd27d080440ffb1fdef1fbd62939f6436d2fc21f4d58d4e8',
        'esco_en':'f9761b0b52be1828b38a3e5e0ae59a93a7b0ce358bc800f52f57a8b002adeb3e',
        'fap_rome':'aa4fc948a59309879a297ed40165fcf1f67e1cbd92a6ca7d8dbfce8429f62d13'}
NAF = 'ROME_NATIVE_NAF_REVISION_UNCONFIRMED'
NACE = 'ESCO_NACE_2_1_URI'
FAP = 'DARES_FAP2021_341_CONDITIONAL'
ISCO = 'ESCO_NATIVE_ISCO_GROUP'

def require(ok, reason):
    if not ok: raise ValueError(reason)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def decode(raw):
    try: return raw.decode('utf-8-sig'), 'utf-8-sig'
    except UnicodeDecodeError: return raw.decode('cp1252'), 'cp1252'

def records(raw, fields, separator=','):
    text, encoding=decode(raw)
    reader=csv.DictReader(io.StringIO(text,newline=''),delimiter=separator)
    require(fields<=set(reader.fieldnames or ()) and len(set(reader.fieldnames or ()))==len(reader.fieldnames or ()), 'NATIVE_SCHEMA')
    rows=list(enumerate(reader,2))
    require(all(None not in row and all(v is not None for v in row.values()) for _,row in rows),'NATIVE_ROW_SHAPE')
    return rows,encoding

def pinned(raw,expected):
    require(isinstance(raw,bytes) and re.fullmatch('[a-f0-9]{64}',expected) and sha(raw)==expected,'NATIVE_CONTEXT_PIN')
    return raw

def unique(rows, key):
    d={r[key]:(n,r) for n,r in rows}
    require(len(d)==len(rows) and all(d),'NATIVE_IDENTITY')
    return d

class NativeWorkContext:
    @classmethod
    def from_manifest(cls, spec, rome=None, esco=None):
        require(isinstance(spec,dict) and set(spec)==set(PINS),'NATIVE_CONTEXT_MANIFEST')
        root=Path(__file__).resolve().parents[1]; raw={}
        for name, item in spec.items():
            require(isinstance(item,dict) and set(item)=={'path','sha256'} and item['sha256']==PINS[name],'NATIVE_CONTEXT_MANIFEST_PIN')
            p=Path(item['path']).expanduser().resolve()
            require(p.is_file() and p!=root and root not in p.parents,'NATIVE_CONTEXT_PRIVATE_PATH')
            raw[name]=p.read_bytes()
        return cls(raw,rome=rome,esco=esco)

    def __init__(self, raw, *, rome=None, esco=None, pins=None):
        self.pins=dict(PINS if pins is None else pins)
        require(set(self.pins)==set(PINS) and set(raw)==set(PINS),'NATIVE_CONTEXT_INPUTS')
        for k,b in raw.items(): pinned(b,self.pins[k])
        self.rome={};self.esco={};self.by_parent=defaultdict(list);self.by_naf=defaultdict(list);self.by_activity=defaultdict(list);self.by_fap=defaultdict(list);self.by_sector=defaultdict(list);self.by_isco=defaultdict(list)
        self.member_pins={}; self.native_counts={}
        def read(z,source,member,fields,sep=','):
            require(z.namelist().count(member)==1,'NATIVE_MEMBER')
            b=z.read(member); rows,enc=records(b,fields,sep); h=sha(b); self.member_pins[source+':'+member]=h
            return rows, lambda n:{'source':source,'member':member,'row':n,'member_sha256':h,'encoding':enc}
        with zipfile.ZipFile(io.BytesIO(raw['rome'])) as z:
            v=z.read('version.txt'); version,_=decode(v)
            require(re.search(r'Numero de version\s*:\s*62\b',version) and re.search(r'Date de publication\s*:\s*19/10/2026\b',version),'ROME_DECLARED_VERSION')
            self.release={'declared_version':'ROME 4.0 version 62','declared_publication':'2026-10-19','source':'version.txt','sha256':sha(v),'status':'ARCHIVE_DECLARATION_NOT_INDEPENDENT_AUTHENTICATION'}
            def rr(name,fields):return read(z,'rome',f'unix_{name}_v462_utf8.csv',fields)
            occ,op=rr('referentiel_code_rome',{'code_rome','code_ogr','libelle_rome','code_rome_parent'})
            for k,(n,r) in unique(occ,'code_rome').items():
                require(re.fullmatch('[A-Z][0-9]{4}',k) and re.fullmatch('[A-Z][0-9]{4}',r['code_rome_parent']) and r['code_ogr'],'ROME_ID')
                self.rome[k]={'id':k,'label':r['libelle_rome'],'parent':r['code_rome_parent'],'ogr':r['code_ogr'],'proof':op(n)}
                self.by_parent[r['code_rome_parent']].append(k)
            nrows,np=rr('secteur_naf',{'code_secteur_naf','libelle_secteur_naf'});self.naf={k:{'label':r['libelle_secteur_naf'],'proof':np(n)} for k,(n,r) in unique(nrows,'code_secteur_naf').items()}
            rows,rp=rr('arborescence_secteur_naf',{'code_secteur_naf','libelle_secteur_naf','code_rome','code_ogr_rome','libelle_rome'})
            self.rome_naf=defaultdict(list); seen=set()
            for n,r in rows:
                code,k=r['code_secteur_naf'],r['code_rome']; require(k in self.rome and code in self.naf and r['code_ogr_rome']==self.rome[k]['ogr'] and r['libelle_secteur_naf']==self.naf[code]['label'],'ROME_NAF_REFERENCE')
                require((k,code) not in seen,'ROME_NAF_DUPLICATE'); seen.add((k,code))
                link={'occupation':k,'sector':code,'sector_label':r['libelle_secteur_naf'],'native_occupation_label':r['libelle_rome'],'label_drift':r['libelle_rome']!=self.rome[k]['label'],'relation':'SOURCE_DOCUMENTED_ASSOCIATION','scheme':NAF,'proof':rp(n)}
                self.rome_naf[k].append(link); self.by_naf[code].append(link)
            rows,rp=rr('arborescence_secteur_activite',{'code_sect_activite','libelle_sect_activite','code_ss_sect_activite','libelle_ss_sect_activite','code_rome','code_ogr_rome','libelle_rome','principal'})
            self.rome_activity=defaultdict(list)
            for n,r in rows:
                k=r['code_rome'];require(k in self.rome and r['code_ogr_rome']==self.rome[k]['ogr'] and r['principal'] in ('oui','non'),'ROME_ACTIVITY_REFERENCE')
                link={'occupation':k,'sector':r['code_sect_activite'],'sector_label':r['libelle_sect_activite'],'subsector':r['code_ss_sect_activite'],'subsector_label':r['libelle_ss_sect_activite'],'principal_native':r['principal'],'scheme':'ROME_NATIVE_ACTIVITY','relation':'SOURCE_DOCUMENTED_ASSOCIATION','proof':rp(n)}
                self.rome_activity[k].append(link);self.by_activity[link['sector']].append(link)
        fraw=raw['fap_rome'];rows,enc=records(fraw,{'ROME','Intitule_ROME','Qualif','FAP341','Intitule_FAP341'},';');h=sha(fraw);self.member_pins['fap_rome']=h;self.fap={};self.fap_by_parent=defaultdict(list)
        for n,r in rows:
            p,q,f=r['ROME'],r['Qualif'],r['FAP341'];require(re.fullmatch('[A-Z][0-9]{4}',p) and re.fullmatch('[0-9]',q) and f and (p,q) not in self.fap,'FAP_CONDITIONAL_KEY')
            link={'source_rome':p,'source_rome_label':r['Intitule_ROME'],'qualification_code':q,'fap':f,'fap_label':r['Intitule_FAP341'],'relation':'SOURCE_DOCUMENTED_CONDITIONAL','scheme':FAP,'version_compatibility':'UNCONFIRMED','proof':{'source':'fap_rome','member':'Dares_Table_passage_ROME_Qualif_to_FAP2021_pour_programme.csv','row':n,'member_sha256':h,'encoding':enc}}
            self.fap[p,q]=link;self.fap_by_parent[p].append(link);self.by_fap[f].append(link)
        # A parent key is a documented path, not a validated equivalence with the source vintage.
        for lang in ('fr','en'):
            src='esco_'+lang
            with zipfile.ZipFile(io.BytesIO(raw[src])) as z:
                groups,gp=read(z,src,f'ISCOGroups_{lang}.csv',{'code','conceptUri','preferredLabel'})
                groups=unique(groups,'code')
                rows,ep=read(z,src,f'occupations_{lang}.csv',{'conceptUri','preferredLabel','iscoGroup','naceCode','status'})
                self.native_counts[lang]=len(rows)
                grouped=defaultdict(list)
                for n,r in rows:grouped[r['conceptUri']].append((n,r))
                for uri,occurrences in grouped.items():
                    n,r=occurrences[0]
                    require(all(all(other[k]==r[k] for k in r if k!='modifiedDate') for _,other in occurrences),'ESCO_DUPLICATE_CONFLICT')
                    require(r['iscoGroup'] in groups and uri.startswith('http://data.europa.eu/esco/occupation/'),'ESCO_REFERENCE')
                    group_n,group=groups[r['iscoGroup']]; tokens=[x.strip() for x in r['naceCode'].split(',') if x.strip()]
                    require(all(re.fullmatch(r'http://data.europa.eu/ux2/nace2\.1/[A-Z0-9]+',x) for x in tokens),'ESCO_NACE_NAMESPACE')
                    if lang=='fr':self.esco[uri]={'id':uri,'isco':r['iscoGroup'],'labels':{},'proofs':{},'sectors':{},'status':r['status']}
                    require(uri in self.esco and self.esco[uri]['isco']==r['iscoGroup'] and self.esco[uri]['status']==r['status'],'ESCO_BILINGUAL_DRIFT')
                    e=self.esco[uri];e['labels'][lang]=r['preferredLabel'];e['proofs'][lang]={'occupation':ep(n),'occupation_rows':[{**ep(i),'modified_date':other.get('modifiedDate','')} for i,other in occurrences],'isco_group':gp(group_n),'isco_label':group['preferredLabel'],'isco_uri':group['conceptUri']};e['sectors'][lang]=dict(Counter(tokens))
                    if lang=='en':require(e['sectors']['fr']==e['sectors']['en'],'ESCO_NACE_BILINGUAL_DRIFT')
                require(len(grouped)==len(self.esco),'ESCO_BILINGUAL_COVERAGE')
        for uri,e in self.esco.items():
            require(set(e['labels'])=={'fr','en'},'ESCO_BILINGUAL_COVERAGE')
            self.by_isco[e['isco']].append(uri)
            for s in e['sectors']['fr']:self.by_sector[s].append(uri)
        if rome is not None:
            require(rome.manifest['sha256']==self.pins['rome'] and set(rome.occ)==set(self.rome),'EXISTING_ROME_MISMATCH')
            require(all(rome.occ[k][0][1]['code_rome_parent']==v['parent'] and rome.occ[k][0][1]['libelle_rome']==v['label'] for k,v in self.rome.items()),'EXISTING_ROME_DRIFT')
        if esco is not None:self.reconcile_snapshot(esco)

    def reconcile_snapshot(self,lot):
        """Reconcile all rows against the existing pinned read-only G2 lot, no mutation."""
        native={(r['source_rome'],r['qualification_code']):(r['fap'],r['source_rome_label'],r['fap_label'],r['proof']['row']) for r in self.fap.values()}
        rows=list(lot.db.execute("SELECT rome,qualification,fap,native_label,source_fap_label,row_no FROM fap_mapping WHERE kind='ROME_QUALIF'"))
        require(len(rows)==len(native) and {(r[0],r[1]):tuple(r[2:]) for r in rows}==native,'EXISTING_FAP_DRIFT')
        rows=list(lot.db.execute("SELECT t.uri,t.lang,t.label,t.metadata FROM esco_text t JOIN esco_concept c USING(uri) WHERE c.kind='occupation'"))
        require(len(rows)==2*len(self.esco),'EXISTING_ESCO_COVERAGE')
        for uri,lang,label,metadata in rows:
            e=self.esco[uri];m=json.loads(metadata);require(e['labels'][lang]==label and e['isco']==m['iscoGroup'] and e['sectors'][lang]==dict(Counter(x.strip() for x in m['naceCode'].split(',') if x.strip())),'EXISTING_ESCO_DRIFT')
        return {'fap_rows':len(native),'esco_language_rows':len(rows),'snapshot_sha256':lot.sha}

    def audit(self):
        covered=sum(v['parent'] in self.fap_by_parent for v in self.rome.values())
        return {'publication':BLOCK,'rome_occupations':len(self.rome),'rome_parent_codes':len(self.by_parent),'rome_release':self.release,'rome_parent_fap_candidates':covered,'rome_unresolved_parent':len(self.rome)-covered,'rome_conditional_path_count':sum(len(self.fap_by_parent.get(v['parent'],[])) for v in self.rome.values()),'fap_native_rows':len(self.fap),'fap_native_rome_codes':len(self.fap_by_parent),'fap_groups':len(self.by_fap),'fap_qualification_sensitive_parents':sum(len({r['fap'] for r in v})>1 for v in self.fap_by_parent.values()),'rome_naf_rows':sum(map(len,self.rome_naf.values())),'rome_naf_labels_drift':sum(r['label_drift'] for v in self.rome_naf.values() for r in v),'rome_activity_rows':sum(map(len,self.rome_activity.values())),'rome_naf_codes_used':len(self.by_naf),'esco_occupations':len(self.esco),'esco_raw_occupation_rows_per_language':dict(self.native_counts),'esco_duplicate_uri_rows_per_language':{k:v-len(self.esco) for k,v in self.native_counts.items()},'esco_isco_groups_used':len(self.by_isco),'esco_nace_unique_links':sum(map(len,self.by_sector.values())),'esco_nace_occurrences_per_language':sum(sum(e['sectors']['fr'].values())*len(e['proofs']['fr']['occupation_rows']) for e in self.esco.values()),'esco_nace_codes':len(self.by_sector),'cross_system_equivalences':0,'employment_weights':None,'technology_eligibility':None,'economic_impact':None,'pins':self.pins,'member_pins':self.member_pins}

    @staticmethod
    def _base(kind):
        return {'kind':kind,'publication':BLOCK,'evidence':'NATIVE_ASSOCIATION_OR_VERSION_UNQUALIFIED_PATH','employment_weights':None,'technology_eligibility':None,'economic_impact':None,'sector_rate_transfer':'FORBIDDEN','cross_system_equivalence':'NOT_ESTABLISHED'}

    def profile(self, source, id, lang='fr', qualification=None):
        require(lang in ('fr','en') and isinstance(id,str) and 0<len(id)<=300,'NATIVE_CONTEXT_QUERY')
        if source=='rome':
            require(id in self.rome and (qualification is None or re.fullmatch('[0-9]',qualification)),'ROME_CONTEXT_QUERY')
            o=self.rome[id];f=[r for r in self.fap_by_parent.get(o['parent'],[]) if qualification is None or r['qualification_code']==qualification]
            return {**self._base(source),'occupation':o,'naf':self.rome_naf.get(id,[]),'activity':self.rome_activity.get(id,[]),'fap_path':{'parent':o['parent'],'parent_proof':o['proof'],'status':'DOCUMENTED_PARENT_CODE_MATCH_VERSION_UNQUALIFIED' if f else 'UNRESOLVED','qualification_required':True,'qualification_selected':qualification,'rows':f,'equivalence':'NOT_ESTABLISHED'}}
        require(source=='esco' and id in self.esco and qualification is None,'ESCO_CONTEXT_QUERY')
        e=self.esco[id]
        return {**self._base(source),'occupation':{'id':id,'label':e['labels'][lang],'proof':e['proofs'][lang]['occupation']},'isco':{'code':e['isco'],'scheme':ISCO,**e['proofs'][lang]},'nace':[{'uri':s,'scheme':NACE,'native_occurrences':n*len(e['proofs'][lang]['occupation_rows']),'proof':e['proofs'][lang]['occupation'],'source_rows':e['proofs'][lang]['occupation_rows']} for s,n in sorted(e['sectors'][lang].items())]}

    def reverse(self, kind, id, lang='fr', qualification=None, limit=40, offset=0):
        bounded('',limit,offset);require(lang in ('fr','en') and isinstance(id,str) and 0<len(id)<=300,'NATIVE_CONTEXT_QUERY')
        require(qualification is None or (kind=='fap' and re.fullmatch('[0-9]',qualification)),'QUALIFICATION_SCOPE')
        if kind in ('naf','activity'):
            index=self.by_naf if kind=='naf' else self.by_activity
            require(id in (self.naf if kind=='naf' else index),'UNKNOWN_SECTOR');rows=[{'occupation':self.rome[r['occupation']],'proof':r} for r in index.get(id,[])]
        elif kind=='fap':
            require(id in self.by_fap,'UNKNOWN_FAP');rows=[{'occupation':self.rome[k],'proof':r,'status':'DOCUMENTED_PARENT_CODE_MATCH_VERSION_UNQUALIFIED'} for r in self.by_fap[id] if qualification is None or r['qualification_code']==qualification for k in self.by_parent.get(r['source_rome'],[])]
        elif kind in ('nace','isco'):
            index=self.by_sector if kind=='nace' else self.by_isco;require(id in index,'UNKNOWN_ESCO_GROUP');rows=[{'occupation':self.profile('esco',uri,lang)['occupation'],'proof':{'source_rows':self.esco[uri]['proofs'][lang]['occupation_rows'],'native_group':id,'scheme':NACE if kind=='nace' else ISCO}} for uri in index[id]]
        else:raise ValueError('NATIVE_CONTEXT_KIND')
        rows.sort(key=lambda r:(r['occupation']['id'],json.dumps(r['proof'],sort_keys=True)))
        return {**self._base(kind),'id':id,'total':len(rows),'distinct_occupations':len({r['occupation']['id'] for r in rows}),'rows':rows[offset:offset+limit],'next_offset':offset+limit if offset+limit<len(rows) else None,'qualification_selected':qualification}

    def dispatch(self,path,q):
        if path=='/api/work/native-context/audit' and not q:return self.audit()
        if path=='/api/work/native-context/profile' and {'source','id'}<=set(q)<={'source','id','lang','qualification'}:return self.profile(**q)
        if path=='/api/work/native-context/reverse' and {'kind','id'}<=set(q)<={'kind','id','lang','qualification','limit','offset'}:return self.reverse(**{k:int(v) if k in ('limit','offset') else v for k,v in q.items()})
        raise ValueError('NATIVE_CONTEXT_ROUTE')
