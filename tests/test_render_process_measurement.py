import json,os,unittest
from pathlib import Path
from pipeline.render_process_measurement import render
from pipeline.vertical_process_measurement import digest,project
@unittest.skipUnless(os.getenv('OCTAVE_MEASUREMENTS_DIR'),'Private pinned originals required')
class Render(unittest.TestCase):
    def setUp(self):
        p=Path(os.environ['OCTAVE_MEASUREMENTS_DIR']);self.old=(p/'prior.html').read_text();self.b=project((p/'process_fr.json').read_bytes(),(p/'early/data_complete.csv').read_bytes(),(p/'late/data.csv').read_bytes());self.html=render(self.old,self.b)
    def test_append_only(self):
        a=self.html.index('<section class="chapter" id="mesures-economiques">');b=self.html.index('<section class="chapter proof" id="preuves">');self.assertEqual((self.html[:a]+self.html[b:]).replace('<a href="#mesures-economiques">Mesures de terrain</a>','').replace('11 / De la preuve au résultat','10 / De la preuve au résultat'),self.old)
    def test_negative_and_limits(self):
        self.assertIn('+18,84 %',self.html);self.assertIn('140 champs',self.html);self.assertIn('cheating/corrupted',self.html);self.assertIn('−5,53 %',self.html)
    def test_reject_transfer(self):
        self.b['result']['processes'][0]['economic_impact']=1;self.b['sha256']=digest(self.b['result']);self.assertRaises(ValueError,render,self.old,self.b)
