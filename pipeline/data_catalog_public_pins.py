"""Rehydrate the already archived public source vintages, not a new collector."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from . import data_observatory as obs
from .data_vault import Vault, MAX_BYTES, ROOT

PINNED = {
    'indeed_national_total_daily': 'snapshots/indeed-fr/2026-11/indeed_fr_national_ab1873dd2cef.csv',
    'indeed_sector_total_daily': 'snapshots/indeed-fr/2026-11/indeed_fr_sector_9d7ce5aecd82.csv',
    'dares_offers_monthly': 'snapshots/dares-ft-monthly/2026-11/dares_ft_monthly_1ea5f3f5a0de.csv.gz',
    'insee_employment': 'snapshots/insee-sector/2026-11/insee_sector_a13c18d4fd17.xlsx',
}


def load(root=ROOT):
    root=Path(root).resolve()
    specs={s['id']:s for s in obs.read_registry()}
    for key,name in PINNED.items():
        path=root/name
        raw=path.read_bytes()
        if key=='dares_offers_monthly':
            if hashlib.sha256(raw).hexdigest()!='8a67a5133d8dfa6afbffbffd53a49f9ccb9fdb43de1ae6462c90d222196fe9b3':
                raise ValueError('COMPRESSED_PIN')
            with gzip.open(path,'rb') as f: raw=f.read(MAX_BYTES+1)
        spec=specs[key]
        if not 0<len(raw)<=MAX_BYTES or hashlib.sha256(raw).hexdigest()!=spec['baseline_sha256']:
            raise ValueError('HISTORICAL_PIN:'+key)
        yield spec,raw


def stage(vault,root=ROOT):
    result=[]
    for spec,raw in load(root):
        r=vault.stage(spec,raw)
        if r['status'] not in {'STAGED','ALREADY_STAGED','UNCHANGED_ACTIVE'} or r['validation_scope']!='SOURCE_NATIVE':
            raise ValueError('NATIVE_VALIDATION:'+spec['id'])
        result.append(r)
    return {'sources':result,'publication':'BLOCK_PUBLICATION','automatic_promotion':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--vault',required=True);p.add_argument('--source-root',default=str(ROOT));a=p.parse_args()
    v=Vault(a.vault)
    try: print(json.dumps(stage(v,a.source_root),indent=2))
    finally:v.close()


if __name__=='__main__':main()
