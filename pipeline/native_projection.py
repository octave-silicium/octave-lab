"""Candidate extension of G2 indexes, no persistence, scoring or source ingestion.
Consumes already normalized, provenance-bearing native records. Not wired to HTTP.
"""
from collections import defaultdict, Counter
from dataclasses import dataclass, asdict
import re

# Direction follows the normalized contract: child -> parent; origin -> destination.
TYPES = {
    'OCCUPATION_BROADER': ('ESCO', {'occupation','isco_group'}, {'occupation','isco_group'}),
    'SKILL_BROADER': ('ESCO', {'skill','skill_group','knowledge'}, {'skill','skill_group','knowledge'}),
    'SKILL_ESSENTIAL': ('ESCO', {'skill','knowledge'}, {'skill','knowledge'}),
    'SKILL_OPTIONAL': ('ESCO', {'skill','knowledge'}, {'skill','knowledge'}),
    'ROME_BROADER': ('ROME', {'competence','macro','objective','enjeu','domain'}, {'competence','macro','objective','enjeu','domain'}),
    'ROME_MOBILITY': ('ROME', {'occupation'}, {'occupation'}),
}
HIERARCHIES = {'OCCUPATION_BROADER','SKILL_BROADER','ROME_BROADER'}
ROME_LEVELS = {'competence':0,'macro':1,'objective':2,'enjeu':3,'domain':4}

def require(ok, code):
    if not ok: raise ValueError(code)

@dataclass(frozen=True, order=True)
class Node:
    source: str
    version: str
    kind: str
    native_id: str
    def __post_init__(self):
        require(self.source in {'ESCO','ROME'} and all(isinstance(x,str) and x.strip() for x in (self.version,self.kind,self.native_id)), 'NODE_ID')

@dataclass(frozen=True, order=True)
class Proof:
    member: str
    member_sha256: str
    logical_record: int
    language: str = ''
    def __post_init__(self):
        require(bool(self.member) and bool(re.fullmatch('[a-f0-9]{64}',self.member_sha256)) and type(self.logical_record) is int and self.logical_record>0,'PROVENANCE')

@dataclass(frozen=True)
class Edge:
    origin: Node
    destination: Node
    relation: str
    proofs: tuple[Proof,...]
    native_rank: str | None = None
    def __post_init__(self):
        require(self.relation in TYPES and bool(self.proofs) and all(isinstance(p,Proof) for p in self.proofs) and len(set(self.proofs))==len(self.proofs),'EDGE_CONTRACT')
        src, a,b=TYPES[self.relation]
        require(self.origin.source==self.destination.source==src and self.origin.version==self.destination.version,'CROSS_SOURCE_OR_VERSION')
        require(self.origin.kind in a and self.destination.kind in b,'EDGE_KIND')
        if self.relation=='ROME_BROADER':
            require(ROME_LEVELS[self.origin.kind]<ROME_LEVELS[self.destination.kind],'ROME_LEVEL_DIRECTION')
        require(self.native_rank is None or self.relation=='ROME_MOBILITY','RANK_SCOPE')
    @property
    def key(self): return self.origin,self.destination,self.relation

@dataclass(frozen=True)
class Revision:
    from_version: str | None
    to_version: str
    uri: str
    field: str
    operation: str
    old: str | None
    new: str | None
    language: str
    proof: Proof
    def __post_init__(self):
        require(all(isinstance(x,str) and x.strip() for x in (self.to_version,self.uri,self.field)) and (self.from_version is None or (isinstance(self.from_version,str) and bool(self.from_version.strip()) and self.from_version!=self.to_version)),'REVISION_ID')
        require(self.operation in {'Added','Removed','Updated'},'REVISION_OPERATION')
        require(isinstance(self.proof,Proof),'REVISION_PROOF')

class NativeProjection:
    def __init__(self,nodes,edges,revisions=()):
        nodes=tuple(nodes)
        require(all(isinstance(n,Node) for n in nodes) and len(nodes)==len(set(nodes)),'DUPLICATE_OR_INVALID_NODE')
        self.nodes=frozenset(nodes)
        self._out=defaultdict(list);self._in=defaultdict(list);self._revision=defaultdict(list)
        self._quarantine=[];self._edges={};self._event_keys=set()
        for edge in edges:
            require(edge.origin in self.nodes and edge.destination in self.nodes,'ORPHAN_EDGE')
            require(edge.key not in self._edges,'DUPLICATE_EDGE')
            self._edges[edge.key]=edge
            if edge.origin==edge.destination:
                require(edge.relation=='SKILL_OPTIONAL','SELF_EDGE')
                self._quarantine.append(edge);continue
            self._out[edge.origin].append(edge);self._in[edge.destination].append(edge)
        self._check_cycles()
        for r in revisions:
            # Keep events independently, even when their target no longer exists.
            k=(r.proof.member,r.proof.member_sha256,r.proof.logical_record)
            require(k not in self._event_keys,'DUPLICATE_EVENT_LOCATOR');self._event_keys.add(k)
            self._revision[r.uri].append(r)
        for index in (self._out,self._in):
            for rows in index.values():rows.sort(key=lambda e:(e.relation,e.origin,e.destination))
        for rows in self._revision.values():rows.sort(key=lambda r:(r.proof.member_sha256,r.proof.logical_record))
    def _check_cycles(self):
        # Kahn's algorithm; separate hierarchies, no recursion depth dependency.
        for rel in HIERARCHIES:
            indegree=Counter();adj=defaultdict(list)
            for e in self._edges.values():
                if e.relation!=rel:continue
                indegree.setdefault(e.origin,0);indegree[e.destination]+=1;adj[e.origin].append(e.destination)
            todo=[n for n,d in indegree.items() if not d];visited=0
            while todo:
                n=todo.pop();visited+=1
                for b in adj[n]:
                    indegree[b]-=1
                    if not indegree[b]:todo.append(b)
            require(visited==len(indegree),'HIERARCHY_CYCLE')
    @staticmethod
    def _page(rows,limit,offset):
        require(type(limit) is int and 1<=limit<=200 and type(offset) is int and offset>=0,'PAGINATION')
        return {'total':len(rows),'rows':[asdict(e) for e in rows[offset:offset+limit]],'next_offset':offset+limit if offset+limit<len(rows) else None,'evidence':'NATIVE_DOCUMENTARY_ONLY','publication':'BLOCK_PUBLICATION','probability':None,'cost':None,'duration':None,'technology_eligibility':None,'economic_impact':None}
    def neighbors(self,node,direction,relation=None,limit=40,offset=0):
        require(node in self.nodes,'UNKNOWN_NODE');require(direction in {'out','in'},'DIRECTION')
        require(relation is None or relation in TYPES,'RELATION')
        rows=(self._out if direction=='out' else self._in).get(node,[])
        return self._page([e for e in rows if relation is None or e.relation==relation],limit,offset)
    def revisions(self,uri,limit=40,offset=0):
        require(isinstance(uri,str) and bool(uri.strip()),'REVISION_QUERY')
        return {**self._page(self._revision.get(uri,[]),limit,offset),'evidence':'CLASSIFICATION_CHANGE_ONLY','applied':False}
    def quarantined(self,limit=40,offset=0):
        return self._page(sorted(self._quarantine,key=lambda e:e.key),limit,offset)
    def audit(self):
        return {'nodes':len(self.nodes),'source_edges':len(self._edges),'queryable_edges':len(self._edges)-len(self._quarantine),'quarantined_edges':len(self._quarantine),'revisions':len(self._event_keys),'counts':dict(sorted(Counter(e.relation for e in self._edges.values()).items())),'publication':'BLOCK_PUBLICATION','empirical_validation':False}
