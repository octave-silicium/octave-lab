"""Private source-documented PCS/FAP distributions; never person-level or inverse weights."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import io, re, zipfile, xml.etree.ElementTree as ET
from .work_query import bounded, norm

PINS={'current':'9f63a9df2cb267bbbeef5f0f00d6b0df3e71a65c3b430639112daabc5739a5ac','historical':'74690832ddee1e5ec9b84b25077f81319355f73993e836fe9b2e03908234d2ac'}
SNAPSHOT='6dcb624b8938e58feab132a92770ab4937eb2b2eb780bb85673a014fdfc0935a'
LEVELS=(22,86,228,341)
SCHEMES={'PCS2020':'2021–2024','PCS2003':'2020–2021','FAP2009':'2020–2021'}
BLOCK='BLOCK_PUBLICATION'
TOL=Decimal('0.000000000001')
NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
REL='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
def need(ok,msg):
    if not ok:raise ValueError(msg)

def workbook(raw):
    """Narrow parser for pinned, five-column official flat tables. Numeric text retained."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(set(z.namelist()))==len(z.namelist()) and sum(i.file_size for i in z.infolist())<50_000_000,'MATRIX_ARCHIVE')
        shared=[''.join(t.text or '' for t in si.findall('.//s:t',NS)) for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',NS)]
        rel={x.attrib['Id']:x.attrib['Target'] for x in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        for sheet in ET.fromstring(z.read('xl/workbook.xml')).findall('s:sheets/s:sheet',NS):
            name=sheet.attrib['name']
            if name=='Lisez-moi':continue
            target=rel[sheet.attrib[REL]]; member=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            need(re.fullmatch(r'xl/worksheets/sheet[0-9]+\.xml',member),'MATRIX_SHEET_PATH')
            rows=[]
            for row in ET.fromstring(z.read(member)).findall('s:sheetData/s:row',NS):
                n=int(row.attrib['r']); cells=row.findall('s:c',NS); values=[]
                by={c.attrib['r']:c for c in cells}; expected={f'{x}{n}' for x in 'ABCDE'}
                need(len(by)==len(cells) and set(by)<=expected and expected-{f'D{n}'}<=set(by),'MATRIX_CELL_SCOPE')
                for col in 'ABCDE':
                    c=by.get(f'{col}{n}')
                    if c is None:values.append(None);continue
                    need(c.find('s:f',NS) is None,'MATRIX_FORMULA'); v=c.find('s:v',NS);need(v is not None and v.text is not None,'MATRIX_CELL_VALUE')
                    values.append(shared[int(v.text)] if c.attrib.get('t')=='s' else v.text)
                rows.append((n,values))
            yield name,rows

class FapMatrices:
    @classmethod
    def from_manifest(cls,spec,lot):
        need(set(spec)==set(PINS),'MATRIX_MANIFEST');raw={};root=Path(__file__).resolve().parents[1]
        for k,r in spec.items():
            need(set(r)=={'path','sha256'} and r['sha256']==PINS[k],'MATRIX_MANIFEST_PIN');p=Path(r['path']).resolve();need(p.is_file() and root not in p.parents,'MATRIX_PRIVATE_PATH');raw[k]=p.read_bytes()
        return cls(raw,lot)
    def __init__(self,raw,lot,pins=None,snapshot_pin=SNAPSHOT):
        self.pins=PINS if pins is None else pins
        need(set(raw)==set(self.pins)==set(PINS) and all(sha256(raw[k]).hexdigest()==v for k,v in self.pins.items()),'MATRIX_PIN')
        need(lot.sha==snapshot_pin,'MATRIX_SNAPSHOT_PIN');self.snapshot=lot.sha
        self.groups=defaultdict(list);self.labels={};self.by_target=defaultdict(list)
        codes=defaultdict(dict)
        for level,code,label in lot.db.execute('SELECT level,code,label FROM fap_level'):
            codes[level][code]=label
        current={(s,n):(p,pl,f,fl,Decimal(prob)) for p,pl,f,fl,prob,s,n in lot.db.execute('SELECT pcs,pcs_label,fap,fap_label,probability,sheet,row_no FROM pcs_probability')}
        historic={(s,n):(k,c,f,Decimal(p),canon,status) for k,c,f,p,canon,status,s,n in lot.db.execute('SELECT scheme,code,fap,probability,canonical_fap,match_status,sheet,row_no FROM fap_historic_probability')}
        seen=set(); case_count=0; observed=set()
        for key in ('current','historical'):
            for sheet,rows in workbook(raw[key]):
                m=re.fullmatch(r'(PCS2020|PCS2003|FAP2009)_FAP(22|86|228|341)',sheet);need(m is not None and sheet not in seen,'MATRIX_SHEET');seen.add(sheet)
                scheme,lv=m.groups();lv=int(lv);need((scheme=='PCS2020')==(key=='current'),'MATRIX_VINTAGE');need(rows[0][0]==1 and rows[0][1][0]==scheme and rows[0][1][2]==f'FAP{lv}' and rows[0][1][4]=='proba','MATRIX_HEADER')
                for n,(code,label,fap,fl,prob) in rows[1:]:
                    p=Decimal(prob);need(p.is_finite() and 0<=p<=1,'MATRIX_PROBABILITY');canon=fap;status='EXACT'
                    if key=='current':
                        v=current.pop((sheet,n),None);need(v is not None and v[:4]==(code,label,fap,fl) and abs(v[4]-p)<=TOL,'MATRIX_SNAPSHOT_DRIFT')
                    else:
                        v=historic.pop((sheet,n),None);need(v is not None and v[:3]==(scheme,code,fap) and abs(v[3]-p)<=TOL,'MATRIX_SNAPSHOT_DRIFT');canon,status=v[4:];need(status in ('EXACT','CASE_ONLY_REVIEW'),'MATRIX_TARGET_STATUS')
                        if status=='CASE_ONLY_REVIEW':
                            need(canon!=fap and canon.casefold()==fap.casefold() and sum(c.casefold()==fap.casefold() for c in codes[lv])==1,'MATRIX_CASE_COLLISION');case_count+=1
                        else:need(canon==fap,'MATRIX_TARGET_STATUS')
                    need(canon in codes[lv],'MATRIX_UNKNOWN_TARGET'); identity=(scheme,lv,code,fap);need(identity not in observed,'MATRIX_DUPLICATE');observed.add(identity)
                    k=(scheme,lv,code);self.labels.setdefault(k,label);need(self.labels[k]==label,'MATRIX_LABEL_DRIFT')
                    r={'source_code':code,'source_label':label,'native_fap':fap,'native_label':fl,'canonical_candidate':canon,'target_status':status,'probability':str(p),'proof':{'sha256':self.pins[key],'sheet':sheet,'row':n,'cell':f'E{n}'}}
                    self.groups[k].append(r);self.by_target[scheme,lv,canon].append(r)
        need(seen=={f'{s}_FAP{l}' for s in SCHEMES for l in LEVELS} and not current and not historic,'MATRIX_COVERAGE')
        self.max_error=max(abs(sum(Decimal(r['probability']) for r in v)-1) for v in self.groups.values());need(self.max_error<=TOL,'MATRIX_MASS')
        self.case_count=case_count
    def audit(self):
        return {'publication':BLOCK,'snapshot_sha256':self.snapshot,'matrix_sha256':self.pins,'groups':len(self.groups),'rows':sum(map(len,self.groups.values())),'case_only_review':self.case_count,'missing_native_labels':sum(r['native_label'] is None for v in self.groups.values() for r in v),'max_probability_sum_error':str(self.max_error),'coverage':[{'scheme':s,'level':l,'source_codes':sum(k[:2]==(s,l) for k in self.groups),'rows':sum(len(v) for k,v in self.groups.items() if k[:2]==(s,l)),'target_codes':sum(k[:2]==(s,l) for k in self.by_target)} for s in SCHEMES for l in LEVELS],'individual_inference':False,'inverse_probability':False,'long_series_qualified':False}
    @staticmethod
    def scope(scheme,level):
        need(scheme in SCHEMES and type(level)==int and level in LEVELS,'MATRIX_SCOPE')
        return {'scheme':scheme,'level':level,'sample_period':SCHEMES[scheme],'publication':BLOCK,'interpretation':'P(FAP2021 | source code), observed survey distribution; not worker-level assignment or current sector weights','historical_warning':'Dares: not reliable for individual inference or robust long series; broad FAP22/86 exploratory aggregates only' if scheme!='PCS2020' else None,'inverse_probability':None,'economic_impact':None,'technology_eligibility':None}
    def search(self,scheme,level,q='',limit=40,offset=0):
        bounded(q,limit,offset);scope=self.scope(scheme,level);terms=norm(q).split();rows=[{'id':k[2],'label':label,'relations':len(self.groups[k])} for k,label in self.labels.items() if k[:2]==(scheme,level) and all(t in norm(k[2]+' '+label) for t in terms)];rows.sort(key=lambda r:r['id']);return {**scope,'total':len(rows),'rows':rows[offset:offset+limit],'next_offset':offset+limit if offset+limit<len(rows) else None}
    def distribution(self,scheme,level,id):
        scope=self.scope(scheme,level);k=(scheme,level,id);need(k in self.groups,'MATRIX_UNKNOWN_CODE');rows=sorted(self.groups[k],key=lambda r:(-Decimal(r['probability']),r['native_fap']));return {**scope,'id':id,'label':self.labels[k],'rows':rows,'sum':str(sum(Decimal(r['probability']) for r in rows)),'status':'DESCRIPTIVE_ONLY' if scheme=='PCS2020' else 'HISTORICAL_CANDIDATES_ONLY' if level in (228,341) else 'HISTORICAL_AGGREGATE_EXPLORATION_ONLY'}
    def dispatch(self,path,q):
        if path=='/api/work/fap-matrix/audit' and not q:return self.audit()
        args={k:int(v) if k in ('level','limit','offset') else v for k,v in q.items()}
        if path=='/api/work/fap-matrix/search' and {'scheme','level'}<=set(q)<={'scheme','level','q','limit','offset'}:return self.search(**args)
        if path=='/api/work/fap-matrix/distribution' and set(q)=={'scheme','level','id'}:return self.distribution(**args)
        raise ValueError('MATRIX_ROUTE')
