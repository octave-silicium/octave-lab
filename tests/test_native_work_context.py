import csv, io, json, os, copy, unittest, zipfile, sqlite3, hashlib
from pathlib import Path
from types import SimpleNamespace
from pipeline.native_work_context import NativeWorkContext,PINS,BLOCK,NAF,NACE,sha

URI='http://data.europa.eu/esco/occupation/00000000-0000-0000-0000-000000000001'
N='http://data.europa.eu/ux2/nace2.1/621'
def csv_bytes(headers,rows,sep=','):
    s=io.StringIO(newline='');w=csv.writer(s,delimiter=sep);w.writerow(headers);w.writerows(rows);return s.getvalue().encode('utf-8')
def archive(members):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for k,v in members.items():z.writestr(k,v)
    return b.getvalue()
def fixture():
    r={'version.txt':b'Numero de version : 62\nDate de publication : 19/10/2026\n'}
    def add(n,h,rows):r['unix_'+n+'_v462_utf8.csv']=csv_bytes(h.split(),rows)
    add('referentiel_code_rome','code_rome code_ogr libelle_rome code_rome_parent',[('M1805','1','Dev parent','M1805'),('M1899','2','Dev special','M1805')])
    add('secteur_naf','code_secteur_naf libelle_secteur_naf',[('62','IT'),('63','Info')])
    add('arborescence_secteur_naf','code_secteur_naf libelle_secteur_naf code_rome code_ogr_rome libelle_rome',[('62','IT','M1805','1','Dev parent'),('62','IT','M1899','2','Former label')])
    add('arborescence_secteur_activite','code_sect_activite libelle_sect_activite code_ss_sect_activite libelle_ss_sect_activite code_rome code_ogr_rome libelle_rome principal',[('1','IT','2','Dev','M1899','2','Dev special','oui')])
    result={'rome':archive(r),'fap_rome':csv_bytes('ROME Intitule_ROME Qualif FAP341 Intitule_FAP341'.split(),[('M1805','Old label','0','M0','Group A'),('M1805','Old label','1','M1','Group B')],';')}
    for lang in ('fr','en'):
        label={'fr':'Développeur','en':'Developer'}[lang]
        result['esco_'+lang]=archive({f'ISCOGroups_{lang}.csv':csv_bytes('code conceptUri preferredLabel'.split(),[('2512','http://data.europa.eu/esco/isco/C2512',label)]),f'occupations_{lang}.csv':csv_bytes('conceptUri preferredLabel iscoGroup naceCode status modifiedDate'.split(),[(URI,label,'2512',N,'released','2025'),(URI,label,'2512',N,'released','2024')])})
    return result

def build(raw=None):
    raw=fixture() if raw is None else raw
    return NativeWorkContext(raw,pins={k:sha(v) for k,v in raw.items()})

class Fixture(unittest.TestCase):
    def test_conditional_and_parent_not_equivalent(self):
        x=build();p=x.profile('rome','M1899');self.assertEqual(p['fap_path']['parent'],'M1805');self.assertEqual(len(p['fap_path']['rows']),2);self.assertEqual(p['fap_path']['equivalence'],'NOT_ESTABLISHED');self.assertIsNone(p['employment_weights']);self.assertEqual(x.profile('rome','M1899',qualification='1')['fap_path']['rows'][0]['fap'],'M1')
    def test_reverse_counts_not_weights(self):
        x=build();r=x.reverse('fap','M1',qualification='1');self.assertEqual(r['distinct_occupations'],2);self.assertEqual(r['total'],2);self.assertEqual(r['sector_rate_transfer'],'FORBIDDEN');self.assertIsNone(r['economic_impact']);self.assertEqual(x.reverse('naf','63')['total'],0)
    def test_dedup_and_bilingual(self):
        x=build();a=x.audit();self.assertEqual(a['esco_occupations'],1);self.assertEqual(a['esco_raw_occupation_rows_per_language'],{'fr':2,'en':2});self.assertEqual(a['esco_nace_unique_links'],1);self.assertEqual(a['esco_nace_occurrences_per_language'],2);p=x.profile('esco',URI,'en');self.assertEqual(p['nace'][0]['native_occurrences'],2);self.assertEqual(len(p['nace'][0]['source_rows']),2);self.assertEqual(p['nace'][0]['scheme'],NACE)
    def test_native_sector_label_drift(self):
        x=build();p=x.profile('rome','M1899');self.assertTrue(p['naf'][0]['label_drift']);self.assertEqual(p['naf'][0]['scheme'],NAF);self.assertEqual(p['activity'][0]['principal_native'],'oui')
    def test_pin(self):
        raw=fixture();p={k:sha(v) for k,v in raw.items()};raw['fap_rome']+=b' ';self.assertRaisesRegex(ValueError,'NATIVE_CONTEXT_PIN',NativeWorkContext,raw,pins=p)
    def test_manifest_wrong_pin_refused(self):
        spec={k:{'path':'/nonexistent','sha256':'0'*64} for k in PINS};self.assertRaisesRegex(ValueError,'NATIVE_CONTEXT_MANIFEST_PIN',NativeWorkContext.from_manifest,spec)
    def test_conflicting_duplicates(self):
        raw=fixture();with_bad=archive({'ISCOGroups_en.csv':csv_bytes('code conceptUri preferredLabel'.split(),[('2512','http://data.europa.eu/esco/isco/C2512','Developer')]),'occupations_en.csv':csv_bytes('conceptUri preferredLabel iscoGroup naceCode status modifiedDate'.split(),[(URI,'Dev','2512',N,'released','2025'),(URI,'Other','2512',N,'released','2024')])});raw['esco_en']=with_bad;self.assertRaisesRegex(ValueError,'ESCO_DUPLICATE_CONFLICT',build,raw)
    def test_scope_and_bad_queries(self):
        x=build();self.assertRaises(ValueError,x.profile,'onet','M1899');self.assertRaises(ValueError,x.profile,'esco',URI,qualification='1');self.assertRaises(ValueError,x.reverse,'naf','62',qualification='0');self.assertRaises(ValueError,x.reverse,'nace','62');self.assertRaises(ValueError,x.reverse,'naf','62',limit=101);self.assertRaises(ValueError,x.dispatch,'/api/work/native-context/profile',{'source':'rome','id':'M1899','extra':'x'});self.assertRaises(ValueError,x.reverse,'naf','nope')
    def test_pagination(self):
        x=build();a=x.reverse('naf','62',limit=1);b=x.reverse('naf','62',limit=1,offset=a['next_offset']);self.assertEqual(a['total'],2);self.assertIsNone(b['next_offset']);self.assertNotEqual(a['rows'][0]['occupation']['id'],b['rows'][0]['occupation']['id'])
    def test_dispatch(self):
        x=build();self.assertEqual(x.dispatch('/api/work/native-context/audit',{})['publication'],BLOCK);self.assertEqual(x.dispatch('/api/work/native-context/profile',{'source':'rome','id':'M1899'})['occupation']['id'],'M1899');self.assertEqual(x.dispatch('/api/work/native-context/reverse',{'kind':'nace','id':N,'limit':'1'})['total'],1)
    def test_fap_collision(self):
        raw=fixture();raw['fap_rome']=csv_bytes('ROME Intitule_ROME Qualif FAP341 Intitule_FAP341'.split(),[('M1805','Old label','0','M0','Group A'),('M1805','Old label','0','M1','Group B')],';');self.assertRaisesRegex(ValueError,'FAP_CONDITIONAL_KEY',build,raw)

@unittest.skipUnless(os.getenv('OCTAVE_NATIVE_CONTEXT_TEST_DIR'),'Private pinned originals not supplied')
class RealSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=Path(os.environ['OCTAVE_NATIVE_CONTEXT_TEST_DIR']);cls.p=p;cls.raw={k:(p/n).read_bytes() for k,n in [('rome','rome.zip'),('esco_fr','esco_fr.zip'),('esco_en','esco_en.zip'),('fap_rome','fap_rome.csv')]};cls.x=NativeWorkContext(cls.raw)
    def test_counts(self):
        a=self.x.audit();self.assertEqual((a['rome_occupations'],a['rome_parent_codes'],a['rome_parent_fap_candidates'],a['fap_native_rows'],a['fap_groups'],a['fap_qualification_sensitive_parents'],a['rome_naf_rows'],a['rome_activity_rows'],a['rome_naf_labels_drift']),(1923,532,1923,5320,337,282,3626,4341,16));self.assertEqual(a['rome_conditional_path_count'],19230);self.assertEqual((a['esco_occupations'],a['esco_nace_unique_links'],a['esco_nace_occurrences_per_language'],a['esco_nace_codes'],a['esco_isco_groups_used']),(3039,4564,4570,706,426));self.assertEqual(a['esco_duplicate_uri_rows_per_language'],{'fr':4,'en':4})
    def test_snapshot_reconciliation(self):
        p=self.p/'g2.sqlite';h='6dcb624b8938e58feab132a92770ab4937eb2b2eb780bb85673a014fdfc0935a'
        with p.open('rb') as f:self.assertEqual(hashlib.file_digest(f,'sha256').hexdigest(),h)
        con=sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            self.assertEqual(con.execute('pragma quick_check').fetchone()[0],'ok');self.assertIsNone(con.execute('pragma foreign_key_check').fetchone());r=self.x.reconcile_snapshot(SimpleNamespace(db=con,sha=h));self.assertEqual((r['fap_rows'],r['esco_language_rows']),(5320,6078))
        finally:con.close()
    def test_all_rome_forward(self):
        for k in self.x.rome:
            p=self.x.profile('rome',k);self.assertEqual(len(p['fap_path']['rows']),10);self.assertEqual({r['qualification_code'] for r in p['fap_path']['rows']},set('0123456789'));self.assertTrue(p['naf']);self.assertTrue(p['activity']);self.assertIsNone(p['economic_impact']);self.assertEqual(p['fap_path']['equivalence'],'NOT_ESTABLISHED')
    def test_all_esco_forward(self):
        for uri in self.x.esco:
            fr=self.x.profile('esco',uri);en=self.x.profile('esco',uri,'en');self.assertEqual({n['uri'] for n in fr['nace']},{n['uri'] for n in en['nace']});self.assertEqual(fr['isco']['code'],en['isco']['code']);self.assertIsNone(fr['employment_weights'])
    def test_reverse_all_native_pairs(self):
        for kind,index,expected in [('naf',self.x.by_naf,3626),('activity',self.x.by_activity,4341),('fap',self.x.by_fap,19230),('nace',self.x.by_sector,4564),('isco',self.x.by_isco,3039)]:
            count=0
            for key in index:
                offset=0;rows=[]
                while offset is not None:
                    r=self.x.reverse(kind,key,limit=100,offset=offset);rows+=r['rows'];offset=r['next_offset']
                self.assertEqual(len(rows),r['total']);self.assertEqual(len({v['occupation']['id'] for v in rows}),r['distinct_occupations']);count+=len(rows)
            self.assertEqual(count,expected)
    def test_separate_native_sector_scopes(self):
        a=self.x.reverse('naf','62');b=self.x.reverse('nace',N);self.assertEqual(a['distinct_occupations'],115);self.assertEqual(b['distinct_occupations'],59);self.assertEqual(a['cross_system_equivalence'],'NOT_ESTABLISHED');self.assertEqual(b['cross_system_equivalence'],'NOT_ESTABLISHED')

if __name__=='__main__':unittest.main()
