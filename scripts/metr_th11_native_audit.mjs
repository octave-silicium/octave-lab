// Audit-only offline replay. No new runtime or production dependency. METR source rows are not redistributed.
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
function audit(raw){
 const keys="alias cloned completed_at equal_task_weight fatal_error_from generation_cost human_cost human_minutes human_score human_source invsqrt_task_weight model run_id scaffold score_binarized score_cont started_at task_family task_id task_source task_version time_limit tokens_count".split(" ");
 const require=(ok,msg)=>{if(!ok)throw Error(msg)};
 require(typeof raw==="string"&&raw.length>0&&raw.endsWith("\n"),"JSONL_END");
 const rows=raw.slice(0,-1).split("\n").map((s,i)=>{const x=JSON.parse(s);require(Object.keys(x).sort().join(" ")===keys.join(" "),"SCHEMA:"+i);return x});
 const ids=new Set(),tasks=new Map(),groups=new Set(),aliases=new Map();
 const quantiles=a=>{let s=a.slice().sort((x,y)=>x-y);let q=p=>{let i=(s.length-1)*p,f=Math.floor(i);return s.length?s[f]+(s[Math.min(f+1,s.length-1)]-s[f])*(i-f):null};return {n:s.length,min:s[0]??null,p50:q(.5),p95:q(.95),max:s.at(-1)??null}};
 const tally=(a,key)=>{let m=new Map;for(const x of a){let k=String(x[key]);m.set(k,(m.get(k)||0)+1)}return Object.fromEntries([...m].sort((a,b)=>a[0].localeCompare(b[0],"en")))};
 const finite=x=>typeof x==="number"&&Number.isFinite(x);
 const text=x=>typeof x==="string"&&x.length>0;
 for(const x of rows){
   require((text(x.run_id)||finite(x.run_id))&&!ids.has(JSON.stringify(x.run_id)),"RUN_ID");ids.add(JSON.stringify(x.run_id));
   for(const k of ["alias","model","task_id","task_family","task_source","human_source"])require(text(x[k]),"IDENTITY:"+k);
   require((x.alias==="human")===(x.model==="human"),"HUMAN_ID");
   require([0,1].includes(x.score_binarized)&&finite(x.score_cont)&&x.score_cont>=0&&x.score_cont<=1,"SCORE");
   for(const k of ["human_minutes","human_score","human_cost","equal_task_weight","invsqrt_task_weight"])require(finite(x[k])&&x[k]>0,"REFERENCE:"+k);
   for(const k of ["generation_cost","started_at","completed_at","tokens_count","time_limit","cloned"])require(x[k]===null||(finite(x[k])&&x[k]>=0),"NUMERIC:"+k);
   for(const k of ["fatal_error_from","scaffold","task_version"])require(x[k]===null||text(x[k]),"OPTIONAL_STRING:"+k);
   if(x.started_at!==null&&x.completed_at!==null)require(x.completed_at>=x.started_at,"TIME_ORDER");
   let prior=tasks.get(x.task_id);let t=[x.task_family,x.task_source,x.human_minutes,x.human_score,x.human_cost,x.human_source];
   if(prior)require(JSON.stringify(prior.reference)===JSON.stringify(t),"TASK_REFERENCE_DRIFT");else{prior={reference:t,human:0,agent:0};tasks.set(x.task_id,prior)}
   prior[x.model==="human"?"human":"agent"]++;
   groups.add(JSON.stringify([x.alias,x.model,x.scaffold,x.task_id,x.task_version]));
   if(!aliases.has(x.alias))aliases.set(x.alias,[]);aliases.get(x.alias).push(x);
 }
 const summarize=a=>{const time=a.filter(x=>x.started_at>0&&x.completed_at>=x.started_at),cost=a.filter(x=>x.generation_cost>0);return {n:a.length,success:a.filter(x=>x.score_binarized===1).length,failure:a.filter(x=>x.score_binarized===0).length,fatal:a.filter(x=>x.fatal_error_from!==null).length,fatal_success:a.filter(x=>x.fatal_error_from!==null&&x.score_binarized===1).length,cost_missing:a.filter(x=>x.generation_cost===null).length,cost_zero:a.filter(x=>x.generation_cost===0).length,cost_positive:cost.length,token_missing:a.filter(x=>x.tokens_count===null).length,time_missing:a.filter(x=>x.started_at===null||x.completed_at===null).length,time_zero:a.filter(x=>x.started_at===0||x.completed_at===0).length,time_valid:time.length,wall_minutes:quantiles(time.map(x=>(x.completed_at-x.started_at)/60000)),positive_cost_usd:quantiles(cost.map(x=>x.generation_cost)),cost_positive_success:cost.filter(x=>x.score_binarized===1).length,first_valid_start:time.length?new Date(Math.min(...time.map(x=>x.started_at))).toISOString():null,last_valid_end:time.length?new Date(Math.max(...time.map(x=>x.completed_at))).toISOString():null}};
 const agents=rows.filter(x=>x.model!=="human"), humans=rows.filter(x=>x.model==="human");
 const dims={};for(const k of keys){let a=rows.map(x=>x[k]),v=a.filter(x=>x!==null);dims[k]={nulls:a.length-v.length,types:[...new Set(v.map(x=>typeof x))].sort(),distinct:new Set(v).size};if(v.length&&v.every(finite))dims[k].range=[Math.min(...v),Math.max(...v)]}
 const suites={};for(const k of [...new Set(agents.map(x=>x.task_source))].sort())suites[k]=summarize(agents.filter(x=>x.task_source===k));
 const models={};for(const k of [...aliases.keys()].sort()){const a=aliases.get(k);models[k]={...summarize(a),task_count:new Set(a.map(x=>x.task_id)).size,scaffold_counts:tally(a,"scaffold"),suite_counts:tally(a,"task_source"),native_weighted_success_equal:a.reduce((s,x)=>s+x.equal_task_weight*x.score_binarized,0)/a.reduce((s,x)=>s+x.equal_task_weight,0),native_weighted_success_diversity:a.reduce((s,x)=>s+x.invsqrt_task_weight*x.score_binarized,0)/a.reduce((s,x)=>s+x.invsqrt_task_weight,0)}}
 const taskList=[...tasks.values()];
 return {rows:rows.length,typed_unique_run_ids:ids.size,native_fields:dims,task_ids:tasks.size,task_families:new Set(rows.map(x=>x.task_family)).size,alias_count:aliases.size,model_count:new Set(rows.map(x=>x.model)).size,configuration_task_version_groups:groups.size,task_reference_consistency:true,task_baseline_source_counts:taskList.reduce((a,x)=>(a[x.reference[5]]=(a[x.reference[5]]||0)+1,a),{}),tasks_with_human_and_ai:taskList.filter(x=>x.human&&x.agent).length,tasks_only_ai:taskList.filter(x=>!x.human&&x.agent).length,agents:summarize(agents),humans:summarize(humans),suites,models,fatal_flags:tally(rows,"fatal_error_from"),scaffolds:tally(rows,"scaffold"),native_score_vs_naive_threshold_disagreements:rows.filter(x=>x.score_binarized!==Number(x.score_cont>=x.human_score)).length,publication:"BLOCK_PUBLICATION",economic_transfer:"NOT_ESTABLISHED"};
}
function selfTest(){
 const a={alias:"agent",cloned:0,completed_at:120000,equal_task_weight:1,fatal_error_from:null,generation_cost:0,human_cost:10,human_minutes:2,human_score:1,human_source:"baseline",invsqrt_task_weight:1,model:"a",run_id:"one",scaffold:"s",score_binarized:1,score_cont:1,started_at:60000,task_family:"f",task_id:"t",task_source:"HCAST",task_version:"1",time_limit:null,tokens_count:1};
 const json=(...r)=>r.map(x=>JSON.stringify(x)).join("\n")+"\n",check=(x)=>{if(!x)throw Error("SELF_TEST")},fail=(s)=>{try{audit(s)}catch(e){return true}return false};
 const b={...a,run_id:2,generation_cost:2,fatal_error_from:"usageLimits",started_at:null,completed_at:null,tokens_count:null};
 let x=audit(json(a,b));check(x.rows===2&&x.agents.cost_zero===1&&x.agents.cost_positive===1);check(x.agents.fatal_success===1&&x.agents.time_missing===1);check(x.agents.wall_minutes.n===1&&x.agents.positive_cost_usd.p50===2);
 check(fail(json(a,a)));check(fail(json({...a,score_binarized:2})));check(fail(json(a,{...b,human_minutes:3})));check(fail(json({...a,started_at:180000})));check(fail(json({...a,extra:1})));check(fail(json({...a,alias:"human"})));check(fail(json({...a,generation_cost:-1})));check(audit(json(a,{...b,run_id:1},{...b,run_id:"1"})).typed_unique_run_ids===3);
 return 11;
}
const PIN="609f904f4b6ae32129388da89d036e00bac511ad94223d2be1e58fc2b45b55cd";
if(process.argv[2]==="--self-test"){console.log(JSON.stringify({tests:selfTest(),status:"PASS"}));}else{if(process.argv.length!==3)throw Error("Usage: node scripts/metr_th11_native_audit.mjs <pinned runs.jsonl>");const raw=readFileSync(process.argv[2]);if(createHash("sha256").update(raw).digest("hex")!==PIN)throw Error("SOURCE_HASH");console.log(JSON.stringify(audit(raw.toString("utf8")),null,2));}
