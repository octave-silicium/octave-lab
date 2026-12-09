"""Loopback HTTP composition and legacy reader import facade.

The reader lives in explorer_read; keep existing public Python names and CLI.
No new release or remote access capability.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
import json
import time
from . import semantic_v4 as v4
from .explorer_read import (
    ROOT, STATIC, VERSION, LABELS, DIM_LABELS, UNITS, WINDOWS,
    normalized, series_key, Explorer, LazyExplorer, archive_catalog, load_source,
)

def make_handler(explorer,private=None,work=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def send(self,status,data,typ):
            self.send_response(status)
            for k,v in {"Content-Type":typ,"Content-Length":str(len(data)),"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"}.items():
                self.send_header(k,v)
            self.end_headers()
            self.wfile.write(data)
        def j(self,status,d):
            self.send(status,json.dumps(d,ensure_ascii=False,separators=(",",":")).encode(),"application/json; charset=utf-8")
        def do_GET(self):
            if self.headers.get("Host","")!=f"127.0.0.1:{self.server.server_port}" or self.headers.get("Sec-Fetch-Site") not in (None,"none","same-origin"):
                return self.j(403,{"error":"Accès local uniquement."})
            if len(self.path)>8192:
                return self.j(400,{"error":"Requête trop longue."})
            try:
                u=urlsplit(self.path)
                if u.path in {"/","/app.js","/style.css"}:
                    name={"/":"index.html","/app.js":"app.js","/style.css":"style.css"}[u.path]
                    typ={"index.html":"text/html; charset=utf-8","app.js":"text/javascript; charset=utf-8","style.css":"text/css; charset=utf-8"}[name]
                    return self.send(200,(STATIC/name).read_bytes(),typ)
                q=parse_qs(u.query,keep_blank_values=True,max_num_fields=12)
                if any(len(v)!=1 for v in q.values()):
                    raise ValueError("DUPLICATE_PARAMETER")
                q={k:v[0] for k,v in q.items()}
                if u.path in {"/work","/work.js","/work.css"}:
                    if work is None:return self.j(404,{"error":"Explorateur métiers non configuré."})
                    name={"/work":"work.html","/work.js":"work.js","/work.css":"work.css"}[u.path]
                    typ={"work.html":"text/html; charset=utf-8","work.js":"text/javascript; charset=utf-8","work.css":"text/css; charset=utf-8"}[name]
                    return self.send(200,(STATIC/name).read_bytes(),typ)
                if u.path.startswith("/api/work/"):
                    if work is None:return self.j(404,{"error":"Explorateur métiers non configuré."})
                    return self.j(200,work.dispatch(u.path,q))
                if u.path.startswith("/api/private/"):
                    if private is None:return self.j(404,{"error":"Ressource privée non configurée."})
                    return self.j(200,private.dispatch(u.path,q))
                if u.path=="/api/sources" and not q:
                    return self.j(200,{"version":VERSION,"sources":explorer.sources(),"mode":"LOCAL_INTERNAL","labels":DIM_LABELS})
                if u.path=="/api/discover" and set(q)<={"source","filters","q"}:
                    return self.j(200,explorer.discover(q["source"],json.loads(q.get("filters","{}")),q.get("q","")))
                if u.path=="/api/suggestions" and set(q)<={"source","id","start","end"}:
                    return self.j(200,explorer.suggestions(q["source"],q["id"],q.get("start") or None,q.get("end") or None))
                if u.path=="/api/compare" and set(q)=={"source","id","start","end"}:
                    return self.j(200,explorer.comparison(q["source"],q["id"],q["start"],q["end"]))
                if u.path=="/api/series" and set(q)<={"source","id","start","end","offset"}:
                    return self.j(200,explorer.detail(q["source"],q["id"],q.get("start") or None,q.get("end") or None,int(q.get("offset","0"))))
                if u.path=="/api/restore" and set(q)=={"source","id","sha","start","end"} and isinstance(explorer,LazyExplorer):
                    return self.j(200,explorer.restore(q["source"],q["id"],q["sha"],q["start"] or None,q["end"] or None))
                if u.path=="/api/point" and set(q)=={"source","id","period"}:
                    return self.j(200,explorer.point(q["source"],q["id"],q["period"]))
                return self.j(404,{"error":"Ressource inconnue ou non autorisée."})
            except (ValueError,KeyError,TypeError):
                return self.j(400,{"error":"Sélection incompatible. Vérifier les filtres et la période."})
            except (BrokenPipeError,ConnectionResetError):
                return
            except Exception:
                return self.j(500,{"error":"Lecture indisponible. Aucune donnée de remplacement."})
    return Handler

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--live",action="store_true")
    ap.add_argument("--port",type=int,default=8765)
    ap.add_argument("--vault",help="Use only approved vault snapshots, pinned for this process")
    ap.add_argument("--work-manifest",help="Local pinned O*NET/ROME files manifest; optional ESCO private snapshot")
    ap.add_argument("--private-db")
    ap.add_argument("--private-sha")
    args=ap.parse_args()
    if bool(args.private_db)!=bool(args.private_sha):ap.error("--private-db and --private-sha must be supplied together")
    if args.vault and args.live:ap.error("--vault and --live are mutually exclusive")
    private=None
    if args.private_db:
        from .private_api import PrivateRoutes
        private=PrivateRoutes(args.private_db,args.private_sha)
    t=time.perf_counter()
    if args.vault:
        from .active_catalog import VaultExplorer
        explorer=VaultExplorer(args.vault)
    else:explorer=LazyExplorer(live=args.live)
    work=None
    if args.work_manifest:
        from .work_explorer import WorkExplorer,read_pinned
        from . import work_graph,rome_graph
        from .private_lot import PrivateLot
        m=json.loads(Path(args.work_manifest).read_text())
        onet=None;rome=None;esco=None
        if "onet" in m:
            onet=work_graph.build(lambda name:read_pinned(m["onet"][name]["path"],m["onet"][name]["sha256"]))
        if "rome" in m:rome=rome_graph.load(read_pinned(m["rome"]["path"],m["rome"]["sha256"]))
        if "esco" in m:esco=PrivateLot(m["esco"]["path"],m["esco"]["sha256"],cross_thread=True)
        ratings=None
        if "ratings" in m:
            if onet is None:raise ValueError("RATINGS_REQUIRE_ONET")
            from .task_ratings import Ratings
            r=m["ratings"]
            ratings=Ratings(onet,read_pinned(r["task_ratings"]["path"],r["task_ratings"]["sha256"]),read_pinned(r["task_categories"]["path"],r["task_categories"]["sha256"]))
        technology=None
        if "technology_context" in m:
            from .l01_context_bridge import ContextBridge
            technology=ContextBridge.from_manifest(onet,m["technology_context"])
        native_context=None
        if "native_context" in m:
            if rome is None or esco is None:raise ValueError("NATIVE_CONTEXT_REQUIRES_ROME_ESCO")
            from .native_work_context import NativeWorkContext
            native_context=NativeWorkContext.from_manifest(m["native_context"],rome=rome,esco=esco)
        fap_matrices=None
        if "fap_matrices" in m:
            if esco is None:raise ValueError("MATRIX_REQUIRES_G2_SNAPSHOT")
            from .fap_matrices import FapMatrices
            fap_matrices=FapMatrices.from_manifest(m["fap_matrices"],esco)
        onet_dimensions=None
        if "onet_dimensions" in m:
            if onet is None:raise ValueError("DIMENSIONS_REQUIRE_ONET")
            from .onet_dimension_view import DimensionView
            d=m["onet_dimensions"]
            if not isinstance(d,dict) or set(d)!={"path","sha256"}:raise ValueError("DIMENSION_MANIFEST")
            onet_dimensions=DimensionView.from_archive(onet,d["path"],d["sha256"])
        native_relations=None
        if "native_relations" in m:
            if rome is None or esco is None or native_context is None:raise ValueError("NATIVE_RELATIONS_REQUIRE_ROME_ESCO_CONTEXT")
            from .native_relation_view import NativeRelationView
            native_relations=NativeRelationView.from_manifest(m["native_relations"],esco,native_context,rome)
        work=WorkExplorer(onet,rome,esco,ratings,technology=technology,native_context=native_context,fap_matrices=fap_matrices,onet_dimensions=onet_dimensions,native_relations=native_relations)
    server=ThreadingHTTPServer(("127.0.0.1",args.port),make_handler(explorer,private,work))
    print(f"Octave Lab local : http://127.0.0.1:{server.server_port} | prêt en {time.perf_counter()-t:.2f}s",flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if private:private.close()
        if work:work.close()

if __name__=="__main__":
    main()
