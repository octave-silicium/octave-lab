"""Static ratchet for the reviewed software boundaries, not runtime security."""
import argparse,json
from pathlib import Path
from tools.architecture_map import build,git

POLICY="governance/software_architecture_v1.json"
def validate(report,policy):
    if policy.get("id")!="ARCH-SW-001-B" or policy.get("version")!="1.0.0" or policy.get("publication_authorized") is not False:
        raise ValueError("ARCH_POLICY")
    if report["summary"]["parse_errors"] or report["summary"]["unresolved_local_imports"]:
        raise ValueError("ARCH_MAP_INCOMPLETE")
    if report["summary"]["cycles_pipeline"]:
        raise ValueError("PIPELINE_IMPORT_CYCLE")
    nodes={n["module"]:n for n in report["nodes"]}
    edges={(e["from"],e["to"]) for e in report["imports"]}
    protected={r["module"]:set(r["allowed_pipeline_dependencies"]) for r in policy["protected_modules"]}
    required={"pipeline.economic_core","pipeline.economic_calculations","pipeline.economic_shared_state","pipeline.work_query"}
    if set(protected)!=required:raise ValueError("ARCH_PROTECTED_COVERAGE")
    forbidden=set(policy["forbidden_indicators"])
    for mod,allowed in protected.items():
        if mod not in nodes:raise ValueError("ARCH_MISSING_MODULE:"+mod)
        deps={b for a,b in edges if a==mod and b.startswith("pipeline.")}
        if not deps<=allowed:raise ValueError("ARCH_PROTECTED_DEPENDENCY:"+mod)
        if forbidden & set(nodes[mod]["indicators"]):raise ValueError("ARCH_PROTECTED_IO:"+mod)
    for row in policy["forbidden_edges"]:
        if row["from"] not in nodes:raise ValueError("ARCH_MISSING_MODULE:"+row["from"])
        if any((row["from"],dst) in edges for dst in row["to"]):raise ValueError("ARCH_FORBIDDEN_EDGE:"+row["from"])
    return {"decision":"PASS_STATIC_BOUNDARIES_ONLY","revision":report["summary"].get("revision"),
            "pipeline_modules":report["summary"]["pipeline_modules"],"pipeline_import_edges":report["summary"]["pipeline_import_edges"],
            "pipeline_cycles":0,"protected_modules":len(protected),"publication_authorized":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--ref",required=True);p.add_argument("--output",required=True,type=Path)
    a=p.parse_args();report=build(a.ref);revision=report["summary"]["revision"]
    policy=json.loads(git("show",revision+":"+POLICY));out=validate(report,policy)
    a.output.write_text(json.dumps({"guard":out,"map":report},indent=2,sort_keys=True)+"\n")
    print("ARCH_SW_B_SUMMARY="+json.dumps(out,sort_keys=True))
    print("ARCH_SW_B_MAP="+json.dumps(report["summary"],sort_keys=True))
if __name__=="__main__":main()
