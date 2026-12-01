import unittest
from pipeline.l01_usage_bridge import sha, usage_rows, summarize
ONET=b'O*NET-SOC Code,Task ID,Task\n15-1252.00,10,Write code\n15-1253.00,11,Test code\n'
HEAD=b'date_start,date_end,geo_id,geo_level,category_name,hierarchy_level,metric_id,value,node_name,node_external_id\n'
def row(i='10',text='Write code',v='12.5',geo='GLOBAL',metric='pct',level='0'):
    return f'2026-04-01,2026-05-01,{geo},global,onet,{level},{metric},{v},{text},{i}\n'.encode()
def run(raw,expected=None):return list(usage_rows(raw,expected or sha(raw),ONET,sha(ONET)))
class Bridge(unittest.TestCase):
    def test_exact(self):
        x=run(HEAD+row())[0];self.assertEqual(x['link_status'],'NATIVE_ID_AND_TEXT');self.assertEqual(x['matches'][0]['onet_soc'],'15-1252.00');self.assertEqual(x['capability_eligibility'],'NOT_ESTABLISHED')
    def test_normalize(self):self.assertEqual(run(HEAD+row(text='write  CODE'))[0]['link_status'],'NATIVE_ID_AND_TEXT')
    def test_unknown(self):self.assertEqual(run(HEAD+row(i='99'))[0]['matches'],[])
    def test_text_conflict(self):self.assertEqual(run(HEAD+row(text='Other task'))[0]['link_status'],'ID_TEXT_MISMATCH')
    def test_duplicate(self):self.assertRaisesRegex(ValueError,'USAGE_DUPLICATE',run,HEAD+row()+row())
    def test_scope(self):self.assertRaisesRegex(ValueError,'USAGE_SCOPE',run,HEAD+row(geo='FRA'))
    def test_nonfinite(self):self.assertRaisesRegex(ValueError,'USAGE_VALUE',run,HEAD+row(v='NaN'))
    def test_bad_percent(self):self.assertRaisesRegex(ValueError,'USAGE_PERCENT',run,HEAD+row(v='110'))
    def test_pin(self):self.assertRaisesRegex(ValueError,'USAGE_PIN',run,HEAD+row(),'0'*64)
    def test_exclude_nonleaf(self):self.assertEqual(run(HEAD+row(level='1')),[])
    def test_summary(self):
        s=summarize(run(HEAD+row()+row(i='99')));self.assertEqual(s['linked_task_ids'],1);self.assertEqual(s['unmatched_task_ids'],1);self.assertEqual(s['publication'],'BLOCK_PUBLICATION')
if __name__=='__main__':unittest.main()
