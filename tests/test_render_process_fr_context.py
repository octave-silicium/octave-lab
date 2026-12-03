import json,os,unittest
from pathlib import Path
from pipeline.render_process_fr_context import render
from pipeline.vertical_process_fr_context import digest

@unittest.skipUnless(os.getenv('OCTAVE_FR_PROCESS_TEST_DIR'),'Private pinned projection required')
class Render(unittest.TestCase):
    def setUp(self):
        p=Path(os.environ['OCTAVE_FR_PROCESS_TEST_DIR']);self.original=(p/'investigation_portfolio.html').read_text();self.bundle=json.loads((p/'process_fr.json').read_text());self.html=render(self.original,self.bundle)
    def test_append_only(self):
        a=self.html.index('<section class="chapter" id="contextes-fr-eu">');b=self.html.index('<section class="chapter proof" id="preuves">');rest=(self.html[:a]+self.html[b:]).replace('<a href="#contextes-fr-eu">Métiers FR / UE</a>','').replace('10 / De la preuve au résultat','09 / De la preuve au résultat');self.assertEqual(rest,self.original)
    def test_block_unknowns(self):
        self.assertIn('Aucun rapprochement retenu',self.html);self.assertIn('non renseigné',self.html);self.assertIn('Aucune durée, économie',self.html)
    def test_refusal(self):
        self.bundle['result']['processes'][0]['economic_impact']=1;self.bundle['sha256']=digest(self.bundle['result']);self.assertRaises(ValueError,render,self.original,self.bundle);self.assertRaises(ValueError,render,self.original+' ',self.bundle)
