import copy, json, unittest, tempfile, hashlib
from pathlib import Path
from pipeline.data_vault import Vault
from pipeline import data_catalog as cat

class Extension(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.v=Vault(Path(self.tmp.name)/'vault');self.addCleanup(self.v.close)
        self.d={'schema':'DATA-002-private-projection-v1','recovery_receipt_sha256':'a'*64,'historical_source_ids':['DS-001'],'sources':[{'id':'DS-001'}],'assets':[],'required_stored_assets':[],'new_admission':False,'publication_authorized':False}
    def install(self,d):
        raw=json.dumps(d).encode();h=hashlib.sha256(raw).hexdigest();cat.install(self.v,raw,h);return h
    def expand(self):
        d=copy.deepcopy(self.d);d['additional_source_ids']=['DS-080'];d['sources'].append({'id':'DS-080'});return d
    def test_expansion(self):
        old=self.install(self.d);cat.set_head(self.v,old,None);d=self.expand();d['previous_projection_sha256']=old;h=self.install(d);cat.set_head(self.v,h,old);self.assertEqual(cat.current(self.v),h)
    def test_overlap(self):
        d=self.expand();d['additional_source_ids'].append('DS-001');self.assertRaisesRegex(ValueError,'SOURCE_GROUP_OVERLAP',self.install,d)
    def test_duplicate(self):
        d=self.expand();d['additional_source_ids'].append('DS-080');self.assertRaisesRegex(ValueError,'SOURCE_GROUP_DUPLICATE',self.install,d)
    def test_unregistered(self):
        d=self.expand();d['additional_source_ids']=[];self.assertRaisesRegex(ValueError,'SOURCE_COVERAGE',self.install,d)
    def test_cannot_drop_additional(self):
        old=self.install(self.d);cat.set_head(self.v,old,None);d=self.expand();d['previous_projection_sha256']=old;h=self.install(d);cat.set_head(self.v,h,old);later=copy.deepcopy(self.d);later['previous_projection_sha256']=h;q=self.install(later);self.assertRaisesRegex(ValueError,'ADDITIONAL_SOURCE_OMISSION',cat.set_head,self.v,q,h)
    def test_cannot_reclassify_historical(self):
        old=self.install(self.d);cat.set_head(self.v,old,None);d=self.expand();d['previous_projection_sha256']=old;d['historical_source_ids']=['DS-080'];d['additional_source_ids']=['DS-001'];h=self.install(d);self.assertRaisesRegex(ValueError,'HISTORICAL_SOURCE_OMISSION',cat.set_head,self.v,h,old)
if __name__=='__main__':unittest.main()
