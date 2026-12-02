import hashlib, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from pipeline import work_graph as wg

class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'native.zip'
        self.data={name:(name+'\n').encode() for name in wg.FILES}
        self.pins={k:hashlib.sha256(v).hexdigest() for k,v in self.data.items()}
    def write(self, version='31.0',missing=None):
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr('db_31_0_csv/Read Me.txt','O*NET '+version+' Database\n')
            for k,v in self.data.items():
                if k!=missing:z.writestr('db_31_0_csv/'+k+'.csv',v)
    def test_pinned_bytes_reuse_existing_builder(self):
        self.write()
        def fake(fetcher,strict):
            self.assertTrue(strict);return {k:fetcher(k) for k in wg.FILES}
        with patch.object(wg,'build',side_effect=fake):self.assertEqual(wg.build_from_archive(self.path,self.pins),self.data)
    def test_missing_pin(self):
        self.write();p=self.pins.copy();p.pop('task_statements')
        with self.assertRaisesRegex(ValueError,'ARCHIVE_PINS'):wg.build_from_archive(self.path,p)
    def test_mismatch(self):
        self.write();p=self.pins.copy();p['task_statements']='0'*64
        def fake(fetcher,strict):return fetcher('task_statements')
        with patch.object(wg,'build',side_effect=fake):
            with self.assertRaisesRegex(ValueError,'ARCHIVE_PIN_MISMATCH'):wg.build_from_archive(self.path,p)
    def test_wrong_version(self):
        self.write('30.0')
        with self.assertRaisesRegex(ValueError,'ARCHIVE_VERSION'):wg.build_from_archive(self.path,self.pins)
    def test_missing_member(self):
        self.write(missing='task_statements')
        def fake(fetcher,strict):return fetcher('task_statements')
        with patch.object(wg,'build',side_effect=fake):
            with self.assertRaises(KeyError):wg.build_from_archive(self.path,self.pins)
