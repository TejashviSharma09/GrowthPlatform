"use client";

import { useRef, useState } from "react";

type Ratio = { numerator:number; denominator:number; percent:number|null; status:string };
type Owner = { qualified:number; booked:number; conversion:Ratio; unresolved:Ratio; repeat:Ratio;
  no_show:Ratio; coverage:string; last_sync:string|null; campaign_spend_minor:number|null;
  staff_minutes:number|null; digest:string; period:{start:string;end:string;timezone:string;source:string};
  collections:{currency:string;captured_minor:number;refunded_minor:number;net_minor:number};
  response_minutes:{median:number|null;p90:number|null;denominator:number} };
type Staff = { membership_id:string; rows:{id:string;status:string;due_at:string;assigned_membership_id:string|null}[] };
type Manager = { counts:Record<string,number>; approvals:{id:string;rule:string;due_at:string}[] };
const money=(n:number)=>new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR"}).format(n/100);
const ratio=(r:Ratio)=>r.percent===null?"Insufficient data":r.percent+"% ("+r.numerator+"/"+r.denominator+")";

export default function Operations({tenant,branch,csrf}:{tenant:string;branch:string;csrf:string}){
  const [staff,setStaff]=useState<Staff|null>(null);
  const [manager,setManager]=useState<Manager|null>(null);
  const [owner,setOwner]=useState<Owner|null>(null);
  const [detail,setDetail]=useState<Record<string,unknown>[]|null>(null);
  const [source,setSource]=useState("");
  const [days,setDays]=useState("90");
  const [minutes,setMinutes]=useState("15");
  const [notice,setNotice]=useState("");
  const timeRetry=useRef<{lead_id:string;minutes:number;operation_key:string;occurred_at:string}|null>(null);
  async function recordTime(lead_id:string){
    const n=Number(minutes);
    if(!Number.isInteger(n)||n<1||n>480){setError("Enter 1–480 whole minutes.");return;}
    setError("");setNotice("");setBusy(true);
    if(!timeRetry.current||timeRetry.current.lead_id!==lead_id||timeRetry.current.minutes!==n)
      timeRetry.current={lead_id,minutes:n,operation_key:crypto.randomUUID(),occurred_at:new Date().toISOString()};
    try{
      const r=await fetch("/api/staff/operations/commercial/staff-time?"+new URLSearchParams({tenant,branch}),{
        method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},
        body:JSON.stringify(timeRetry.current),signal:AbortSignal.timeout(12000)});
      if(!r.ok)throw new Error("Time entry rejected ("+r.status+").");
      timeRetry.current=null;setNotice("Work time recorded.");
    }catch(e){setError(e instanceof Error?e.message:"Time entry unavailable.");}finally{setBusy(false);}
  }
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function load(view:string, basis?:string){
    setBusy(true);setError("");
    if(!basis){setStaff(null);setManager(null);setOwner(null);setDetail(null);}
    const query=new URLSearchParams({tenant,branch,days});
    if(source)query.set("source",source);
    if(basis&&owner){query.set("basis",basis);query.set("start",owner.period.start);query.set("end",owner.period.end);
      query.delete("source");if(owner.period.source!=="all")query.set("source",owner.period.source);}
    try{
      const r=await fetch("/api/staff/operations/"+view+"?"+query,{cache:"no-store",signal:AbortSignal.timeout(12000)});
      if(!r.ok)throw new Error("View unavailable or not authorized ("+r.status+").");
      const data=await r.json();
      if(view==="staff")setStaff(data);
      if(view==="manager")setManager(data);
      if(view==="owner")setOwner(data);
      if(view==="report-details")setDetail(data);
    }catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}
  }
  return <section className="studio-card">
    <h2>Retention and business operations</h2>
    <label>Reporting period<select value={days} onChange={e=>setDays(e.target.value)}><option value="30">30 days</option><option value="90">90 days</option><option value="365">365 days</option></select></label>
    <label>Source<select value={source} onChange={e=>setSource(e.target.value)}><option value="">All local</option><option value="web">Web</option><option value="csv">CSV</option></select></label>
    <div className="studio-actions">{["staff","manager","owner"].map(v=><button key={v} disabled={busy} onClick={()=>void load(v)}>{v} view</button>)}</div>
    {busy&&<p role="status">Loading…</p>}{error&&<p role="alert">{error}</p>}
    {staff&&<div><h3>My work and unassigned requests</h3><label>Minutes worked<input type="number" min="1" max="480" value={minutes} onChange={e=>setMinutes(e.target.value)}/></label>{notice&&<p role="status">{notice}</p>}{staff.rows.length===0&&<p>No open work.</p>}{staff.rows.map(r=><p key={r.id}>{r.status} · {r.assigned_membership_id?"assigned":"unassigned"} · {new Date(r.due_at).toLocaleString("en-IN")} · {r.id} {r.assigned_membership_id===staff.membership_id&&<button disabled={busy} onClick={()=>void recordTime(r.id)}>Record work time</button>}</p>)}<p>Use the lead queue below to record outcomes or callbacks.</p></div>}
    {manager&&<div><h3>Branch workload</h3>{Object.entries(manager.counts).map(([key,n])=><p key={key}>{key.replaceAll("_"," ")}: {n}</p>)}{manager.approvals.map(a=><p key={a.id}>{a.rule} · {a.id} · {new Date(a.due_at).toLocaleString("en-IN")}</p>)}</div>}
    {owner&&<div><h3>Owner report</h3><p>{owner.coverage}</p><p>{owner.period.timezone} · {owner.period.source} · last sync: {owner.last_sync??"not available"}</p>
      <p>Qualified: {owner.qualified} · Booked: {owner.booked}</p><p>Attendance conversion: {ratio(owner.conversion)}</p><p>No-show rate: {ratio(owner.no_show)}</p><p>Repeat rate: {ratio(owner.repeat)}</p><p>Unresolved: {ratio(owner.unresolved)}</p>
      <p>Response time (elapsed minutes): median {owner.response_minutes.median?.toFixed(1)??"—"}, p90 {owner.response_minutes.p90?.toFixed(1)??"—"}; n={owner.response_minutes.denominator}</p>
      <p>Captured: {money(owner.collections.captured_minor)} · Refunded: {money(owner.collections.refunded_minor)} · Net: {money(owner.collections.net_minor)}</p>
      <p>Campaign spend: {owner.campaign_spend_minor===null?"Not available":money(owner.campaign_spend_minor)} · Staff minutes: {owner.staff_minutes??"Not recorded"}</p><p>{owner.digest}</p>
      <div className="studio-actions"><button disabled={busy} onClick={()=>void load("report-details","period")}>Period records</button><button disabled={busy} onClick={()=>void load("report-details","cohort")}>Cohort records</button></div>
      {detail&&<div><h3>First 100 filtered records</h3>{detail.length===0&&<p>No records.</p>}{detail.map((r,i)=><p key={String(r.id??r.lead_id??i)}>{String(r.event_type??r.status)} · {String(r.id??r.lead_id)} · {String(r.occurred_at??r.created_at)}</p>)}</div>}
    </div>}
  </section>;
}
