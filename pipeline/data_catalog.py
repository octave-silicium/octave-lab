"""Private DATA-002 metadata projection into the existing DATA-VAULT.
No raw bytes, admission, promotion, or release authorization are granted here.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

HEX = re.compile(r"[0-9a-f]{64}")
DS = re.compile(r"DS-\d{3}")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def validate(raw, expected):
    require(isinstance(expected, str) and HEX.fullmatch(expected), "EXPECTED_SHA256")
    require(hashlib.sha256(raw).hexdigest() == expected, "CATALOG_DIGEST")
    data = json.loads(raw)
    require(data["schema"] == "DATA-002-private-projection-v1", "SCHEMA")
    require(data["new_admission"] is False and data["publication_authorized"] is False, "AUTHORIZATION")
    require(HEX.fullmatch(data["recovery_receipt_sha256"]), "RECOVERY_RECEIPT")
    sources = data["sources"]
    ids = {x["id"] for x in sources}
    require(len(ids) == len(sources) and all(DS.fullmatch(x) for x in ids), "SOURCE_IDS")
    historical = data["historical_source_ids"]
    additional = data.get("additional_source_ids", [])
    require(isinstance(historical, list) and isinstance(additional, list), "SOURCE_GROUPS")
    require(all(isinstance(x, str) and DS.fullmatch(x) for x in historical + additional), "SOURCE_GROUP_IDS")
    require(len(historical) == len(set(historical)) and len(additional) == len(set(additional)), "SOURCE_GROUP_DUPLICATE")
    require(not set(historical) & set(additional), "SOURCE_GROUP_OVERLAP")
    require(ids == set(historical) | set(additional), "SOURCE_COVERAGE")
    assets = data["assets"]
    keys = {x["id"] for x in assets}
    require(len(keys) == len(assets), "ASSET_IDS")
    required = data.get("required_stored_assets", [])
    require(isinstance(required,list) and all(isinstance(x,str) for x in required), "REQUIRED_ASSETS")
    require(len(required)==len(set(required)) and set(required)<=keys,"REQUIRED_ASSETS")
    prior=data.get("previous_projection_sha256")
    require(prior is None or HEX.fullmatch(prior),"PREDECESSOR_DIGEST")
    sizes = {}
    for a in assets:
        require(isinstance(a["id"], str) and a["id"] and a["state"] and a["evidence"], "ASSET_METADATA")
        require(a["source_id"] is None or a["source_id"] in ids, "SOURCE_LINK")
        require(a["publication"] == "NO_NEW_AUTHORIZATION", "RELEASE")
        require(a["new_admission"] is False, "ADMISSION")
        h = a["sha256"]
        size = a["bytes"]
        require(h is None or HEX.fullmatch(h), "ASSET_HASH")
        require(size is None or (type(size) is int and size > 0), "ASSET_SIZE")
        if h and size:
            require(h not in sizes or sizes[h] == size, "HASH_SIZE_CONFLICT")
            sizes[h] = size
        require(a["hash_evidence"] in ("HISTORICAL_RECEIPT", "EXPECTED_ONLY", "UNKNOWN"), "HASH_EVIDENCE")
        require((h is None) == (a["hash_evidence"] == "UNKNOWN"), "HASH_STATE")
        require(a["storage"] in ("RECEIPT_REFERENCE", "EXTERNAL_REFERENCE", "HISTORICAL_GIT_REFERENCE", "MISSING_REFERENCE"), "STORAGE")
        if a['id'] in required:
            require(h is not None and size is not None, "REQUIRED_ASSET_UNPINNED")
    return data


TABLES = (
    "CREATE TABLE IF NOT EXISTS catalog_import(digest TEXT PRIMARY KEY, receipt_sha TEXT NOT NULL, payload TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS catalog_source(digest TEXT NOT NULL REFERENCES catalog_import(digest), source_id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(digest,source_id))",
    "CREATE TABLE IF NOT EXISTS catalog_asset(digest TEXT NOT NULL REFERENCES catalog_import(digest), asset_id TEXT NOT NULL, source_id TEXT, sha TEXT, size INTEGER, state TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(digest,asset_id), FOREIGN KEY(digest,source_id) REFERENCES catalog_source(digest,source_id))",
)


def install(vault, raw, expected):
    """Use Vault.txn and its private database, without touching active/candidate/object."""
    data = validate(raw, expected)
    with vault.txn():
        existing = {r[0] for r in vault.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require({"object", "candidate", "active", "event"} <= existing, "EXISTING_VAULT_SCHEMA_REQUIRED")
        for sql in TABLES:
            vault.db.execute(sql)
        vault.db.execute("INSERT OR IGNORE INTO catalog_import VALUES(?,?,?)", (expected, data["recovery_receipt_sha256"], raw.decode("utf-8")))
        for row in data["sources"]:
            vault.db.execute("INSERT OR IGNORE INTO catalog_source VALUES(?,?,?)", (expected, row["id"], dump(row)))
        for a in data["assets"]:
            vault.db.execute("INSERT OR IGNORE INTO catalog_asset VALUES(?,?,?,?,?,?,?)", (expected, a["id"], a["source_id"], a["sha256"], a["bytes"], a["state"], dump(a)))
        require(vault.db.execute("SELECT payload FROM catalog_import WHERE digest=?", (expected,)).fetchone()[0] == raw.decode("utf-8"), "IMPORT_CONFLICT")
        source_rows = {r[0]:r[1] for r in vault.db.execute("SELECT source_id,payload FROM catalog_source WHERE digest=?", (expected,))}
        asset_rows = {r[0]:tuple(r[1:]) for r in vault.db.execute("SELECT asset_id,source_id,sha,size,state,payload FROM catalog_asset WHERE digest=?", (expected,))}
        require(source_rows == {x["id"]:dump(x) for x in data["sources"]}, "SOURCE_READBACK")
        require(asset_rows == {x["id"]:(x["source_id"],x["sha256"],x["bytes"],x["state"],dump(x)) for x in data["assets"]}, "ASSET_READBACK")
    return {"digest":expected,"sources":len(source_rows),"assets":len(asset_rows),"new_admission":False,"publication_authorized":False}


# Storage bindings extend the existing catalog and Vault.object table. A metadata
# head is not a source promotion, an admission decision or a publication grant.
import io
import os
import sqlite3
import zipfile
from contextlib import contextmanager
from .data_vault import MAX_BYTES, ROOT

STORAGE_TABLES = (
    "CREATE TABLE IF NOT EXISTS catalog_storage(digest TEXT NOT NULL, asset_id TEXT NOT NULL, object_sha TEXT NOT NULL REFERENCES object(sha), member TEXT, PRIMARY KEY(digest,asset_id), FOREIGN KEY(digest,asset_id) REFERENCES catalog_asset(digest,asset_id))",
    "CREATE TABLE IF NOT EXISTS catalog_head(slot INTEGER PRIMARY KEY CHECK(slot=1), digest TEXT NOT NULL REFERENCES catalog_import(digest))",
)


def init_storage(vault):
    with vault.txn():
        for sql in STORAGE_TABLES:
            vault.db.execute(sql)


def asset(vault, digest, asset_id):
    r = vault.db.execute("SELECT payload FROM catalog_asset WHERE digest=? AND asset_id=?", (digest, asset_id)).fetchone()
    require(r is not None, "UNKNOWN_ASSET")
    a = json.loads(r[0])
    require(a['sha256'] is not None and type(a['bytes']) is int and a['bytes'] > 0, "UNPINNED_ASSET")
    return a


def identity(raw, a):
    require(len(raw) == a['bytes'] and hashlib.sha256(raw).hexdigest() == a['sha256'], "ASSET_INTEGRITY")


def object_bytes(vault, digest):
    r = vault.db.execute("SELECT raw,size FROM object WHERE sha=?", (digest,)).fetchone()
    require(r is not None and len(r[0]) == r[1] and hashlib.sha256(r[0]).hexdigest() == digest, "OBJECT_INTEGRITY")
    return r[0]


def _bind(vault, digest, asset_id, object_sha, member):
    vault.db.execute("INSERT OR IGNORE INTO catalog_storage VALUES(?,?,?,?)", (digest, asset_id, object_sha, member))
    r = vault.db.execute("SELECT object_sha,member FROM catalog_storage WHERE digest=? AND asset_id=?", (digest, asset_id)).fetchone()
    require(r is not None and tuple(r) == (object_sha,member), "STORAGE_BINDING_CONFLICT")


def archive(vault, digest, asset_id, raw):
    """Store exact archival bytes without creating an analytical candidate."""
    a = asset(vault, digest, asset_id)
    require(isinstance(raw,bytes) and 0 < len(raw) <= MAX_BYTES, "ARCHIVE_SIZE")
    identity(raw, a)
    init_storage(vault)
    with vault.txn():
        vault.db.execute("INSERT OR IGNORE INTO object VALUES(?,?,?)", (a['sha256'], len(raw), raw))
        require(object_bytes(vault, a['sha256']) == raw, "OBJECT_CONFLICT")
        _bind(vault, digest, asset_id, a['sha256'], None)
    return a['sha256']


@contextmanager
def _member(raw, name, size):
    require(isinstance(name,str) and name and '\\' not in name and not name.startswith('/') and all(p not in ('','.','..') for p in name.split('/')), "MEMBER_NAME")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = [i for i in z.infolist() if i.filename == name]
        require(len(infos)==1 and not infos[0].is_dir() and infos[0].file_size==size, "ZIP_MEMBER_IDENTITY")
        with z.open(infos[0]) as f:
            yield f


def _stream_check(f, a, output=None):
    h=hashlib.sha256(); n=0
    while True:
        part=f.read(1024*1024)
        if not part: break
        n+=len(part)
        require(n<=a['bytes'], "MEMBER_SIZE")
        h.update(part)
        if output is not None: output.write(part)
    require(n==a['bytes'] and h.hexdigest()==a['sha256'], "MEMBER_INTEGRITY")


def bind_member(vault, digest, asset_id, parent_id, name):
    a=asset(vault,digest,asset_id); parent=asset(vault,digest,parent_id)
    raw=object_bytes(vault,parent['sha256']); identity(raw,parent)
    with _member(raw,name,a['bytes']) as f: _stream_check(f,a)
    init_storage(vault)
    with vault.txn():
        r=vault.db.execute("SELECT object_sha,member FROM catalog_storage WHERE digest=? AND asset_id=?",(digest,parent_id)).fetchone()
        require(r is not None and tuple(r)==(parent['sha256'],None),"PARENT_NOT_ARCHIVED")
        _bind(vault,digest,asset_id,parent['sha256'],name)


@contextmanager
def _stream(vault,digest,asset_id):
    a=asset(vault,digest,asset_id)
    r=vault.db.execute("SELECT object_sha,member FROM catalog_storage WHERE digest=? AND asset_id=?",(digest,asset_id)).fetchone()
    require(r is not None,"ASSET_NOT_STORED")
    raw=object_bytes(vault,r[0])
    if r[1] is None:
        identity(raw,a)
        with io.BytesIO(raw) as f: yield f,a
    else:
        with _member(raw,r[1],a['bytes']) as f: yield f,a


def extract(vault,digest,asset_id,destination):
    """Write a verified asset into a new private file, including large ZIP members."""
    p=Path(destination).expanduser().absolute(); parent=p.parent.resolve()
    require(parent!=ROOT and ROOT not in parent.parents and parent.is_dir(),"PRIVATE_DESTINATION")
    require(os.name!='posix' or not parent.stat().st_mode & 0o077,"PRIVATE_DESTINATION_PERMISSIONS")
    require(not p.exists() and not p.is_symlink(),"DESTINATION_EXISTS")
    fd=os.open(parent/p.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'wb') as out, _stream(vault,digest,asset_id) as (f,a):
            _stream_check(f,a,out); out.flush(); os.fsync(out.fileno())
    except BaseException:
        (parent/p.name).unlink(missing_ok=True); raise
    return {'sha256':a['sha256'],'bytes':a['bytes'],'publication':'BLOCK_PUBLICATION'}


def read_asset(vault,digest,asset_id):
    a=asset(vault,digest,asset_id)
    require(a['bytes']<=MAX_BYTES,"USE_STREAMING_EXTRACTION")
    out=io.BytesIO()
    with _stream(vault,digest,asset_id) as (f,a): _stream_check(f,a,out)
    return out.getvalue()


def verify_storage(vault,digest):
    init_storage(vault)
    row=vault.db.execute("SELECT payload FROM catalog_import WHERE digest=?",(digest,)).fetchone()
    require(row is not None,"UNKNOWN_CATALOG")
    data=validate(row[0].encode('utf-8'),digest)
    ids=[r[0] for r in vault.db.execute("SELECT asset_id FROM catalog_storage WHERE digest=? ORDER BY asset_id",(digest,))]
    required=set(data.get('required_stored_assets',[]))
    require(required<=set(ids),"REQUIRED_ASSET_NOT_STORED")
    for i in ids:
        with _stream(vault,digest,i) as (f,a): _stream_check(f,a)
    return {'digest':digest,'stored_references':len(ids),'required_stored':len(required),'objects':vault.verify()['objects'],'publication':'BLOCK_PUBLICATION'}


def current(vault):
    init_storage(vault)
    r=vault.db.execute("SELECT digest FROM catalog_head WHERE slot=1").fetchone()
    return r[0] if r else None


def set_head(vault,digest,expected):
    init_storage(vault)
    result=verify_storage(vault,digest)
    with vault.txn():
        row=vault.db.execute("SELECT digest FROM catalog_head WHERE slot=1").fetchone()
        old=row[0] if row else None
        require(old==expected,"CATALOG_HEAD_CONFLICT")
        data=json.loads(vault.db.execute("SELECT payload FROM catalog_import WHERE digest=?",(digest,)).fetchone()[0])
        if old is not None and old!=digest:
            prev=json.loads(vault.db.execute("SELECT payload FROM catalog_import WHERE digest=?",(old,)).fetchone()[0])
            require(data.get('previous_projection_sha256')==old,"CATALOG_PREDECESSOR")
            require(set(prev['historical_source_ids'])==set(data['historical_source_ids']),"HISTORICAL_SOURCE_OMISSION")
            require(set(prev.get('additional_source_ids',[]))<=set(data.get('additional_source_ids',[])),"ADDITIONAL_SOURCE_OMISSION")
            require({a['id'] for a in prev['assets']}<={a['id'] for a in data['assets']},"HISTORICAL_ASSET_OMISSION")
        vault.db.execute("INSERT INTO catalog_head VALUES(1,?) ON CONFLICT(slot) DO UPDATE SET digest=excluded.digest",(digest,))
    return {**result,'previous':old,'metadata_only':True}

def main():
    from .data_vault import Vault
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vault", required=True)
    p.add_argument("--catalog", required=True)
    p.add_argument("--sha256", required=True)
    args = p.parse_args()
    root = Path(args.vault).expanduser().resolve()
    require((root / "vault.sqlite").is_file(), "EXISTING_VAULT_REQUIRED")
    raw = Path(args.catalog).read_bytes()
    validate(raw, args.sha256)
    vault = Vault(root)
    try:
        print(json.dumps(install(vault, raw, args.sha256), sort_keys=True))
    finally:
        vault.close()


if __name__ == "__main__":
    main()
