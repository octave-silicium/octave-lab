"""Generate a non-authoritative traceability projection from pinned public contracts.
Preserve source records and statuses. No inferred evidence or qualification."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from pipeline.limitations_audit import git

SPECS = {
 "architecture": ("economic_mechanisms_v2.json", ("layers","engines","mechanisms","interfaces","cross_cutting","references","limits")),
 "transversal": ("transversal_enrichment_v1.json", ("entries","pre_milestone_controls","architecture_invariants","coverage_policy")),
 "shapiro": ("shapiro_enrichment_v1.json", ("entries","architecture_invariants","thesis")),
 "result": ("investigation_result_v1.json", ("depth_levels","sections","claim_required","claim_types","acceptance","coverage")),
 "prospective": ("multi_order_prospective_v1.json", ("mandatory_dimensions","scenario_families","node_path_required","scenario_required","stop_rules","acceptance","distinctions","scope")),
 "engineering": ("engineering_assurance_v1.json", ("requirements",)),
 "limitations": ("limitations_v1.json", ("entries","dependency_semantics")),
 "rights": ("source_rights.json", ("sources",)),
 "refresh": ("refresh_sources.json", ("sources",)),
 "terminology": ("terminology_fr_v1.json", ("entries",)),
}
GATES = {
 "G-M": ("docs/METH-003.md", r"^\|\s*(G-M[0-5])\s*\|"),
 "UX-G": ("docs/UX-001.md", r"^(UX-G[0-4])\s*:"),
 "V": ("docs/PRODUCT-FIRST-001.md", r"^\|\s*(V[0-5])\s*\|"),
}
def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",",":")).encode()).hexdigest()

def project_document(namespace, path, obj, fields, revision):
    rows=[]
    for field in fields:
        val=obj[field]
        if isinstance(val,list):
            items=[(str(i),v) for i,v in enumerate(val)]
        elif isinstance(val,dict):
            items=list(val.items())
        else:
            items=[("value",val)]
        for key,value in items:
            if isinstance(value,dict) and "id" in value:
                local=str(value["id"])
            elif not isinstance(val,list):
                local=key
            else:
                # No position-based identity for unnamed arrays. Edits require reconciliation.
                local=digest(value)
            pointer="/"+field+("/"+key.replace("~","~0").replace("/","~1") if isinstance(val,(list,dict)) else "")
            rows.append({"id":namespace+":"+field+":"+local,
                         "namespace":namespace,"category":field,
                         "source":{"path":path,"pointer":pointer,"commit":revision,
                                   "version":obj.get("version"),"sha256":digest(value)},
                         "record":value,
                         "original_status":value.get("status") if isinstance(value,dict) else None,
                         "contract_status":obj.get("status"),
                         "traceability_status":"SOURCE_BOUND_EVIDENCE_NOT_ADJUDICATED",
                         "qualification_promoted":False})
    return rows

def validate(rows):
    ids=[r["id"] for r in rows]
    if len(ids)!=len(set(ids)): raise ValueError("Duplicate canonical row")
    for r in rows:
        if r["qualification_promoted"] is not False: raise ValueError("Promotion forbidden")
        if r["source"]["sha256"]!=digest(r["record"]): raise ValueError("Source drift")
    return rows

def build(ref):
    revision=git("rev-parse","--verify",ref+"^{commit}").strip()
    rows=[]; docs=[]
    for ns,(name,fields) in SPECS.items():
        path="governance/"+name
        raw=git("show",revision+":"+path)
        obj=json.loads(raw)
        part=project_document(ns,path,obj,fields,revision)
        rows.extend(part)
        docs.append({"path":path,"version":obj.get("version"),"sha256":hashlib.sha256(raw.encode()).hexdigest(),
                     "rows":len(part),"metadata_and_unprojected_fields":sorted(set(obj)-set(fields))})
    for prefix,(path,pat) in GATES.items():
        raw=git("show",revision+":"+path)
        found=[]
        for i,line in enumerate(raw.splitlines(),1):
            m=re.match(pat,line)
            if m:
                gid=m.group(1); found.append(gid)
                rows.append({"id":"gate:"+gid,"namespace":"gate","category":prefix,
                             "source":{"path":path,"line":i,"commit":revision,"sha256":digest(line)},
                             "record":line,"original_status":None,"contract_status":None,
                             "traceability_status":"SOURCE_BOUND_EVIDENCE_NOT_ADJUDICATED","qualification_promoted":False})
        expected=[prefix+str(i) for i in range(5 if prefix=="UX-G" else 6)]
        if sorted(found)!=sorted(expected): raise ValueError("Gate coverage "+prefix+repr(found))
    # Economic gates share one normative paragraph: retain it exactly, no fabricated split.
    path="docs/ARCH-002.md"; raw=git("show",revision+":"+path)
    matches=[(i,line) for i,line in enumerate(raw.splitlines(),1) if all("E-G"+str(k)+" :" in line for k in range(7))]
    if len(matches)!=1: raise ValueError("Economic gate paragraph drift")
    i,line=matches[0]
    for k in range(7):
        rows.append({"id":"gate:E-G"+str(k),"namespace":"gate","category":"E-G",
                     "source":{"path":path,"line":i,"commit":revision,"sha256":digest(line)},
                     "record":line,"original_status":None,"contract_status":None,
                     "traceability_status":"SOURCE_BOUND_EVIDENCE_NOT_ADJUDICATED","qualification_promoted":False})
    validate(rows)
    # Typed, declared relationships only, no equivalence or coverage inferred from a file reference.
    lookup={}
    for r in rows:
        v=r["record"]
        if isinstance(v,dict) and "id" in v:
            lookup.setdefault(v["id"],[]).append(r["id"])
    edges=[]; unresolved=[]
    for r in rows:
        v=r["record"]
        if not isinstance(v,dict): continue
        for key in ("mechanisms","engines","limitations","dependencies","layer","from","to"):
            values=v.get(key,[])
            if isinstance(values,str): values=[values]
            if not isinstance(values,list): continue
            for target in values:
                if not isinstance(target,str): continue
                matches=lookup.get(target,[])
                edge={"source":r["id"],"field":key,"declared_target":target}
                if len(matches)==1: edges.append({**edge,"target":matches[0]})
                else: unresolved.append({**edge,"matches":matches})
    # Cross-registry coverage comparisons are obligations to inspect, not gate results.
    result=json.loads(git("show",revision+":governance/investigation_result_v1.json"))
    arch=json.loads(git("show",revision+":governance/economic_mechanisms_v2.json"))
    coverage=result["coverage"]
    comparisons={}
    for key,kind in (("mechanism_ids","mechanisms"),("layers","layers"),("engines","engines")):
        expected={v["id"] for v in arch[kind]}
        actual=set(coverage[key])
        comparisons[kind]={"missing":sorted(expected-actual),"unexpected":sorted(actual-expected)}
    summary={"revision":revision,"rows":len(rows),"by_namespace":dict(sorted(Counter(r["namespace"] for r in rows).items())),
             "sources":len(docs),"declared_edges":len(edges),"unresolved_declared_edges":len(unresolved),
             "result_base_coverage":comparisons,"qualification_promoted":0,"publication_authorized":False}
    return {"summary":summary,"sources":docs,"rows":rows,"declared_edges":edges,"unresolved_edges":unresolved,
            "limits":["Projection of selected canonical public JSON fields and gate definitions; other document paragraphs and private requirements remain outside.",
                      "Rows overlap and include vocabulary, data sources and criteria; not a mechanism count.",
                      "References and source status are not proof of implementation. Unnamed array identity changes when its content changes.",
                      "Review source revisions, evidence, runtime applicability and rights separately."]}

# C2: additive current-state projection. Historical C1 build(ref) stays unchanged.
C2_SPECS = {
 "postlab": ("postlab_followup_v1.json", ("entries",)),
 "postlab_gap": ("postlab_gap_002_v1.json", ("entries",)),
 "postlab_definition": ("postlab_contradictory_v1.json", ("axes","entries","scenarios")),
 "postlab_detail": ("postlab_contradictory_detail_v1.json", ("axes","bibliography","examples")),
 "software": ("software_architecture_v1.json", ("contracts",)),
}

def postlab_origins(main, detail, gap):
    """Exact source locators, following canonical POSTLAB identities."""
    origins={}
    def add_origin(id,path,pointer,value,label,kind):
        if id in origins: raise ValueError("Duplicate POSTLAB origin "+id)
        origins[id]={"path":"governance/"+path,"pointer":pointer,
                     "sha256":digest(value),"label":label,"kind":kind}
    for i,axis in enumerate(detail["axes"]):
        for field,kind,code in (("phenomena","phenomenon","PH"),("models","model","MO"),
                               ("data_sources","data","DA"),("outputs","output","OU")):
            for n,value in enumerate(axis[field]):
                add_origin(f'{axis["id"]}-{code}{n+1:02d}',"postlab_contradictory_detail_v1.json",
                           f"/axes/{i}/{field}/{n}",value,value,kind)
    for i,value in enumerate(detail["bibliography"]):
        add_origin(value["id"],"postlab_contradictory_detail_v1.json",f"/bibliography/{i}",
                   value,value["author"]+" — "+value["title"],"bibliography")
    for i,value in enumerate(detail["examples"]):
        add_origin(f"EX{i+1:02d}","postlab_contradictory_detail_v1.json",f"/examples/{i}",value,value,"example")
    for field,kind,key in (("axes","axis","concept"),("entries","objection","concept"),("scenarios","scenario","name")):
        for i,value in enumerate(main[field]):
            add_origin(value["id"],"postlab_contradictory_v1.json",f"/{field}/{i}",value,value[key],kind)
    for i,value in enumerate(gap["entries"]):
        add_origin(value["id"],"postlab_gap_002_v1.json",f"/entries/{i}",value,value["label"],value["kind"])
    return origins

def bind_postlab_origins(rows, origins, revision):
    by_id={r["record"]["id"]:r for r in rows if r["namespace"]=="postlab"}
    if set(by_id)!=set(origins):
        raise ValueError("POSTLAB origin coverage mismatch")
    result=[]
    for id,row in sorted(by_id.items()):
        origin=origins[id]
        if (row["record"]["label"],row["record"]["kind"])!=(origin["label"],origin["kind"]):
            raise ValueError("POSTLAB origin label/kind mismatch "+id)
        result.append({"row":row["id"],"origin":{**origin,"commit":revision},
                       "semantic_review":"NOT_ADJUDICATED"})
    return result

def c2_declared_links(rows):
    """Resolve explicit IDs by namespace, without asserting equivalence."""
    lookup={}
    for row in rows:
        rec=row["record"]
        if isinstance(rec,dict) and isinstance(rec.get("id"),str):
            lookup.setdefault(rec["id"],[]).append(row)
    links=[]; unresolved=[]
    namespaces={"mechanisms":{"architecture"},"engines":{"architecture"},
                "limitations":{"limitations"},"shapiro":{"shapiro"},
                "transversal":{"transversal"},"axes":{"postlab"}}
    for row in rows:
        rec=row["record"]
        if row["namespace"] not in C2_SPECS or not isinstance(rec,dict): continue
        for field in ("mechanisms","engines","limitations","shapiro","transversal","axes","refs"):
            values=rec.get(field,[])
            if not isinstance(values,list): continue
            for value in values:
                if not isinstance(value,str): continue
                allowed=namespaces.get(field,{"architecture","limitations","shapiro","transversal","postlab"})
                matches=[x["id"] for x in lookup.get(value,[]) if x["namespace"] in allowed]
                item={"source":row["id"],"field":field,"declared_target":value,
                      "relation":"DECLARED_NOT_SEMANTICALLY_ADJUDICATED"}
                if len(matches)==1: links.append({**item,"target":matches[0]})
                else: unresolved.append({**item,"matches":matches})
    return links,unresolved

def bind_gap_group(unresolved, rows, gap, revision):
    """GAP-002 is an explicit grouping label, not a mechanism or a missing axis."""
    if gap.get("id")!="POSTLAB-GAP-002":
        raise ValueError("Unexpected GAP-002 source identity")
    members={e["id"]:e for e in gap["entries"]}
    if len(members)!=len(gap["entries"]):
        raise ValueError("Duplicate GAP-002 group member")
    by_row={r["id"]:r for r in rows}
    groups=[]; remaining=[]
    for link in unresolved:
        row=by_row[link["source"]]
        rec=row["record"]
        if (row["namespace"]=="postlab" and link["field"]=="axes"
            and link["declared_target"]=="GAP-002" and not link["matches"]
            and rec["id"] in members):
            if (rec["label"],rec["kind"])!=(members[rec["id"]]["label"],members[rec["id"]]["kind"]):
                raise ValueError("GAP-002 member identity drift")
            groups.append({**link,"relation":"DECLARED_GROUP_MEMBERSHIP",
                "group_source":{"path":"governance/postlab_gap_002_v1.json","pointer":"/id",
                    "commit":revision,"sha256":digest(gap["id"])},
                "semantic_review":"NOT_ADJUDICATED"})
        else:
            remaining.append(link)
    return groups,remaining


def reference_inventory(rows, tracked):
    """A pinned path or external locator is not substantive proof."""
    found=[]
    def add_ref(row,field,ref,record):
        if not isinstance(ref,str) or not ref.strip(): return
        if ref.startswith(("https://","http://")):
            status="EXTERNAL_LOCATOR_NOT_FETCHED"
        elif ref in tracked:
            status="TRACKED_AT_PINNED_COMMIT"
        else:
            status="UNRESOLVED_LOCATOR"
        found.append({"row":row["id"],"field":field,"ref":ref,"reference_status":status,
                      "git_object":tracked.get(ref),"declared_record":record,
                      "evidence_adjudicated":False})
    for row in rows:
        rec=row["record"]
        if not isinstance(rec,dict): continue
        for field in ("evidence","closure_evidence"):
            for value in rec.get(field,[]) if isinstance(rec.get(field),list) else []:
                if isinstance(value,dict): add_ref(row,field,value.get("ref"),value)
                elif isinstance(value,str): add_ref(row,field,value,value)
        steps=rec.get("steps",{})
        if isinstance(steps,dict):
            for name,step in sorted(steps.items()):
                for value in step.get("evidence",[]):
                    if isinstance(value,dict): add_ref(row,"steps/"+name+"/evidence",value.get("ref"),value)
        if row["namespace"]=="software":
            for value in rec.get("existing",[]): add_ref(row,"existing_code_anchor",value,value)
    return found

def build_c2(ref):
    from pipeline.economic_postlab_governance import validate as validate_postlab
    out=build(ref)
    revision=out["summary"]["revision"]
    objects={}
    for ns,(name,fields) in C2_SPECS.items():
        path="governance/"+name
        raw=git("show",revision+":"+path)
        obj=json.loads(raw); objects[ns]=obj
        part=project_document(ns,path,obj,fields,revision)
        out["rows"].extend(part)
        out["sources"].append({"path":path,"version":obj.get("version"),
            "sha256":hashlib.sha256(raw.encode()).hexdigest(),"rows":len(part),
            "metadata_and_unprojected_fields":sorted(set(obj)-set(fields))})
    ledger=objects["postlab"]; main=objects["postlab_definition"]
    detail=objects["postlab_detail"]; gap=objects["postlab_gap"]
    continuity=validate_postlab(main,detail,ledger,gap)
    origins=bind_postlab_origins(out["rows"],postlab_origins(main,detail,gap),revision)
    validate(out["rows"])
    links,unresolved=c2_declared_links(out["rows"])
    groups,unresolved=bind_gap_group(unresolved,out["rows"],gap,revision)
    tracked={}
    for line in git("ls-tree","-r",revision).splitlines():
        meta,path=line.split("\t",1)
        mode,kind,sha=meta.split()
        if kind=="blob": tracked[path]=sha
    refs=reference_inventory(out["rows"],tracked)
    out.update({"postlab_origin_bindings":origins,"c2_declared_links":links,
                "c2_unresolved_links":unresolved,"c2_group_bindings":groups,"reference_inventory":refs})
    out["summary"].update({"rows":len(out["rows"]),"sources":len(out["sources"]),
         "by_namespace":dict(sorted(Counter(r["namespace"] for r in out["rows"]).items())),
         "postlab":continuity,"postlab_origin_bindings":len(origins),
         "c2_declared_links":len(links),"c2_unresolved_links":len(unresolved),
         "c2_group_bindings":len(groups),
         "reference_status":dict(sorted(Counter(x["reference_status"] for x in refs).items())),
         "evidence_adjudicated":False})
    out["limits"] += ["C2 binds current POSTLAB source records and selected software contracts, with aliases kept as separate records.",
        "GAP-002 group membership is bound to the exact source identity, not to an invented axis or mechanism; explicit declarations are not semantic equivalence.",
        "Local Git blob identity is path presence only; external locators are not fetched. No independent review, empirical validation, full private decision archive or product release approval."]
    return out


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--ref",required=True)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--c2",action="store_true",help="Include current POSTLAB/source and software trace projection")
    a=p.parse_args()
    out=build_c2(a.ref) if a.c2 else build(a.ref)
    a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("AUDIT_C_SUMMARY="+json.dumps(out["summary"],sort_keys=True))
if __name__=="__main__": main()
