import unittest, tempfile
from pathlib import Path
from euro_native_audit import pair_stats, key, endpoints, role, load, bilingual
class AuditTests(unittest.TestCase):
 def test_directed(self):
  p=pair_stats([('a','b'),('b','a'),('b','c'),('b','c'),('d','d')]);self.assertEqual((p['distinct'],p['duplicates'],p['reciprocal_directed_links'],p['self_links']),(4,1,3,1))
 def test_multiplicity(self):self.assertEqual(key([{'a':'x'},{'a':'x'}],'a')[('x',)],2)
 def test_orphan(self):self.assertEqual(endpoints([{'a':'x'},{'a':'z'}],'a',{'x'}),1)
 def test_roles(self):
  self.assertEqual(role('rome','rubrique_mobilite'),'DIRECTED_RANKED_MOBILITY_NOT_TRANSITION_PROBABILITY');self.assertEqual(role('fr','greenShareOcc'),'DERIVED_GREEN_SKILL_SHARE_NOT_TIME_SHARE');self.assertEqual(role('delta','/delta.csv'),'VERSION_CHANGE_LOG')
 def test_wrong_pin(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'x.zip';p.write_bytes(b'wrong')
   with self.assertRaisesRegex(ValueError,'ARCHIVE_PIN'):load(p,'fr')
if __name__=='__main__':unittest.main()
