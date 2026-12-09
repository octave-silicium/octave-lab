"""Read-only G2 projection over native reference relations; no additional persistent store.
Reconcile ESCO with the existing private snapshot before exposing native navigation.
"""
from collections import Counter, defaultdict
from dataclasses import asdict
import json, csv, io, zipfile
from .native_projection import Node, TYPES, require
from .native_source_adapter import PINS, NAMES, VERSIONS, load
from .work_query import bounded

BLOCK='BLOCK_PUBLICATION'
TABLES={'OCCUPATION_BROADER':('broaderRelationsOccPillar','broader'),'SKILL_BROADER':('broaderRelationsSkillPillar','broader'),'SKILL_ESSENTIAL':('skillSkillRelations','essential'),'SKILL_OPTIONAL':('skillSkillRelations','optional')}

def reconcile(projection, lot, root, native_context):
    """Complete key+locator equality; verify raw delta payload, not just row count."""
    db=lot.db
    pins=dict(db.execute("SELECT id,sha256 FROM source WHERE id IN ('esco_fr','esco_en','esco_delta')"))
    require(pins=={'esco_'+k:PINS[k] for k in ('fr','en','delta')},'ESCO_SNAPSHOT_SOURCE_PIN')
    roles={'occupation':'occupation','skill':'skill','knowledge':'skill','isco_group':'ISCOGroup','skill_group':'SkillGroup'}
    nodes={(n.native_id,roles[n.kind]) for n in projection.nodes if n.source=='ESCO'}
    core=set(map(tuple,db.execute('SELECT uri,kind FROM esco_concept')))
    groups=set(map(tuple,db.execute('SELECT DISTINCT uri,kind FROM esco_extra_node')))
    require(nodes==core|groups and not core&groups,'ESCO_SNAPSHOT_IDENTITIES')
    require(len(list(db.execute('SELECT uri,lang,kind FROM esco_extra_node')))==2*len(groups),'ESCO_GROUP_LANGUAGE_COVERAGE')
    expected=set()
    for e in projection._edges.values():
        if e.relation not in TABLES:continue
        table,rel=TABLES[e.relation]
        for p in e.proofs:
            expected.add((p.language,table,e.origin.native_id,e.destination.native_id,rel,p.member,p.logical_record))
    actual=set(map(tuple,db.execute('SELECT lang,kind,origin,target,relation,member,row_no FROM esco_extra_edge')))
    require(actual==expected,'ESCO_SNAPSHOT_EDGE_LOCATORS')
    # Native delta carries removed concepts too. Do not require current-URI membership.
    deltas={r.proof.logical_record:r for rs in projection._revision.values() for r in rs}
    require(len(deltas)==163559,'DELTA_COUNT')
    from pathlib import Path
    with zipfile.ZipFile(Path(root)/NAMES['delta']) as z:
        raw=io.StringIO(z.read('/delta.csv').decode('utf-8-sig'),newline='')
        rows=csv.DictReader(raw,strict=True)
        dbrows=iter(db.execute('SELECT source,member,row_no,payload FROM esco_delta ORDER BY row_no'))
        for i,row in enumerate(rows,2):
            v=next(dbrows,None)
            require(v is not None and tuple(v[:3])==('esco_delta','/delta.csv',i) and json.loads(v[3])==row,'DELTA_SNAPSHOT_RAW_DRIFT')
            e=deltas[i]
            require((e.uri,e.field,e.old,e.new,e.operation,e.language)==tuple(row[k] for k in ('concept URI','field','old value','new value','action','language')),'DELTA_PROJECTION_DRIFT')
        require(next(dbrows,None) is None,'DELTA_EXTRA_ROWS')
    # Existing native context is the authority for ROME occupation identities and FAP conditional links.
    require(native_context.pins['rome']==PINS['rome'],'ROME_CONTEXT_PIN')
    require({n.native_id for n in projection.nodes if n.source=='ROME' and n.kind=='occupation'}==set(native_context.rome),'ROME_CONTEXT_IDENTITIES')
    context=native_context.reconcile_snapshot(lot)
    return {'snapshot_sha256':lot.sha,'esco_core_identities':len(core),'esco_group_identities':len(groups),'esco_bilingual_edge_proofs':len(actual),'delta_raw_rows_equal':len(deltas),'rome_occupation_identities':len(native_context.rome),'native_context':context,'publication':BLOCK,'evidence':'EXACT_DOCUMENTARY_RECONCILIATION_ONLY'}

class NativeRelationView:
    def __init__(self,projection,lot,root,native_context,rome):
        self.projection=projection;self.lot=lot;self.native_context=native_context;self.rome=rome
        require(rome.manifest["sha256"]==PINS["rome"] and set(rome.occ)==set(native_context.rome),"ROME_GRAPH_MISMATCH")
        self.rome_labels=defaultdict(set)
        for k,rs in rome.occ.items():self.rome_labels[("occupation",k)].add(rs[0][1]["libelle_rome"])
        for _,r in rome.tables["referentiel_competence"]:
            self.rome_labels[("macro" if r["code_macro_comp"] else "competence",r["code_ogr"])].add(r["libelle_competence"])
        for _,r in rome.tables["arborescence_competences"]:
            for k,c,l in [("domain","code_domaine_competence","domaine_competence"),("enjeu","code_enjeu","enjeu"),("objective","code_objectif","objectif")]:self.rome_labels[(k,r[c])].add(r[l])
        require({(n.kind,n.native_id) for n in projection.nodes if n.source=="ROME"}==set(self.rome_labels),"ROME_GRAPH_NODE_KEYS")
        expected={(r["code_rome"],r["code_rome_cible"],r["numero_ordre"],i) for i,r in rome.tables["rubrique_mobilite"]}
        actual={(e.origin.native_id,e.destination.native_id,e.native_rank,e.proofs[0].logical_record) for e in projection._edges.values() if e.relation=="ROME_MOBILITY"}
        require(expected==actual,"ROME_MOBILITY_LOCATORS")
        self.reconciliation=reconcile(projection,lot,root,native_context)
    @classmethod
    def from_root(cls,root,lot,native_context,rome):
        return cls(load(root),lot,root,native_context,rome)
    @classmethod
    def from_manifest(cls,spec,lot,native_context,rome):
        from pathlib import Path
        require(isinstance(spec,dict) and set(spec)=={"root"},"NATIVE_RELATIONS_MANIFEST")
        root=Path(spec["root"]).expanduser().resolve();repo=Path(__file__).resolve().parents[1]
        require(root.is_dir() and root!=repo and repo not in root.parents,"NATIVE_RELATIONS_PRIVATE_ROOT")
        for name in NAMES.values():
            p=(root/name).resolve();require(p.is_file() and p.parent==root and repo not in p.parents,"NATIVE_RELATIONS_PRIVATE_FILE")
        return cls.from_root(root,lot,native_context,rome)
    def _node(self,source,kind,id):
        require(source in VERSIONS and isinstance(id,str) and 0<len(id)<=300,'NODE_QUERY')
        n=Node(source,VERSIONS[source],kind,id);require(n in self.projection.nodes,'UNKNOWN_NODE');return n
    def _base(self,rows,limit,offset,evidence='NATIVE_DOCUMENTARY_ONLY'):
        bounded('',limit,offset)
        return {'total':len(rows),'rows':rows[offset:offset+limit],'next_offset':offset+limit if offset+limit<len(rows) else None,'evidence':evidence,'publication':BLOCK,'probability':None,'cost':None,'duration':None,'economic_impact':None,'technology_eligibility':None}
    def _label(self,n,lang):
        if n.source=='ESCO':
            table='esco_extra_node' if n.kind in ('isco_group','skill_group') else 'esco_text'
            r=self.lot.db.execute('SELECT label FROM '+table+' WHERE uri=? AND lang=?',(n.native_id,lang)).fetchone()
            return r[0] if r else None
        labels=self.rome_labels[(n.kind,n.native_id)]
        return next(iter(labels)) if len(labels)==1 else None
    def _edge(self,e,lang):
        return {'origin':{**asdict(e.origin),'label':self._label(e.origin,lang)},'destination':{**asdict(e.destination),'label':self._label(e.destination,lang)},'relation':e.relation,'native_rank':e.native_rank,'proof_count':len(e.proofs),'first_proof':asdict(e.proofs[0]),'label_status':'NATIVE_LABEL_OR_NULL_IF_AMBIGUOUS'}
    def relations(self,source,kind,id,direction,relation=None,lang='fr',limit=40,offset=0):
        bounded('',limit,offset);require(direction in ('in','out') and lang in ('fr','en'),'RELATION_QUERY')
        require(relation is None or relation in TYPES and TYPES[relation][0]==source,'RELATION_SCOPE')
        node=self._node(source,kind,id)
        rows=(self.projection._out if direction=='out' else self.projection._in).get(node,[])
        rows=[e for e in rows if relation is None or e.relation==relation]
        if direction=='out':rows.sort(key=lambda e:(e.relation,int(e.native_rank) if e.native_rank is not None else 0,e.destination))
        result=self._base(rows,limit,offset)
        result['rows']=[self._edge(e,lang) for e in result['rows']]
        return result
    def proofs(self,source,kind,id,target_kind,target_id,relation,limit=40,offset=0):
        a=self._node(source,kind,id);b=self._node(source,target_kind,target_id)
        e=self.projection._edges.get((a,b,relation));require(e is not None,'UNKNOWN_EDGE')
        result=self._base(e.proofs,limit,offset);result['rows']=[asdict(p) for p in result['rows']];result['quarantined']=e.origin==e.destination;return result
    def revisions(self,uri,limit=40,offset=0):
        require(isinstance(uri,str) and 0<len(uri)<=300,'REVISION_QUERY')
        bounded('',limit,offset);rows=self.projection._revision.get(uri,[]);r=self._base(rows,limit,offset,'CLASSIFICATION_CHANGE_ONLY')
        out=[]
        for e in r['rows']:
            raw=self.lot.db.execute('SELECT payload FROM esco_delta WHERE source=? AND member=? AND row_no=?',('esco_delta',e.proof.member,e.proof.logical_record)).fetchone()
            require(raw is not None,'DELTA_PROOF_MISSING');out.append({**asdict(e),'native':json.loads(raw[0])})
        return {**r,'rows':out,'applied':False}
    def dispatch(self,path,q):
        if path=='/api/work/native-relations/audit' and not q:return {**self.projection.audit(),'reconciliation':self.reconciliation}
        opts={'limit','offset'}
        rules={'relations':({'source','kind','id','direction'},{'relation','lang'},self.relations),'proofs':({'source','kind','id','target_kind','target_id','relation'},set(),self.proofs),'revisions':({'uri'},set(),self.revisions)}
        prefix='/api/work/native-relations/'
        require(path.startswith(prefix) and path[len(prefix):] in rules,'NATIVE_RELATIONS_ROUTE')
        required,optional,fn=rules[path[len(prefix):]]
        require(required<=set(q)<=required|optional|opts,'NATIVE_RELATIONS_QUERY')
        return fn(**{k:int(v) if k in opts else v for k,v in q.items()})
