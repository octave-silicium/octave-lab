import json,os,unittest
from pathlib import Path
from pipeline.render_process_cost import render
from pipeline.vertical_process_cost import digest
@unittest.skipUnless(os.getenv('OCTAVE_COST_TEST_DIR'),'Private pinned projection required')
class Render(unittest.TestCase):
    def setUp(self):
        p=Path(os.environ['OCTAVE_COST_TEST_DIR']);self.old=(p/'prior.html').read_text();self.b=json.loads((p/'cost_projection.json').read_text());self.html=render(self.old,self.b)
    def test_append_only(self):
        a=self.html.index('<section class="chapter" id="cout-substitution">');b=self.html.index('<section class="chapter proof" id="preuves">');self.assertEqual((self.html[:a]+self.html[b:]).replace('<a href="#cout-substitution">Coûts de substitution</a>','').replace('12 / De la preuve au résultat','11 / De la preuve au résultat'),self.old)
    def test_results(self):
        for s in ('86,8 %','99,38 %','105,59 %','94,03 %','100,34 %','140 paramètres','coût enregistré à zéro, non qualifié'):
            self.assertIn(s,self.html)
    def test_no_transfer(self):
        self.b['result']['processes'][0]['economic_impact']=1;self.b['sha256']=digest(self.b['result']);self.assertRaises(ValueError,render,self.old,self.b);self.assertRaises(ValueError,render,self.old+' ',self.b)
