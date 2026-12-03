"""Private documentary crosswalk reconciliation. No composed equivalence or task transfer."""
from collections import defaultdict, Counter
from hashlib import sha256
from pathlib import Path
import csv,io,json,re,zipfile,xml.etree.ElementTree as ET

BLOCK='BLOCK_PUBLICATION'
PINS={'onet_esco_xlsx':'bf6c854f7ffc935eba67a296d6d7fa4d40b70fb26bcdb5ecb5621374bca6f35b','esco_onet_csv':'82179a0a3340da97b63df90134d8d941ec3c2c478334d855b69e4dd57a91b620','eures_fr_109':'2b67c5636cf0145811e23c2ee57d1c271c84f456c49f56ce12255c4b2147ccc8','eures_fr_11':'282199d65194efbb253be13a903e1cddd3d15abb383734e4294642794c257185','naf_rev2_2025':'dcdb5f1f369455c5765c2b96d32fe77115302132bfc8de76f2aec781a44962c5','naf_2025_rev2':'096489e591502f76cf9a08fbe53d7cdeaf10aee6b456237967e1844962913696','esco_nace21':'b0e6db8589cd7a54e13aeb4c9062d5188c93f381e99dff36586ca2eb4dc30f9e','esco_nace_report':'5d8fa7b144dde2d61cfcb237e1c88b7b49f8552d19734ae72196c00579a3d89e','onet_esco_report':'2c927550bfda5612827adee561b5704c062b8ad7a112568c7525ad16afa0ad25'}
REF_PINS={'rome':'ae63cf9155c59710175ed214b9ad4310e5d52c88582eb9a8c90e8505cacf7fcb','esco_fr':'84fe49774fad90bdfd27d080440ffb1fdef1fbd62939f6436d2fc21f4d58d4e8','esco_en':'f9761b0b52be1828b38a3e5e0ae59a93a7b0ce358bc800f52f57a8b002adeb3e','onet':'55033fc68b4c13ec23e7f74dc6378660f6e854e75d55d6e333ae0a761d3987cd'}
EXT={'onet_esco_xlsx':'xlsx','esco_onet_csv':'csv','eures_fr_109':'csv','eures_fr_11':'csv','naf_rev2_2025':'xlsx','naf_2025_rev2':'xlsx','esco_nace21':'xlsx','esco_nace_report':'docx','onet_esco_report':'pdf'}
NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'};REL='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read_pinned(raw,pins):
    need(set(raw)==set(pins) and all(sha256(raw[k]).hexdigest()==v for k,v in pins.items()),'CROSSWALK_PIN')
def native(raw,member):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(z.namelist().count(member)==1,'NATIVE_MEMBER');b=z.read(member)
    return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''))),sha256(b).hexdigest()
def csvtable(raw,enc,sep,expected):
    rows=list(csv.reader(io.StringIO(raw.decode(enc),newline=''),delimiter=sep));need(rows[16]==expected,'CROSSWALK_HEADER')
    metadata={r[0]:r[1] for r in rows[:14]};need(len(metadata)==14,'CROSSWALK_METADATA');need(all(len(r)==len(expected) for r in rows[17:]),'CROSSWALK_WIDTH');return metadata,list(enumerate(rows[17:],18))
def xlsx(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(set(z.namelist()))==len(z.namelist()) and sum(i.file_size for i in z.infolist())<250_000_000,'CROSSWALK_XLSX')
        shared=[''.join(t.text or '' for t in si.findall('.//s:t',NS)) for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',NS)] if 'xl/sharedStrings.xml' in z.namelist() else []
        rels={x.attrib['Id']:x.attrib['Target'] for x in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        for sheet in ET.fromstring(z.read('xl/workbook.xml')).findall('s:sheets/s:sheet',NS):
            target=rels[sheet.attrib[REL]];target=target.lstrip('/') if target.startswith('/') else 'xl/'+target;need(re.fullmatch(r'xl/worksheets/sheet[0-9]+\.xml',target),'CROSSWALK_SHEET_PATH');rows=[]
            for row in ET.fromstring(z.read(target)).findall('s:sheetData/s:row',NS):
                n=int(row.attrib['r']);vs={}
                for c in row.findall('s:c',NS):
                    need(c.find('s:f',NS) is None,'CROSSWALK_FORMULA');v=c.find('s:v',NS);val=shared[int(v.text)] if c.attrib.get('t')=='s' and v is not None else (v.text if v is not None else ''.join(t.text or '' for t in c.findall('.//s:t',NS)))
                    if val:vs[re.match('[A-Z]+',c.attrib['r'])[0]]=val
                rows.append((n,vs))
            yield sheet.attrib['name'],rows

def nace_token(code):
    need(re.fullmatch(r'[A-Z](?:[0-9]{2}(?:\.[0-9]{1,2})?)?',code) is not None,'NACE_CODE');return code[1:].replace('.','') if len(code)>1 else code

class InternationalCrosswalk:
    def __init__(self,raw,refs):
        read_pinned(raw,PINS);read_pinned(refs,REF_PINS)
        self.native_proof={};self.metadata={};self.oe=[];self.er={};self.onet_links=defaultdict(list);self.eures_links=defaultdict(list)
        def nr(key,member):
            rows,h=native(refs[key],member);self.native_proof[key+':'+member]=h;return rows
        self.onet={r['O*NET-SOC Code']:r for r in nr('onet','db_31_0_csv/occupation_data.csv')}
        self.esco={};self.isco={}
        for lang in ('fr','en'):
            self.esco[lang]={r['conceptUri']:r for r in nr('esco_'+lang,f'occupations_{lang}.csv')}
            self.isco[lang]={r['conceptUri']:r for r in nr('esco_'+lang,f'ISCOGroups_{lang}.csv')}
        need(set(self.esco['fr'])==set(self.esco['en']),'ESCO_SCOPE')
        self.apps={r['code_ogr']:r for r in nr('rome','unix_referentiel_appellation_v462_utf8.csv')};self.rome={r['code_rome']:r for r in nr('rome','unix_referentiel_code_rome_v462_utf8.csv')};need(all(r['code_rome'] in self.rome for r in self.apps.values()),'ROME_APP_PARENT')
        def proof(key,row,sheet=None):return {'source':key,'sha256':PINS[key],'record':row,**({'sheet':sheet} if sheet else {})}
        key='esco_onet_csv';m,rs=csvtable(raw[key],'utf-8-sig',',',['O*NET Id','O*NET Title','O*NET Description','ESCO or ISCO URI','ESCO or ISCO Title','ESCO or ISCO Description','Type of Match']);need(m['Classification 1 Version']=='O*NET-SOC 2019' and m['Classification 2 Version']=='v1.1.0','ONET_ESCO_VINTAGE');self.metadata[key]=m
        for n,(code,label,desc,uri,elabel,edesc,rel) in rs:
            isco='/isco/' in uri;target=self.isco['en'] if isco else self.esco['en'];need(rel in ('exactMatch','narrowMatch','broadMatch','closeMatch','exactISCO'),'ONET_RELATION');need((rel=='exactISCO')==isco,'ONET_ISCO_SCOPE');need(re.fullmatch(r'\d{2}-\d{4}\.\d{2}',code) is not None,'ONET_CODE')
            cur=self.onet.get(code);ec=target.get(uri);r={'onet':code,'onet_label':label,'esco_uri':uri,'esco_label':elabel,'target_kind':'ISCO' if isco else 'ESCO_OCCUPATION','source_relation':rel,'onet_id_present':cur is not None,'esco_id_present':ec is not None,'onet_label_changed':None if cur is None else cur['Title']!=label,'esco_label_changed':None if ec is None else ec['preferredLabel']!=elabel,'proof':proof(key,n),'version_compatibility':'UNCONFIRMED','task_equivalence':'NOT_ESTABLISHED'};self.oe.append(r);self.onet_links[code].append(r)
        for key in ('eures_fr_109','eures_fr_11'):
            modern=key.endswith('109');header=['Classification 1 URI','Classification 1 ID','Classification 1 PrefLabel','Classification 1 URL','Classification 2 URI','Classification 2 ID','Classification 2 PrefLabel','Classification 2 URL','SKOS values','Editorial note'] if modern else ['classification 1 ID','classification 1 prefered label','classification 2 ID','classification 2 prefered label','mapping relation'];m,rs=csvtable(raw[key],'cp1252' if modern else 'utf-8-sig',';' if modern else ',',header);need((m['Classification 1 Version'],m['Classification 2 Version'])==(('1.0.9','25M06') if modern else ('1.1','V3.0')),'EURES_VINTAGE');self.metadata[key]=m;rows=[]
            for n,v in rs:
                uri,elabel,ogr,rlabel,rel=(v[0],v[2],v[5],v[6],v[8]) if modern else tuple(v);need(rel in ('skos:exactMatch','skos:broadMatch','skos:narrowMatch','skos:closeMatch') and re.fullmatch(r'\d+',ogr) is not None,'EURES_RELATION');e=self.esco['fr'].get(uri);app=self.apps.get(ogr);r={'esco_uri':uri,'esco_label':elabel,'rome_appellation_ogr':ogr,'rome_appellation_label':rlabel,'current_rome_code':app['code_rome'] if app else None,'source_relation':rel,'esco_id_present':e is not None,'ogr_present':app is not None,'esco_label_changed':None if e is None else e['preferredLabel']!=elabel,'appellation_label_changed':None if app is None else app['libelle_appellation_long']!=rlabel,'proof':proof(key,n),'version_compatibility':'UNCONFIRMED','task_equivalence':'NOT_ESTABLISHED'};rows.append(r)
                if modern:self.eures_links[uri].append(r)
            self.er[key]=rows
        self.nace=[];sheets=dict(xlsx(raw['esco_nace21']));meta=dict(sheets['ESCO and NACE versions used']);need(meta[3]['B']=='1.2' and meta[4]['B']=='2.1','NACE_VERSION');name='ESCO-NACE crosswalk';rs=sheets[name];need(rs[0][1]['A']=='ESCO URI' and rs[0][1]['E']=='NACE code','NACE_HEADER')
        for n,r in rs[1:]:
            if 'A' not in r:continue
            self.nace.append({'esco_uri':r['A'],'native_nace':r['E'],'token':nace_token(r['E']),'proof':proof('esco_nace21',n,name)})
        native_pairs={(u,v.strip().split('/')[-1]) for u,r in self.esco['en'].items() for v in r['naceCode'].split(',') if v.strip()};self.nace_pairs={(r['esco_uri'],r['token']) for r in self.nace};self.nace_delta=(len(self.nace_pairs-native_pairs),len(native_pairs-self.nace_pairs));need(len(self.nace)==len(self.nace_pairs),'NACE_DUPLICATE')
        self.naf={};self.naf_sets={};self.naf_unpaired={}
        for k in ('naf_rev2_2025','naf_2025_rev2'):
            name,rs=next(xlsx(raw[k]));rows=[];self.naf_unpaired[k]=[]
            for n,r in rs[1:]:
                if 'A' not in r and 'D' not in r:continue
                if ('A' in r)!=('D' in r):
                    self.naf_unpaired[k].append({'from':r.get('A'),'to':r.get('D'),'common_scope':r.get('C'),'proof':proof(k,n,name)});continue
                need('A' in r and 'D' in r and r.get('F') in ('Unique','Multiple'),'NAF_ROW');need(all(re.fullmatch(r'\d{2}\.\d{2}[A-Z]',r[c]) for c in ('A','D')),'NAF_CODE');rows.append({'from':r['A'],'to':r['D'],'type':r['F'],'common_scope':r.get('C'),'proof':proof(k,n,name)})
            self.naf[k]=rows;self.naf_sets[k]={(r['from'],r['to']) if k=='naf_rev2_2025' else (r['to'],r['from']) for r in rows};need(len(rows)==len(self.naf_sets[k]),'NAF_DUPLICATE')
        name,rs=next(xlsx(raw['onet_esco_xlsx']));self.onet_xlsx=[{'esco_code':r['A'],'onet':r['C'],'proof':proof('onet_esco_xlsx',n,name),'source_relation':None} for n,r in rs if n>=5 and all(c in r for c in 'ABCD')];need(len(self.onet_xlsx)==len({(r['esco_code'],r['onet']) for r in self.onet_xlsx}),'ONET_XLSX_DUPLICATE')
    def paths(self,onet):
        need(onet in self.onet,'UNKNOWN_ONET');out=[]
        for a in self.onet_links.get(onet,[]):
            if a['target_kind']!='ESCO_OCCUPATION' or not a['esco_id_present'] or not a['onet_id_present']:continue
            for b in self.eures_links.get(a['esco_uri'],[]):
                if b['esco_id_present'] and b['ogr_present']:out.append({'onet_esco':a,'esco_rome_appellation':b,'current_rome_code':b['current_rome_code'],'composed_relation':'NOT_ESTABLISHED','technology_eligibility':None,'economic_impact':None,'publication':BLOCK})
        return out
    def audit(self):
        def er(rs):return {'rows':len(rs),'relations':dict(Counter(r['source_relation'] for r in rs)),'esco_missing':sum(not r['esco_id_present'] for r in rs),'ogr_missing':sum(not r['ogr_present'] for r in rs),'both_ids_present':sum(r['esco_id_present'] and r['ogr_present'] for r in rs),'esco_label_drift':sum(r['esco_label_changed'] is True for r in rs),'appellation_label_drift':sum(r['appellation_label_changed'] is True for r in rs)}
        path_counts={k:len(self.paths(k)) for k in self.onet};a,b=self.naf_sets.values();return {'publication':BLOCK,'source_pins':PINS,'native_pins':REF_PINS,'native_member_pins':self.native_proof,'onet_esco':{'rows':len(self.oe),'relations':dict(Counter(r['source_relation'] for r in self.oe)),'onet_codes':len(self.onet_links),'current_onet_missing_rows':sum(not r['onet_id_present'] for r in self.oe),'current_esco_occupation_missing_rows':sum(not r['esco_id_present'] and r['target_kind']=='ESCO_OCCUPATION' for r in self.oe),'current_both_occupation_ids_present':sum(r['onet_id_present'] and r['esco_id_present'] and r['target_kind']=='ESCO_OCCUPATION' for r in self.oe),'current_onet_label_drift':sum(r['onet_label_changed'] is True for r in self.oe),'current_esco_occupation_label_drift':sum(r['esco_label_changed'] is True and r['target_kind']=='ESCO_OCCUPATION' for r in self.oe)},'onet_untyped_xlsx':{'rows':len(self.onet_xlsx),'typed_equivalences':0},'eures':{k:er(v) for k,v in self.er.items()},'nace':{'rows':len(self.nace),'current_only':self.nace_delta[1],'workbook_only':self.nace_delta[0]},'naf':{'forward_rows':len(a),'reverse_rows':len(b),'forward_only':len(a-b),'reverse_only':len(b-a),'unpaired_rows':{k:len(v) for k,v in self.naf_unpaired.items()},'forward_multiple_source_codes':sum(n>1 for n in Counter(r['from'] for r in self.naf['naf_rev2_2025']).values()),'reverse_multiple_source_codes':sum(n>1 for n in Counter(r['from'] for r in self.naf['naf_2025_rev2']).values())},'documentary_paths':sum(path_counts.values()),'onet_codes_with_documentary_path':sum(v>0 for v in path_counts.values()),'composed_equivalences':0,'task_equivalences':0,'technology_eligibility':None,'economic_impact':None}
