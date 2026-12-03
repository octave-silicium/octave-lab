import copy
import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from pipeline.data_vault import Vault
from pipeline import data_catalog as cat, vault_ops


def sha(raw): return hashlib.sha256(raw).hexdigest()


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.v=Vault(self.path/'vault'); self.addCleanup(self.v.close)
        self.raw=b'fixture private bytes'; self.member=b'fixture member'
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z: z.writestr('folder/member',self.member)
        self.z=b.getvalue()
        def item(i,r):
            return {'id':i,'label':i,'sha256':sha(r),'bytes':len(r),'state':'PINNED','evidence':'fixture','source_id':'DS-001','storage':'RECEIPT_REFERENCE','hash_evidence':'HISTORICAL_RECEIPT','new_admission':False,'publication':'NO_NEW_AUTHORIZATION'}
        self.data={'schema':'DATA-002-private-projection-v1','recovery_receipt_sha256':'a'*64,'historical_source_ids':['DS-001'],'sources':[{'id':'DS-001'}],'assets':[item('raw',self.raw),item('zip',self.z),item('member',self.member)],'required_stored_assets':['raw','zip','member'],'new_admission':False,'publication_authorized':False}
        self.digest=self.install(self.data)
    def install(self,data):
        b=json.dumps(data,sort_keys=True).encode();h=sha(b);cat.install(self.v,b,h);return h
    def fill(self):
        cat.archive(self.v,self.digest,'raw',self.raw)
        cat.archive(self.v,self.digest,'zip',self.z)
        cat.bind_member(self.v,self.digest,'member','zip','folder/member')
    def test_roundtrip(self):
        self.fill();self.fill();r=cat.set_head(self.v,self.digest,None)
        self.assertEqual(r['stored_references'],3);self.assertEqual(r['objects'],2)
        self.assertEqual(cat.read_asset(self.v,self.digest,'raw'),self.raw)
        self.assertEqual(cat.read_asset(self.v,self.digest,'member'),self.member)
        self.assertEqual(cat.current(self.v),self.digest)
        self.assertEqual(self.v.verify()['active_sources'],0)
        self.assertEqual(self.v.db.execute('select count(*) from candidate').fetchone()[0],0)
    def test_required_storage(self):
        with self.assertRaisesRegex(ValueError,'REQUIRED_ASSET_NOT_STORED'):cat.set_head(self.v,self.digest,None)
        self.assertIsNone(cat.current(self.v))
    def test_corrupt_bytes(self):
        with self.assertRaisesRegex(ValueError,'ASSET_INTEGRITY'):cat.archive(self.v,self.digest,'raw',b'wrong')
        self.assertEqual(self.v.verify()['objects'],0)
    def test_wrong_member(self):
        cat.archive(self.v,self.digest,'zip',self.z)
        with self.assertRaisesRegex(ValueError,'ZIP_MEMBER_IDENTITY'):cat.bind_member(self.v,self.digest,'member','zip','wrong')
        with self.assertRaisesRegex(ValueError,'MEMBER_NAME'):cat.bind_member(self.v,self.digest,'member','zip','../member')
    def test_head_conflict(self):
        self.fill();cat.set_head(self.v,self.digest,None)
        with self.assertRaisesRegex(ValueError,'CATALOG_HEAD_CONFLICT'):cat.set_head(self.v,self.digest,None)
        other=copy.deepcopy(self.data);other['version']='different';other['required_stored_assets']=[]
        h=self.install(other)
        with self.assertRaisesRegex(ValueError,'CATALOG_PREDECESSOR'):cat.set_head(self.v,h,self.digest)
    def test_archive_version_preserved(self):
        self.fill();cat.set_head(self.v,self.digest,None)
        other=copy.deepcopy(self.data);other['previous_projection_sha256']=self.digest;other['version']=2;other['required_stored_assets']=[]
        h=self.install(other);cat.set_head(self.v,h,self.digest)
        self.assertEqual(cat.read_asset(self.v,self.digest,'member'),self.member)
        self.assertEqual(cat.current(self.v),h)
        self.assertEqual(self.v.db.execute('select count(*) from catalog_import').fetchone()[0],2)
    def test_omission(self):
        self.fill();cat.set_head(self.v,self.digest,None)
        other=copy.deepcopy(self.data);other['previous_projection_sha256']=self.digest;other['assets'].pop();other['required_stored_assets']=[]
        h=self.install(other)
        with self.assertRaisesRegex(ValueError,'HISTORICAL_ASSET_OMISSION'):cat.set_head(self.v,h,self.digest)
    def test_restore(self):
        self.fill();cat.set_head(self.v,self.digest,None)
        m=vault_ops.backup(self.v,self.path/'backup');vault_ops.restore(self.path/'backup',self.path/'restored',m['database_sha256'])
        restored=Vault(self.path/'restored')
        try:
            self.assertEqual(cat.current(restored),self.digest)
            self.assertEqual(cat.verify_storage(restored,self.digest)['stored_references'],3)
            p=self.path/'restored'/'member.bin';cat.extract(restored,self.digest,'member',p);self.assertEqual(p.read_bytes(),self.member)
            with self.assertRaisesRegex(ValueError,'DESTINATION_EXISTS'):cat.extract(restored,self.digest,'member',p)
        finally:restored.close()
    def test_unpinned_required(self):
        d=copy.deepcopy(self.data);d['assets'][0]['sha256']=None;d['assets'][0]['hash_evidence']='UNKNOWN'
        with self.assertRaisesRegex(ValueError,'REQUIRED_ASSET_UNPINNED'):self.install(d)
    def test_tampering(self):
        self.fill();self.v.db.execute('update object set raw=? where sha=?',(b'tampered',sha(self.raw)))
        with self.assertRaisesRegex(ValueError,'OBJECT_INTEGRITY'):cat.verify_storage(self.v,self.digest)


if __name__=='__main__':unittest.main()
