"""VERTICAL-001 read-only native TES context. No new economic engine or task mapping."""
from hashlib import sha256
from pathlib import Path
import io, json, zipfile
import openpyxl
from .audit_tes_a38 import audit, SHA, SOURCE, CODES

BLOCK = 'BLOCK_PUBLICATION'

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def build(path):
    """Replay existing G4 audit before exposing product-to-branch native flows."""
    checked = audit(path)
    require(checked['sha256'] == SHA and checked['publication'] == BLOCK, 'TES_AUDIT')
    raw = Path(path).read_bytes()
    if Path(path).suffix == '.zip':
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            raw = z.read('TES_symetrique_A38_2022DEF_fr.xlsx')
    require(sha256(raw).hexdigest() == SHA, 'SOURCE_HASH')
    _, domestic, imports = openpyxl.load_workbook(io.BytesIO(raw), data_only=True).worksheets
    codes = list(CODES)
    labels = {c: domestic.cell(11+i, 2).value for i, c in enumerate(codes)}
    rows = []
    for origin, sheet, start in [('DOMESTIC', domestic, 45), ('IMPORTED', imports, 10)]:
        for i, product in enumerate(codes):
            for j, branch in enumerate(codes):
                cell = sheet.cell(11+i, start+j)
                rows.append({'origin': origin, 'product': product, 'buying_branch': branch,
                             'value': float(cell.value), 'locator': sheet.title+'!'+cell.coordinate})
    totals = {o: sum(r['value'] for r in rows if r['origin']==o) for o in ('DOMESTIC','IMPORTED')}
    for origin, key in [('DOMESTIC','domestic_intermediate'), ('IMPORTED','imported_intermediate')]:
        expected = checked['totals'][key]
        require(abs(totals[origin]-expected) <= 1e-10*max(1,abs(expected)), 'TES_TOTAL')
    result = {'study':'VERTICAL-001','source':SOURCE,'source_sha256':SHA,'year':2022,
              'base':2020,'vintage':'FINAL','geography':'FR','classification':'A38',
              'unit':'EUR million current basic prices','codes':codes,'labels':labels,
              'rows':rows,'totals':totals,
              'evidence':'OBSERVED_NATIONAL_ACCOUNTS_CONTEXT_NOT_ENGINE_ADMISSION',
              'occupation_sector_join':'NOT_ESTABLISHED','process_sector_join':'NOT_ESTABLISHED',
              'ai_attributable_flow':None,'economic_impact':None,'publication':BLOCK,
              'limits':['Product rows and buying industry columns are distinct; even equal codes do not identify firm-to-firm transactions.',
                        'Domestic and imported intermediate uses, not all purchases; basic prices exclude product taxes and margins.',
                        '2022 final national accounts, not current supply chains or evidence of AI adoption.',
                        'No occupation, workplace process, technology, causal or forecast inference.']}
    return {'result':result,'sha256':digest(result)}

def view(bundle, axis, code, origin='ALL'):
    """All native counterpart cells, including recorded zeros; zero total => null share."""
    require(isinstance(bundle,dict) and set(bundle)=={'result','sha256'},'BUNDLE')
    p=bundle['result']
    require(bundle['sha256']==digest(p) and p['publication']==BLOCK and p['source_sha256']==SHA,'BUNDLE_PIN')
    require(axis in ('BUYING_BRANCH','PRODUCT') and code in p['codes'] and origin in ('ALL','DOMESTIC','IMPORTED'),'VIEW_SCOPE')
    field='buying_branch' if axis=='BUYING_BRANCH' else 'product'
    other='product' if axis=='BUYING_BRANCH' else 'buying_branch'
    selected=[r for r in p['rows'] if r[field]==code and (origin=='ALL' or r['origin']==origin)]
    total=sum(r['value'] for r in selected)
    rows=[{**r,'counterpart_label':p['labels'][r[other]],
           'share_of_selected_intermediate_total':r['value']/total if total else None}
          for r in sorted(selected,key=lambda r:(-r['value'],r['origin'],r[other]))]
    return {'axis':axis,'code':code,'label':p['labels'][code],'origin':origin,'year':p['year'],
            'geography':p['geography'],'unit':p['unit'],'total':total,'rows':rows,
            'source_sha256':p['source_sha256'],'bundle_sha256':bundle['sha256'],
            'denominator':'Sum of selected intermediate-use cells only; not total output or total expenditure.',
            'limits':p['limits'],'publication':BLOCK,'economic_impact':None}
