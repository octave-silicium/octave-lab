"""VERTICAL-001: private, pinned, source-native adoption comparison.
Same-year descriptive levels only. No causal inference, source promotion or release.
"""
from decimal import Decimal
from collections import Counter
from . import semantic_v3 as v3, semantic_v4 as v4
from .economic_core import canonical, digest, require

SPECS={"eurostat_size":("ISOC_EB_AI","C10-S951_X_K",("FR","EU27_2020"),("10-49","50-249","GE250","GE10")),
       "eurostat_nace":("ISOC_EB_AIN2","J",("FR",),("GE10",))}
INDICATORS=("E_AI_TANY","E_AI_TTM","E_AI_TSR","E_AI_TNLG","E_AI_TIR","E_AI_TML","E_AI_TPA","E_AI_TAR","E_AI_TPVSG","E_AI_PMS","E_AI_PPP","E_AI_PBAM","E_AI_PLOG","E_AI_PITS","E_AI_PFIN","E_AI_PRDI")

def panel(source,raw,expected_sha,vintage,year="2025"):
    require(source in SPECS and year=="2025","ADOPTION_SCOPE")
    require(digest(raw)==expected_sha,"ADOPTION_PIN")
    import json
    obj=json.loads(raw);dataset,sector,geos,sizes=SPECS[source]
    require(obj.get("class")=="dataset" and obj.get("version")=="2.0" and obj.get("source")=="ESTAT","ADOPTION_METADATA")
    require(obj.get("label")=={"eurostat_size":"Artificial intelligence by size class of enterprise","eurostat_nace":"Artificial intelligence by NACE Rev. 2 activity"}[source],"ADOPTION_DATASET")
    rows,_=v3.read_euro(source,raw,vintage)
    cells={}
    for r in rows:
        d=dict(r.dimensions)
        if r.period!=year or d["nace_r2"]!=sector or d["geo"] not in geos or d["size_emp"] not in sizes or r.unit!="PC_ENT" or r.measure not in INDICATORS:continue
        key=(d["geo"],d["size_emp"],r.measure)
        require(key not in cells,"ADOPTION_DUPLICATE")
        quality,reasons=v4.wrap_live(r).quality # only quality policy; do not inherit narrower live URL
        cells[key]={"geo":key[0],"size":key[1],"indicator":key[2],"value":str(r.value) if quality=="DESCRIPTIVE_ONLY" else None,"quality":quality,"flag":r.flag,"reasons":list(reasons),"locator":r.locator}
    out=[]
    for g in geos:
        for s in sizes:
            for i in INDICATORS:
                out.append(cells.get((g,s,i),{"geo":g,"size":s,"indicator":i,"value":None,"quality":"ABSENT","flag":None,"reasons":["NO_NATIVE_CELL"],"locator":None}))
    require(any(c["value"] is not None for c in out),"ADOPTION_EMPTY")
    return {"dataset":dataset,"source":source,"source_sha256":expected_sha,"source_updated":obj["updated"],"analysis_vintage":vintage,"year":year,"sector":sector,"unit":"PC_ENT","cells":out,"counts":dict(Counter(c["quality"] for c in out)),"publication":"BLOCK_PUBLICATION"}

def gap(p,geo,left,right,indicator="E_AI_TANY"):
    # Compare disjoint size groups within one geography and one native panel.
    require(p["source"]=="eurostat_size" and geo in SPECS["eurostat_size"][2] and left in ("10-49","50-249","GE250") and right in ("10-49","50-249","GE250") and left!=right and indicator in INDICATORS,"GAP_SCOPE")
    by={(c["geo"],c["size"],c["indicator"]):c for c in p["cells"]}
    a,b=(by[(geo,s,indicator)] for s in (left,right))
    if any(c["quality"]!="DESCRIPTIVE_ONLY" or c["value"] is None for c in (a,b)):
        return {"status":"BLOCK_QUALITY","gap_pp":None,"inputs":[a,b]}
    return {"status":"DESCRIPTIVE_ONLY","gap_pp":str(Decimal(b["value"])-Decimal(a["value"])),"inputs":[a,b],"causal_identification":"NOT_IDENTIFIED"}

def build(size_raw,size_sha,nace_raw,nace_sha,vintage):
    a=panel("eurostat_size",size_raw,size_sha,vintage);b=panel("eurostat_nace",nace_raw,nace_sha,vintage)
    p={"study":"VERTICAL-001","publication":"BLOCK_PUBLICATION","evidence":"PRIVATE_DESCRIPTIVE_CANDIDATE","causal_identification":"NOT_IDENTIFIED","panels":[a,b],"size_gaps":[gap(a,g,"10-49","GE250",i) for g in ("FR","EU27_2020") for i in ("E_AI_TANY","E_AI_TNLG","E_AI_TPA","E_AI_TAR")],"limitations":["The size panel is the native broad activity aggregate, not NACE J by size. No imputed intersection.","Same-year levels only; survey revisions and breaks prohibit automatic temporal comparisons.","Share of enterprises using a technology, not hours, tasks automated, headcount or deployment intensity.","Technologies and purposes overlap; no addition. No causal or statistical significance claim.","Source-specific rights and independent review remain open; no publication or admission."]}
    return {"result":p,"sha256":digest(canonical(p))}
