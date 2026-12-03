import hashlib,json,os,unittest,zipfile,copy,re
from pathlib import Path
from pipeline.render_process_portfolio import render,PRIOR_HTML

@unittest.skipUnless(os.getenv('OCTAVE_PROCESS_TEST_DIR') and os.getenv('OCTAVE_PROCESS_TES_PATH'),'Private pinned inputs not supplied')
class RenderPortfolio(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  p=Path(os.environ['OCTAVE_PROCESS_TEST_DIR']);cls.p=json.loads((p/'portfolio.json').read_text());cls.tes=Path(os.environ['OCTAVE_PROCESS_TES_PATH']).read_bytes()
  with zipfile.ZipFile(p/'prior.zip') as z:cls.o=z.read('INVESTIGATION_001_V3E_PROCESSUS_PRIVEE.html').decode()
 def test_render_preserves_previous(self):
  h=render(self.o,self.p,self.tes);self.assertEqual(h.count('<section class="chapter'),self.o.count('<section class="chapter')+1);a=h.index('<section class="chapter" id="portefeuille-processus">');b=h.index('<section class="chapter proof" id="preuves">',a)
  rebuilt=(h[:a]+h[b:]).replace('<a href="#portefeuille-processus">Chaînes de valeur</a>','').replace('09 / De la preuve au résultat','08 / De la preuve au résultat');rebuilt=re.sub(r"; script-src 'sha256-[A-Za-z0-9+/=]+'", "", rebuilt);self.assertEqual(rebuilt,self.o)
  self.assertIn('Aucun taux du benchmark n’est transféré à l’économie.',h);self.assertIn('portfolio-tes-body',h);self.assertEqual(h,render(self.o,self.p,self.tes))
 def test_prior_pin(self):self.assertRaisesRegex(ValueError,'PRIOR_HTML_PIN',render,self.o+' ',self.p,self.tes)
 def test_bundle_pin(self):
  p=copy.deepcopy(self.p);p['result']['audit']['qualified_actions']=9;self.assertRaisesRegex(ValueError,'PORTFOLIO_PIN',render,self.o,p,self.tes)
if __name__=='__main__':unittest.main()
