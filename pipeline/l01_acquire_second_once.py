"""Scoped one-time collection of published L01 evidence, no automated schedule or promotion."""
import argparse,csv,hashlib,json,subprocess,zipfile
from pathlib import Path
from datetime import datetime,timezone
SOURCES=(
("anthropic_claude_ai_20260626","https://huggingface.co/datasets/Anthropic/EconomicIndex/resolve/caa39af46a284950ad03e6a4390e92ffb1337269/release_2026_06_26/data/aei_claude_ai_2026-06-26.csv","csv",250_000_000,"CC BY data per release terms; aggregate only", "f974b358bce0e5a8417510c61da4342234cd0de9d9d0b62acf4c6dbcf8ec7b68"),
("gdpval_v2_tasks","https://huggingface.co/datasets/openai/gdpval/resolve/11e7900cdcac61bc4daf59e65feb238acda98fbf/data/train-00000-of-00001.parquet","parquet",5_000_000,"Published evaluation set; no general redistribution license established; internal evaluation only",None),
("gdpval_v2_card","https://huggingface.co/datasets/openai/gdpval/resolve/11e7900cdcac61bc4daf59e65feb238acda98fbf/README.md","md",100_000,"Published documentation; third-party terms remain",None),
("robochallenge_zero_report","https://robochallenge.ai/docs/robochallenge_techreport_ZERO.pdf","pdf",20_000_000,"Published technical report; private research reference only",None),
("roboarena_paper","https://arxiv.org/pdf/2506.18123","pdf",20_000_000,"Published research; redistribution rights unqualified",None),
("epoch_robot_capabilities","https://epoch.ai/publications/where-autonomy-works-evaluating-robot-capabilities-in-2026","html",10_000_000,"Epoch CC BY original work; third-party content excluded",None),
("metr_th2_report","https://metr.org/blog/2026-11-20-q4-2026-capability-update/","html",15_000_000,"Published research reference; no generalized frontier inference",None),
("metr_th2_figure2","https://metr.org/assets/images/q4-2026-capability-update/e6c81d87071da1c5.json","json",15_000_000,"Published figure data; exact figure/protocol review required",None),
("metr_horizon_11_runs","https://raw.githubusercontent.com/METR/eval-analysis-public/52cb829c7a2efb2d659285c4b1768d191d97f8d2/reports/time-horizon-1-1/data/raw/runs.jsonl","jsonl",25_000_000,"Published historical analysis data; repository rights review required",None),
)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def check(p,k):
    n=p.stat().st_size
    if n==0:raise ValueError("EMPTY")
    if k=="pdf":
        with p.open("rb") as f:
            if f.read(5)!=b"%PDF-":raise ValueError("PDF_MAGIC")
        return {"format_check":"PDF_HEADER_ONLY"}
    if k=="parquet":
        with p.open("rb") as f:
            if f.read(4)!=b"PAR1":raise ValueError("PARQUET_MAGIC")
            f.seek(-4,2)
            if f.read()!=b"PAR1":raise ValueError("PARQUET_FOOTER")
        return {"format_check":"PARQUET_MAGIC_ONLY"}
    if k=="csv":
        with p.open(encoding="utf-8-sig",newline="") as f:
            reader=csv.reader(f);header=next(reader)
            if len(header)<2 or len(set(header))!=len(header):raise ValueError("CSV_HEADER")
            n=0
            for row in reader:
                if len(row)!=len(header):raise ValueError("CSV_WIDTH")
                n+=1
            if not n:raise ValueError("CSV_NO_ROWS")
        return {"rows":n,"columns":header}
    if k=="json":
        v=json.loads(p.read_bytes())
        if not isinstance(v,(dict,list)) or not v:raise ValueError("JSON_EMPTY")
        return {"format_check":"JSON_PARSED"}
    if k=="jsonl":
        with p.open(encoding="utf-8") as f:
            n=sum(isinstance(json.loads(s),dict) for s in f if s.strip())
        if not n:raise ValueError("JSONL_EMPTY")
        return {"rows":n,"format_check":"JSONL_PARSED"}
    s=p.read_text(encoding="utf-8")
    if k=="html":
        if "<html" not in s.lower() or "<title" not in s.lower():raise ValueError("HTML_FORMAT")
        if "captcha" in s[:2000].lower():raise ValueError("CHALLENGE")
    elif s.lstrip().startswith(("<","version https://git-lfs")):raise ValueError("TEXT_FORMAT")
    return {"format_check":"TEXT_ONLY"}
def main():
    a=argparse.ArgumentParser();a.add_argument("--out",required=True);p=Path(a.parse_args().out)
    p.mkdir(mode=0o700,parents=True,exist_ok=False);rows=[]
    for ident,url,kind,cap,rights,pin in SOURCES:
        r={"id":ident,"url":url,"rights":rights,"publication":"BLOCK_PUBLICATION","requested_at":datetime.now(timezone.utc).isoformat()}
        f=p/(ident+"."+kind)
        try:
            subprocess.run(["curl","--fail","--silent","--show-error","--location","--proto","=https","--proto-redir","=https","--max-redirs","8","--connect-timeout","12","--max-time","120","--max-filesize",str(cap),"--output",str(f),url],check=True,capture_output=True,timeout=130)
            if f.stat().st_size>cap:raise ValueError("SIZE_CAP")
            r.update(check(f,kind));h=sha(f)
            if pin and h!=pin:raise ValueError("PUBLISHER_PIN")
            r.update(sha256=h,bytes=f.stat().st_size,file=f.name,status="ACQUIRED_FORMAT_CHECKED")
            if f.stat().st_size>95_000_000:
                z=p/(ident+"_lossless.zip")
                with zipfile.ZipFile(z,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:out.write(f,f.name)
                if z.stat().st_size>100_000_000:raise ValueError("COMPRESSED_CAP")
                with zipfile.ZipFile(z) as a:
                    with a.open(f.name) as src:
                        if hashlib.file_digest(src,"sha256").hexdigest()!=h:raise ValueError("ZIP_ROUNDTRIP")
                r.update(storage_file=z.name,storage_bytes=z.stat().st_size,storage_sha256=sha(z),member=f.name);f.unlink()
        except Exception as e:
            f.unlink(missing_ok=True)
            (p/(ident+"_lossless.zip")).unlink(missing_ok=True)
            r={"id":ident,"url":url,"rights":rights,"publication":"BLOCK_PUBLICATION","status":"BLOCKED","reason":type(e).__name__+":"+str(getattr(e,"returncode",""))+":"+str(e)[:160]}
        rows.append(r);print(ident,r["status"],r.get("bytes",0),flush=True)
    (p/"manifest.json").write_text(json.dumps({"scope":"L01 second scoped candidate originals; no admission","assets":rows},indent=2)+"\n")
    if not any(r["status"]=="ACQUIRED_FORMAT_CHECKED" for r in rows):raise SystemExit("No usable download")
if __name__=="__main__":main()
