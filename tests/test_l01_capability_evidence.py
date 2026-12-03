import io,unittest
from unittest.mock import patch
from pipeline.l01_capability_evidence import robot_matrix,claude_usage_rows,usage_summary,ROBO_REPORT_SHA,sha
ONET=b'O*NET-SOC Code,Task ID,Task\n15-1252.00,10,Write code\n'
HEAD=b'date_start,date_end,geo_id,geo_level,category_name,hierarchy_level,metric_id,value,node_name,node_external_id\n'
def row(g='FRA',level='country',i='10',text='Write code',metric='pct',v='12.5'):
 return f'2026-04-01,2026-05-01,{g},{level},onet,0,{metric},{v},{text},{i}\n'.encode()
def run(raw,pin=None):return list(claude_usage_rows(io.BytesIO(raw),pin or sha(raw),ONET,sha(ONET)))
class Evidence(unittest.TestCase):
 def test_matrix(self):
  with patch('pipeline.l01_capability_evidence.sha',return_value=ROBO_REPORT_SHA):r=robot_matrix(b'fixture')
  self.assertEqual((len(r['rows']),r['attempts'],r['successes'],r['failures']),(66,330,148,182));self.assertEqual([x['successes'] for x in r['task_totals']],[36,4,0,49,34,25]);self.assertTrue(all(x['capability_eligibility']=='NOT_ESTABLISHED' for x in r['rows']))
 def test_report_pin(self):self.assertRaisesRegex(ValueError,'ROBO_REPORT_PIN',robot_matrix,b'wrong')
 def test_two_geos(self):
  r=usage_summary(run(HEAD+row()+row('GLOBAL','global')));self.assertEqual(r['FRA']['rows'],1);self.assertEqual(r['GLOBAL']['rows'],1)
 def test_unknown(self):self.assertEqual(run(HEAD+row(i='99'))[0]['link_status'],'UNKNOWN_TASK_ID')
 def test_text_conflict(self):self.assertEqual(run(HEAD+row(text='Other'))[0]['link_status'],'ID_TEXT_MISMATCH')
 def test_no_inferred_capability(self):self.assertEqual(run(HEAD+row())[0]['capability_eligibility'],'NOT_ESTABLISHED')
 def test_other_geo_excluded(self):self.assertEqual(run(HEAD+row('USA','country')),[])
 def test_scope(self):self.assertRaisesRegex(ValueError,'CLAUDE_GEO_SCOPE',run,HEAD+row(level='global'))
 def test_duplicates(self):self.assertRaisesRegex(ValueError,'CLAUDE_DUPLICATE',run,HEAD+row()+row())
 def test_pin(self):self.assertRaisesRegex(ValueError,'CLAUDE_PIN',run,HEAD+row(),'0'*64)
 def test_bad_percent(self):self.assertRaisesRegex(ValueError,'CLAUDE_PERCENT',run,HEAD+row(v='101'))
 def test_nonfinite(self):self.assertRaisesRegex(ValueError,'CLAUDE_VALUE',run,HEAD+row(v='NaN'))
if __name__=='__main__':unittest.main()
