"""L01 descriptive evidence: pinned physical benchmark, native provider-use bridge.
No automatic action eligibility, occupational inference or release.
"""
import csv, hashlib, io, json, zipfile
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from .l01_usage_bridge import task_index, normalize, require, sha

ROBO_REPORT_SHA='c489e7947470aad5572779544915569c41b0366f88938c0feddcaad054d6f799'
TASKS=(('T1','W1','Ordered bottle knockdown'),('T2','W1','Bimanual writing'),('T3','W1','Cable untangling and layout'),('T4','ARX5','Select and place larger block'),('T5','ARX5','Select and place blue-clothed doll'),('T6','ARX5','Reposition one stick to correct equation'))
# Counts transcribed from Figure 3, p.6; denominators from section 2.4 (five each).
# Cross-check against section 3.2 and 3.3 totals. Not individual rollout records.
ROBO_COUNTS={
 'gpt-6.2-astra':(5,1,0,5,5,5),'claude-fable-5-2':(4,1,0,5,5,5),
 'gemini-4-neon':(5,2,0,5,5,2),'gpt-6-astra':(5,0,0,5,5,4),
 'gpt-6.1-sol':(4,0,0,5,5,4),'gemini-4-argon':(4,0,0,5,5,3),
 'claude-opus-5-5':(4,0,0,5,2,2),'qwen4-max':(3,0,0,4,2,0),
 'kimi-k3.1-pro':(1,0,0,4,0,0),'qwen3.8-max':(1,0,0,4,0,0),
 'deepseek-v4.1-flash':(0,0,0,2,0,0)}

def robot_matrix(report_raw, expected=ROBO_REPORT_SHA):
    require(expected==ROBO_REPORT_SHA and sha(report_raw)==expected,'ROBO_REPORT_PIN')
    rows=[]
    for model,counts in ROBO_COUNTS.items():
        require(len(counts)==len(TASKS) and all(type(k) is int and 0<=k<=5 for k in counts),'ROBO_COUNTS')
        for (task,platform,description),k in zip(TASKS,counts):
            rows.append({'system_label':model,'task_id':task,'task_description':description,'platform':platform,'successes':k,'attempts':5,'failures':5-k,'protocol':'ROBOCHALLENGE_ZERO_INITIAL_RELEASE','evidence_type':'OBSERVED_CONTROLLED_PHYSICAL_BENCHMARK','locator':'p.6 Figure 3; p.3 section 2.4; p.4 Table 2','source_sha256':expected,'human_context':'operator setup and resets; infrastructure failures may be rerun','capability_eligibility':'NOT_ESTABLISHED','publication':'BLOCK_PUBLICATION'})
    task_counts=[sum(r['successes'] for r in rows if r['task_id']==t[0]) for t in TASKS]
    require(len(rows)==66 and sum(r['attempts'] for r in rows)==330 and task_counts==[36,4,0,49,34,25] and sum(task_counts)==148,'ROBO_CROSSCHECK')
    return {'rows':rows,'task_totals':[{ 'task_id':t[0], 'successes':k,'attempts':55,'failures':55-k} for t,k in zip(TASKS,task_counts)],'attempts':330,'successes':148,'failures':182,'scope':'Report-transcribed aggregate cells; no raw-rollout, model-only, industrial reliability or TCO claim','publication':'BLOCK_PUBLICATION'}

GEO={'GLOBAL':'global','FRA':'country'}
def claude_usage_rows(csv_stream, expected_sha, onet_raw, onet_sha):
    """Seekable binary stream; exact full-file pin before selecting GLOBAL/FRA leaves."""
    h=hashlib.sha256();csv_stream.seek(0)
    while True:
        chunk=csv_stream.read(1024*1024)
        if not chunk:break
        h.update(chunk)
    require(h.hexdigest()==expected_sha,'CLAUDE_PIN');csv_stream.seek(0)
    ix=task_index(onet_raw,onet_sha);seen=set()
    wrapper=io.TextIOWrapper(csv_stream,encoding='utf-8-sig',newline='')
    try:
        rd=csv.DictReader(wrapper);required={'date_start','date_end','geo_id','geo_level','category_name','hierarchy_level','metric_id','value','node_name','node_external_id'}
        require(required<=set(rd.fieldnames or []),'CLAUDE_SCHEMA')
        for line,r in enumerate(rd,2):
            g=r['geo_id']
            if r['category_name']!='onet' or r['hierarchy_level']!='0' or g not in GEO:continue
            require(r['geo_level']==GEO[g],'CLAUDE_GEO_SCOPE')
            start=date.fromisoformat(r['date_start']);end=date.fromisoformat(r['date_end']);require(start<end,'CLAUDE_PERIOD')
            ident=r['node_external_id'];metric=r['metric_id'];require(ident.isascii() and ident.isdecimal() and bool(metric),'CLAUDE_KEY')
            key=(g,start,end,ident,metric);require(key not in seen,'CLAUDE_DUPLICATE');seen.add(key)
            try:v=Decimal(r['value'])
            except (InvalidOperation,TypeError):raise ValueError('CLAUDE_VALUE') from None
            require(v.is_finite(),'CLAUDE_VALUE')
            if metric=='pct' or metric.endswith('_pct'):require(0<=v<=100,'CLAUDE_PERCENT')
            matches=[x for x in ix.get(ident,[]) if normalize(x['task_text'])==normalize(r['node_name'])]
            status='NATIVE_ID_AND_TEXT' if matches else ('ID_TEXT_MISMATCH' if ident in ix else 'UNKNOWN_TASK_ID')
            yield {'task_id':ident,'source_locator':f'CSV line {line}','metric_id':metric,'value':str(v),'period_start':str(start),'period_end_exclusive':str(end),'geo':g,'geo_level':GEO[g],'source_channel':'CLAUDE_AI_CHAT_COWORK','matches':matches,'link_status':status,'evidence_type':'OBSERVED_PROVIDER_USAGE','capability_eligibility':'NOT_ESTABLISHED','adoption_population':'PROVIDER_SAMPLE_ONLY','publication':'BLOCK_PUBLICATION'}
    finally:wrapper.detach()

def usage_summary(rows):
    a=defaultdict(lambda:{'counts':Counter(),'ids':set(),'linked':set(),'occupations':set(),'metrics':set(),'periods':set()})
    for r in rows:
        x=a[r['geo']];x['counts'][r['link_status']]+=1;x['ids'].add(r['task_id']);x['metrics'].add(r['metric_id']);x['periods'].add((r['period_start'],r['period_end_exclusive']))
        if r['matches']:x['linked'].add(r['task_id']);x['occupations'].update(m['onet_soc'] for m in r['matches'])
    return {g:{'rows':sum(x['counts'].values()),'link_counts':dict(x['counts']),'task_ids':len(x['ids']),'linked_task_ids':len(x['linked']),'occupation_ids':len(x['occupations']),'metrics':sorted(x['metrics']),'periods':sorted(x['periods']),'scope':'Provider sample, no representative workforce inference','publication':'BLOCK_PUBLICATION'} for g,x in sorted(a.items())}
