"""Bounded one-time acquisition of public crosswalk originals; no publication or admission."""
import argparse,csv,hashlib,io,json,subprocess,zipfile
from pathlib import Path
from datetime import datetime,timezone
SOURCES=(
("onet_esco_xlsx","https://www.onetcenter.org/crosswalks/esco/ESCO_to_ONET-SOC.xlsx","xlsx"),
("esco_onet_csv","https://esco.ec.europa.eu/system/files/2023-08/ONET_%28Occupations%29_0_updated.csv","csv"),
("eures_fr_109","https://esco.ec.europa.eu/system/files/2025-12/EURESmapping_occs_FR.csv","csv"),
("eures_fr_11","https://esco.ec.europa.eu/system/files/2024-10/EURESmapping_occs_FR_v1.1.csv","csv"),
("naf_rev2_2025","https://www.insee.fr/fr/statistiques/fichier/8617910/Correspondances_NAFrev2-NAF2025.xlsx","xlsx"),
("naf_2025_rev2","https://www.insee.fr/fr/statistiques/fichier/8617910/Correspondances_inversees_NAF2025-NAFrev2.xlsx","xlsx"),
("esco_nace21","https://esco.ec.europa.eu/system/files/2026-02/ESCO-NACE%20rev.%202.1%20crosswalk.xlsx","xlsx"),
("esco_nace_report","https://esco.ec.europa.eu/system/files/2025-12/ESCO-NACE_mapping_technical_report.docx","docx"),
("onet_esco_report","https://esco.ec.europa.eu/system/files/2022-12/ONET%20ESCO%20Technical%20Report.pdf","pdf"),
)
def inspect(raw,kind):
    if not raw or len(raw)>25_000_000:raise ValueError("SIZE")
    if kind in ("xlsx","docx"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(set(z.namelist()))!=len(z.namelist()) or sum(i.file_size for i in z.infolist())>250_000_000 or z.testzip() is not None:raise ValueError("CONTAINER")
            required={"[Content_Types].xml","xl/workbook.xml" if kind=="xlsx" else "word/document.xml"}
            if not required<=set(z.namelist()):raise ValueError("FORMAT")
            return "ZIP_FORMAT_CHECKED"
    if kind=="pdf":
        if not raw.startswith(b"%PDF-"):raise ValueError("FORMAT")
        return "PDF_HEADER_ONLY"
    for enc in ("utf-8-sig","utf-16","cp1252"):
        try:s=raw.decode(enc);break
        except UnicodeError:continue
    else:raise ValueError("ENCODING")
    if s.lstrip().startswith("<"):raise ValueError("HTML")
    dialect=csv.Sniffer().sniff(s[:65536],delimiters=",;\t|")
    rows=list(csv.reader(io.StringIO(s,newline=""),dialect))
    if len(rows)<2 or len(rows[0])<2:raise ValueError("CSV")
    return "CSV_FORMAT_CHECKED"
def main():
    a=argparse.ArgumentParser();a.add_argument("--out",required=True);p=Path(a.parse_args().out);p.mkdir(mode=0o700,parents=True,exist_ok=False);assets=[]
    for ident,url,kind in SOURCES:
        r={"id":ident,"url":url,"publication":"BLOCK_PUBLICATION","requested_at":datetime.now(timezone.utc).isoformat()};f=p/(ident+"."+kind)
        try:
            subprocess.run(["curl","--fail","--silent","--show-error","--location","--proto","=https","--proto-redir","=https","--max-redirs","5","--connect-timeout","8","--max-time","25","--max-filesize","25000000","--output",str(f),url],check=True,capture_output=True,timeout=30)
            raw=f.read_bytes();r.update(format=inspect(raw,kind),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),file=f.name,status="ACQUIRED_FORMAT_CHECKED")
        except Exception as e:
            f.unlink(missing_ok=True);r.update(status="BLOCKED",reason=type(e).__name__+":"+str(getattr(e,"returncode","")))
        assets.append(r);print(ident,r["status"],r.get("bytes",0),flush=True)
    (p/"manifest.json").write_text(json.dumps({"scope":"one-time public original crosswalk acquisition; rights and version review open","assets":assets},indent=2)+"\n")
if __name__=="__main__":main()
