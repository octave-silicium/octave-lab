"""Static architecture map of a pinned public Git tree; never execute scanned code.
Import edges and calls are conservative syntactic indicators, not a runtime trace.
"""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)
def module_name(path):
    p=path.removesuffix(".py").replace("/",".")
    return p.removesuffix(".__init__")
def group(p):
    if not p.startswith("pipeline/"):
        return p.split("/")[0] if "/" in p else "root"
    n=p.split("/")[-1]
    if n.startswith("economic_"):return "economic"
    if n.startswith("vertical_") or n.startswith("private_"):return "vertical"
    if n.startswith(("work_","onet_","esco_","rome_")):return "work"
    if n.startswith(("semantic","explorer")):return "semantic_ui"
    if n.startswith(("data_","vault_","archive_","ingest_","audit_","acquire_","collect_")) or n=="run.py":return "data"
    return "pipeline_other"
def dotted(node):
    if isinstance(node,ast.Name):return node.id
    if isinstance(node,ast.Attribute):
        base=dotted(node.value)
        return base+"."+node.attr if base else None
    return None
def import_base(node,mod,package):
    if not node.level:return node.module or ""
    parts=(mod if package else mod.rpartition(".")[0]).split(".")
    if parts==[""]:parts=[]
    if node.level>len(parts):return None
    prefix=parts[:len(parts)-node.level+1]
    return ".".join(prefix+([node.module] if node.module else []))
def resolve(name,modules):
    if not name:return None
    while name:
        if name in modules:return name
        name=name.rpartition(".")[0]
    return None
def components(nodes,edges):
    adj={n:[] for n in nodes}
    for a,b in edges:adj[a].append(b)
    index={};low={};stack=[];on=set();out=[]
    def visit(v):
        index[v]=low[v]=len(index);stack.append(v);on.add(v)
        for w in sorted(adj[v]):
            if w not in index:visit(w);low[v]=min(low[v],low[w])
            elif w in on:low[v]=min(low[v],index[w])
        if low[v]==index[v]:
            row=[]
            while True:
                w=stack.pop();on.remove(w);row.append(w)
                if w==v:break
            if len(row)>1:out.append(sorted(row))
    for n in sorted(nodes):
        if n not in index:visit(n)
    return sorted(out)
def scan(files):
    mods={module_name(p):p for p in files}
    if len(mods)!=len(files):raise ValueError("ambiguous module path")
    parsed={};errors=[];defs=defaultdict(set)
    for p,raw in sorted(files.items()):
        try:
            t=ast.parse(raw,filename=p);parsed[p]=t
            defs[module_name(p)]={n.name for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
        except (SyntaxError,ValueError) as e:errors.append({"path":p,"line":getattr(e,"lineno",None)})
    edges=[];calls=[];externals=Counter();nodes=[];clones=defaultdict(list);unresolved=[]
    indicators={"network":("urllib.request","requests.","httpx.","socket.","aiohttp."),
        "server":("http.server","socketserver.","uvicorn.","flask.","fastapi."),
        "subprocess":("subprocess.","os.system","os.popen"),
        "database":("sqlite3.","psycopg.","sqlalchemy."),
        "filesystem_write_suffix":(".write_text",".write_bytes",".mkdir",".unlink",".rename",".replace",".rmdir"),
        "filesystem_read_suffix":(".read_text",".read_bytes"),
        "dynamic_import":("importlib.import_module","__import__"),
        "serialization":("pickle.","marshal.","yaml.load")}
    for p,t in sorted(parsed.items()):
        mod=module_name(p);pkg=p.endswith("/__init__.py");aliases=defaultdict(set);local_edges=set();flags=defaultdict(list)
        for n in ast.walk(t):
            specs=[]
            if isinstance(n,ast.Import):
                specs=[(a.name,a.asname or a.name.split(".")[0],a.name if a.asname else a.name.split(".")[0],False) for a in n.names]
            elif isinstance(n,ast.ImportFrom):
                base=import_base(n,mod,pkg)
                if base is None:
                    unresolved.append({"path":p,"line":n.lineno,"kind":"relative_beyond_package"});continue
                specs=[(".".join(x for x in (base,a.name) if x),a.asname or a.name,".".join(x for x in (base,a.name) if x),bool(n.level)) for a in n.names]
            for target,alias,alias_target,relative in specs:
                aliases[alias].add(alias_target)
                dest=resolve(target,mods)
                if dest and dest!=mod:local_edges.add((dest,n.lineno))
                elif not dest:
                    root=target.split(".")[0]
                    if relative or root in {"pipeline","tools","tests"}:unresolved.append({"path":p,"line":n.lineno,"target":target,"kind":"local_unresolved"})
                    else:externals[root]+=1
        for dest,line in sorted(local_edges):edges.append({"from":mod,"to":dest,"line":line})
        for n in ast.walk(t):
            if isinstance(n,ast.Call):
                raw=dotted(n.func)
                if not raw:continue
                head,_,tail=raw.partition(".")
                options=aliases.get(head,set())
                # Ambiguous aliases are deliberately not resolved. Scope/shadowing is not analyzed.
                qualified=(next(iter(options))+("."+tail if tail else "")) if len(options)==1 else raw
                dest=resolve(qualified,mods)
                if dest and dest!=mod and len(options)==1:
                    symbol=qualified[len(dest)+1:].split(".")[0] if qualified.startswith(dest+".") else ""
                    if symbol in defs[dest]:calls.append({"from":mod,"to":dest,"symbol":symbol,"line":n.lineno})
                for k,patterns in indicators.items():
                    # Qualified library indicators require a unique syntactic import binding.
                    # A local variable named requests is not an HTTP client.
                    match=(any(qualified.endswith(x) for x in patterns) if k.endswith("_suffix")
                           else (len(options)==1 or raw=="__import__") and any(qualified.startswith(x) for x in patterns))
                    if match:flags[k].append(n.lineno)
                if raw=="open":flags["open_mode_unresolved"].append(n.lineno)
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                # Exact AST body and signature including identifiers, excluding function name.
                # No fuzzy clone or semantic-equivalence claim.
                count=sum(1 for _ in ast.walk(n))
                if count>=30:
                    payload=ast.dump(n.args,include_attributes=False)+"|"+ast.dump(ast.Module(body=n.body,type_ignores=[]),include_attributes=False)
                    key=hashlib.sha256(payload.encode()).hexdigest()
                    clones[key].append({"path":p,"name":n.name,"line":n.lineno,"nodes":count})
        nodes.append({"module":mod,"path":p,"group":group(p),"lines":len(files[p].splitlines()),"sha256":hashlib.sha256(files[p]).hexdigest(),
                      "top_level_symbols":sorted(defs[mod]),"indicators":{k:sorted(set(v)) for k,v in sorted(flags.items())}})
    unique_edges=sorted({(e["from"],e["to"]) for e in edges})
    runtime={module_name(p) for p in parsed if p.startswith("pipeline/")}
    runtime_edges=[(a,b) for a,b in unique_edges if a in runtime and b in runtime]
    fanin=Counter(b for a,b in runtime_edges);fanout=Counter(a for a,b in runtime_edges)
    cross=Counter((group(mods[a]),group(mods[b])) for a,b in runtime_edges if group(mods[a])!=group(mods[b]))
    duplicates=[{"sha256":k,"locations":v} for k,v in sorted(clones.items()) if len({x["path"] for x in v})>1]
    runtime_clones=[v for v in duplicates if len({x["path"] for x in v["locations"] if x["path"].startswith("pipeline/")})>1]
    summary={"python_files":len(files),"parsed":len(parsed),"parse_errors":len(errors),"pipeline_modules":len(runtime),
             "import_edges_all":len(unique_edges),"pipeline_import_edges":len(runtime_edges),"syntactic_call_sites":len(calls),
             "cycles_all":components(mods,unique_edges),"cycles_pipeline":components(runtime,runtime_edges),
             "unresolved_local_imports":len(unresolved),"exact_cross_file_clone_groups":len(duplicates),"pipeline_clone_groups":len(runtime_clones),
             "groups":dict(sorted(Counter(n["group"] for n in nodes).items())),
             "top_pipeline_fanin":fanin.most_common(12),"top_pipeline_fanout":fanout.most_common(12),
             "cross_group_import_edges":[[a,b,n] for (a,b),n in sorted(cross.items())],
             "indicator_modules":dict(sorted(Counter(k for n in nodes for k in n["indicators"]).items())),
             "publication_authorized":False}
    return {"summary":summary,"nodes":nodes,"imports":edges,"calls":calls,"external_import_occurrences":dict(sorted(externals.items())),
            "parse_errors":errors,"unresolved_local_imports":unresolved,"exact_clones":duplicates,
            "limits":["Static AST; no name shadowing, conditional import or runtime resolution, inheritance or dispatch analysis.",
                      "Import SCCs are syntactic; no inference of runtime failure. Group names are heuristic path families, not scientific engines.",
                      "I/O indicators include false positives, especially replace/open; absence is not a security guarantee.",
                      "Exact normalized signatures/bodies only; semantic duplication and near clones require review.",
                      "No JS/CSS/YAML call graph, data lineage execution, performance measurement or scientific qualification."]}
def build(ref):
    rev=git("rev-parse","--verify",ref+"^{commit}").decode().strip()
    files={}
    for item in git("ls-tree","-r","-z",rev).split(b"\0"):
        if not item:continue
        meta,path=item.split(b"\t",1);mode,kind,oid=meta.decode().split()
        path=path.decode()
        if kind=="blob" and mode in {"100644","100755"} and path.endswith(".py"):
            files[path]=git("cat-file","blob",oid)
    out=scan(files)
    out["summary"]["revision"]=rev
    out["summary"]["tree"]=git("rev-parse",rev+"^{tree}").decode().strip()
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("--ref",required=True);p.add_argument("--output",required=True,type=Path)
    a=p.parse_args();out=build(a.ref);a.output.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    print("ARCH_SW_A_SUMMARY="+json.dumps(out["summary"],sort_keys=True))
    for c in out["exact_clones"]:
        p=[x for x in c["locations"] if x["path"].startswith("pipeline/")]
        if len({x["path"] for x in p})>1:print("ARCH_SW_A_CLONE="+json.dumps(p,sort_keys=True))
    for n in out["nodes"]:
        if n["path"].startswith("pipeline/") and any(k in n["indicators"] for k in ("network","server","database","subprocess","dynamic_import")):
            print("ARCH_SW_A_BOUNDARY="+json.dumps({"path":n["path"],"indicators":{k:v for k,v in n["indicators"].items() if k in ("network","server","database","subprocess","dynamic_import")}},sort_keys=True))
    if out["parse_errors"]:raise SystemExit("Architecture map incomplete: parse errors")
if __name__=="__main__":main()
