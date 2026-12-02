import unittest, copy
from pipeline.onet_dimensions import *
class Dimensions(unittest.TestCase):
    def test_inventory(self):self.assertEqual(len(KEYS),45);self.assertEqual(set(KEYS),set(ROLES))
    def test_status(self):
        self.assertEqual(status({'Data Value':'0','Recommend Suppress':'N'}),'DESCRIPTIVE_ONLY')
        self.assertEqual(status({'Data Value':'3','Recommend Suppress':'Y'}),'WITHHELD_LOW_PRECISION')
        self.assertEqual(status({'Data Value':'3','Recommend Suppress':'N','Not Relevant':'Y'}),'NOT_RELEVANT')
        self.assertEqual(status({'Data Value':'3','Recommend Suppress':''}),'REVIEW_REQUIRED_FLAG_ABSENT')
        self.assertEqual(status({'Data Value':'3'}),'SOURCE_RATING_NO_PRECISION_FLAG')
        self.assertEqual(status({'Data Value':''}),'MISSING')
        self.assertEqual(status({'Data Value':'3','Recommend Suppress':'N'},True),'REVIEW_REQUIRED')
    def test_decimal(self):
        self.assertIsNone(decimal(''));self.assertEqual(decimal('0'),Decimal(0))
        with self.assertRaises(ValueError):decimal('NaN')
    def fixture(self):
        tables={n:[] for n in KEYS};m={n:{'sha256':'a'*64,'rows':0,'fields':[]} for n in KEYS}
        tables['occupation_data']=[{O:'code','Title':'title'}];tables['content_model_reference']=[{E:'e','Element Name':'element'}]
        tables['scales_reference']=[{S:'IM','Scale Name':'Importance','Minimum':'1','Maximum':'5'}]
        tables['abilities']=[{O:'code','Title':'title',E:'e','Element Name':'element',S:'IM','Scale Name':'Importance','Data Value':'3','Recommend Suppress':'N'}]
        for n in tables:m[n]['rows']=len(tables[n])
        return tables,m
    def test_native_scope(self):
        t,m=self.fixture();a=audit(t,m);p=occupation_profile(t,m,'code',a)
        self.assertEqual(p['occupation'],'onet:31.0:occupation:code');self.assertIsNone(p['task_time_weights']);self.assertIsNone(p['automation_score']);self.assertEqual(p['tables']['abilities']['records'][0]['row'],2)
    def test_refusal(self):
        for field,value,issue in [(O,'bad','UNKNOWN_OCCUPATION:'+O),(E,'bad','UNKNOWN_ELEMENT:'+E),('Data Value','6','OUTSIDE_NATIVE_SCALE'),('Recommend Suppress','X','UNKNOWN_FLAG:Recommend Suppress')]:
            with self.subTest(field=field):
                t,m=self.fixture();t['abilities'][0][field]=value;a=audit(t,m);self.assertEqual(a['tables']['abilities']['issues'][issue],1)
                with self.assertRaisesRegex(ValueError,'QUALIFICATION_REQUIRED'):occupation_profile(t,m,'code',a)
    def test_duplicate(self):
        t,m=self.fixture();t['abilities'].append(dict(t['abilities'][0]));a=audit(t,m);self.assertEqual(a['tables']['abilities']['issues']['DUPLICATE_CANDIDATE_KEY'],1)
    def test_missing_occupation(self):
        t,m=self.fixture();a=audit(t,m)
        with self.assertRaisesRegex(ValueError,'UNKNOWN_OCCUPATION'):occupation_profile(t,m,'other',a)
    def test_pin(self):
        import tempfile
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'bad');f.flush()
            with self.assertRaisesRegex(ValueError,'ARCHIVE_PIN'):read_archive(f.name,'0'*64)
