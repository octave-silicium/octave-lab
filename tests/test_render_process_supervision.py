import json,os,unittest,copy
from pathlib import Path
from unittest.mock import patch
from hashlib import sha256
from pipeline.render_process_supervision import render
from pipeline.vertical_process_cost import digest

class Refusal(unittest.TestCase):
    def test_bad_prior(self):
        with self.assertRaisesRegex(ValueError,'HTML_PIN'):render('wrong',{})
    def test_bad_bundle(self):
        s='synthetic pinned input'
        with patch('pipeline.render_process_supervision.PRIOR',sha256(s.encode()).hexdigest()):
            b={'result':{'publication':'BLOCK_PUBLICATION','audit':{'processes':9,'target_empirical_inputs_filled':1,'impact_estimates':0,'unknown_target_inputs':140}},'sha256':''};b['sha256']=digest(b['result'])
            with self.assertRaisesRegex(ValueError,'SUPERVISION_SCOPE'):render(s,b)
@unittest.skipUnless(os.getenv('OCTAVE_SUPERVISION_TEST_DIR'),'Private pinned projection required')
class RealHTML(unittest.TestCase):
    def setUp(self):
        d=Path(os.environ['OCTAVE_SUPERVISION_TEST_DIR']);self.old=(d/'prior.html').read_text();self.b=json.loads((d/'projection.json').read_text());self.html=render(self.old,self.b)
    def test_append_only(self):
        a=self.html.index('<section class="chapter" id="supervision-integration">');b=self.html.index('<section class="chapter proof" id="preuves">');self.assertEqual((self.html[:a]+self.html[b:]).replace('<a href="#supervision-integration">Supervision &amp; intégration</a>','').replace('13 / De la preuve au résultat','12 / De la preuve au résultat'),self.old)
    def test_values(self):
        for x in ('0,01515 $','0,010076 $','3,75 €','5,00 €','75 %','140 paramètres','fictif'):
            self.assertIn(x,self.html)
    def test_no_transfer(self):
        self.b['result']['audit']['impact_estimates']=1;self.b['sha256']=digest(self.b['result']);self.assertRaises(ValueError,render,self.old,self.b)
