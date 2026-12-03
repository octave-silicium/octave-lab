"""Bounded owner-authorized one-off L01 original acquisition. No recurring fetch or promotion."""
import argparse,csv,hashlib,io,json,subprocess,zipfile
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlparse
SOURCES=(
("epoch_models","https://epoch.ai/data/all_ai_models.csv","csv",20_000_000,"Epoch AI CC BY; model metadata"),
("epoch_benchmarks","https://epoch.ai/data/benchmark_data.zip","zip",30_000_000,"Epoch AI CC BY; external sources retain original rights"),
("metr_horizon_11","https://metr.org/assets/benchmark_results_1_1.yaml","yaml",20_000_000,"METR CC BY 4.0 page data; historical, not actively updated"),
("anthropic_api_20260626","https://huggingface.co/datasets/Anthropic/EconomicIndex/resolve/caa39af46a284950ad03e6a4390e92ffb1337269/release_2026_06_26/data/aei_1p_api_2026-06-26.csv","csv",95_000_000,"Anthropic data CC BY; first-party API aggregate excluding Claude Code"),
("anthropic_documentation","https://huggingface.co/datasets/Anthropic/EconomicIndex/resolve/caa39af46a284950ad03e6a4390e92ffb1337269/release_2026_06_26/data_documentation.md","md",1_000_000,"Dataset documentation; private reference"),
("roboarena_global","https://huggingface.co/datasets/RoboArena/DataDump_02-03-2026/resolve/3bbd98df857f65527efe12168ecdb8672c453439/global_metadata.yaml","yaml",1_000_000,"MIT dataset card; metadata only"),
("roboarena_session_example","https://huggingface.co/datasets/RoboArena/DataDump_02-03-2026/resolve/b86496c689a63a31daef5642c172c245128c9209/evaluation_sessions/005387dc-76ab-405e-b363-b2182a075b5c/metadata.yaml","yaml",1_000_000,"MIT dataset card; one explicitly nonrepresentative session"),
("ifr_industrial_summary_2026","https://ifr.org/img/worldrobotics/Executive_Summary_WR_2026_-_Industrial_Robots.pdf","pdf",10_000_000,"Free executive summary; full database/license not obtained; private reference only"),
)
def check(path,kind):
    if path.stat().st_size==0:raise ValueError("EMPTY")
    if kind=="zip":
        with zipfile.ZipFile(path) as z:
            files=z.infolist()
            if not files or len(files)>2000 or sum(x.file_size for x in files)>500_000_000 or z.testzip() is not None:raise ValueError("ZIP_INTEGRITY")
            if not any(x.filename.endswith(".csv") for x in files):raise ValueError("ZIP_NO_CSV")
            return {"members":len(files),"csv_members":sum(x.filename.endswith(".csv") for x in files)}
    if kind=="pdf":
        with path.open("rb") as f:
            if f.read(5)!=b"%PDF-":raise ValueError("PDF_MAGIC")
        return {"format_check":"PDF_HEADER_ONLY"}
    if kind=="csv":
        with path.open(encoding="utf-8-sig",newline="") as f:
            reader=csv.reader(f);head=next(reader)
            if len(head)<2 or len(set(head))!=len(head):raise ValueError("CSV_HEADER")
            n=0
            for row in reader:
                if len(row)!=len(head):raise ValueError("CSV_WIDTH")
                n+=1
            if n==0:raise ValueError("CSV_NO_ROWS")
        return {"columns":head,"rows":n}
    s=path.read_text(encoding="utf-8")
    if s.lstrip().startswith(("<","version https://git-lfs")) or (kind=="yaml" and ":" not in s):raise ValueError("TEXT_FORMAT")
    return {"format_check":"TEXT_ONLY"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",required=True);a=p.parse_args()
    out=Path(a.out);out.mkdir(mode=0o700,parents=True,exist_ok=False)
    rows=[]
    for ident,url,kind,cap,rights in SOURCES:
        r={"id":ident,"url":url,"rights":rights,"publication":"BLOCK_PUBLICATION","requested_at":datetime.now(timezone.utc).isoformat()}
        path=out/(ident+"."+kind)
        try:
            subprocess.run(["curl","--fail","--silent","--show-error","--location","--proto","=https","--proto-redir","=https","--max-redirs","8","--connect-timeout","15","--max-time","150","--max-filesize",str(cap),"--output",str(path),url],check=True,capture_output=True,timeout=160)
            if path.stat().st_size>cap:raise ValueError("SIZE_CAP")
            r.update(check(path,kind))
            with path.open("rb") as f:r["sha256"]=hashlib.file_digest(f,"sha256").hexdigest()
            r.update(bytes=path.stat().st_size,file=path.name,status="ACQUIRED_FORMAT_CHECKED")
        except Exception as e:
            path.unlink(missing_ok=True)
            r.update(status="BLOCKED",reason=type(e).__name__+":"+str(getattr(e,"returncode","")))
        rows.append(r)
        print(ident,r["status"],r.get("bytes",0),flush=True)
    (out/"manifest.json").write_text(json.dumps({"scope":"L01 one-off candidate originals; no admission","assets":rows},indent=2)+"\n")
    if not any(r["status"]=="ACQUIRED_FORMAT_CHECKED" for r in rows):raise SystemExit("No usable download")
if __name__=="__main__":main()
