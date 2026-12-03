"""L01/L02: native Anthropic usage evidence to O*NET task, not capability or displacement.
No fuzzy crosswalk, inference of worker share, or automatic admission.
"""
import csv,hashlib,io,unicodedata
from collections import defaultdict,Counter
from datetime import date
from decimal import Decimal,InvalidOperation

def require(ok,reason):
    if not ok: raise ValueError(reason)

def sha(raw):return hashlib.sha256(raw).hexdigest()
def normalize(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())

def task_index(raw,expected_sha):
    require(sha(raw)==expected_sha,'ONET_PIN')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
    require({'Task ID','Task','O*NET-SOC Code'}<=set(reader.fieldnames or []),'ONET_SCHEMA')
    ix=defaultdict(list); seen=set()
    for r in reader:
        ident=r['Task ID'];text=r['Task'];soc=r['O*NET-SOC Code']
        require(ident.isascii() and ident.isdecimal() and bool(normalize(text)) and bool(soc),'ONET_ROW')
        key=(ident,soc);require(key not in seen,'ONET_DUPLICATE');seen.add(key)
        ix[ident].append({'onet_soc':soc,'task_text':text})
    return dict(ix)

def usage_rows(raw,expected_sha,onet_raw,onet_sha):
    require(sha(raw)==expected_sha,'USAGE_PIN');ix=task_index(onet_raw,onet_sha)
    rd=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
    required={'date_start','date_end','geo_id','geo_level','category_name','hierarchy_level','metric_id','value','node_name','node_external_id'}
    require(required<=set(rd.fieldnames or []),'USAGE_SCHEMA');seen=set()
    for line,r in enumerate(rd,2):
        if r['category_name']!='onet' or r['hierarchy_level']!='0':continue
        require(r['geo_id']=='GLOBAL' and r['geo_level']=='global','USAGE_SCOPE')
        start=date.fromisoformat(r['date_start']);end=date.fromisoformat(r['date_end']);require(start<end,'USAGE_PERIOD')
        ident=r['node_external_id'];metric=r['metric_id'];require(ident.isascii() and ident.isdecimal() and bool(metric),'USAGE_KEY')
        k=(start,end,r['geo_id'],ident,metric);require(k not in seen,'USAGE_DUPLICATE');seen.add(k)
        try: v=Decimal(r['value'])
        except (InvalidOperation,TypeError):raise ValueError('USAGE_VALUE') from None
        require(v.is_finite(),'USAGE_VALUE')
        if metric=='pct' or metric.endswith('_pct'):require(0<=v<=100,'USAGE_PERCENT')
        matches=[x for x in ix.get(ident,[]) if normalize(x['task_text'])==normalize(r['node_name'])]
        state='NATIVE_ID_AND_TEXT' if matches else ('ID_TEXT_MISMATCH' if ident in ix else 'UNKNOWN_TASK_ID')
        yield {'task_id':ident,'source_locator':f'CSV line {line}','metric_id':metric,'value':str(v),'period_start':str(start),'period_end_exclusive':str(end),'geo':'GLOBAL','source_channel':'ANTHROPIC_1P_API_EXCLUDING_CLAUDE_CODE','matches':matches,'link_status':state,'evidence_type':'OBSERVED_PROVIDER_USAGE','capability_eligibility':'NOT_ESTABLISHED','adoption_population':'PROVIDER_SAMPLE_ONLY','publication':'BLOCK_PUBLICATION'}

def summarize(rows):
    counts=Counter();ids=set();linked=set();unmatched=set();socs=set();periods=set();metrics=set()
    for r in rows:
        counts[r['link_status']]+=1;ids.add(r['task_id']);periods.add((r['period_start'],r['period_end_exclusive']));metrics.add(r['metric_id'])
        if r['matches']:
            linked.add(r['task_id']);socs.update(x['onet_soc'] for x in r['matches'])
        else:unmatched.add(r['task_id'])
    return {'native_rows':sum(counts.values()),'link_counts':dict(counts),'distinct_task_ids':len(ids),'linked_task_ids':len(linked),'unmatched_task_ids':len(unmatched),'occupation_ids_with_linked_tasks':len(socs),'periods':sorted(periods),'metrics':len(metrics),'evidence_type':'OBSERVED_PROVIDER_USAGE','capability_eligibility':'NOT_ESTABLISHED','publication':'BLOCK_PUBLICATION'}
