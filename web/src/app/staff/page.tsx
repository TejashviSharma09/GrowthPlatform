"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import Operations from "@/components/operations";

type Lead = { id: string; reference: string; email: string; source: string; status: string; version: number; due_at: string; assigned_membership_id: string | null };
type ImportResult = { batch_id: string; plan_hash: string; accepted: number; rejected: { row: number; reason: string }[]; committed: boolean; rejected_csv: string };
type Report = { counts: Record<string, number>; overdue: number };
const transitions: Record<string, string[]> = { new: ["assigned", "lost"], assigned: ["contacted", "lost"], contacted: ["qualified", "lost"], qualified: ["won", "lost"], won: [], lost: [] };

export default function StaffPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [csrf, setCsrf] = useState("");
  const [tenant, setTenant] = useState("");
  const [branch, setBranch] = useState("");
  const [member, setMember] = useState("");
  const [outcome, setOutcome] = useState("");
  const [reason, setReason] = useState("no_reply");
  const [rows, setRows] = useState<Lead[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [csv, setCsv] = useState("email,offer,preferred_date\ndemo@example.com,haircut,");
  const [emailColumn, setEmailColumn] = useState("email");
  const [offerColumn, setOfferColumn] = useState("offer");
  const [dateColumn, setDateColumn] = useState("preferred_date");
  const [batch, setBatch] = useState("");
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [message, setMessage] = useState("");
  function resetImport() { setBatch(""); setPreview(null); }
  function runImport(dry: boolean) {
    const id = batch || crypto.randomUUID();
    setBatch(id);
    void run(async () => {
      const result = await call("imports?" + params(), "POST", { batch_id: id, csv_text: csv, mapping: { email: emailColumn, offer: offerColumn, preferred_date: dateColumn || null }, dry_run: dry, expected_plan_hash: dry ? null : preview?.plan_hash });
      setPreview(result);
      if (result.committed) await load();
    });
  }
  function exportRejected() {
    if (!preview) return;
    const url = URL.createObjectURL(new Blob([preview.rejected_csv], { type: "text/csv" }));
    const link = document.createElement("a"); link.href = url; link.download = "rejected-rows.csv"; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const params = () => new URLSearchParams({ tenant, branch });
  async function call(path: string, method = "GET", body?: object) {
    const response = await fetch("/api/staff/" + path, { method, cache: "no-store", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(12000) });
    if (!response.ok) throw new Error(response.status === 409 ? "Lead changed. Refresh the queue." : "Request rejected or unavailable (" + response.status + ").");
    return response.status === 204 ? null : await response.json();
  }
  async function run(task: () => Promise<void>) {
    setBusy(true); setError("");
    try { await task(); } catch (e) { setError(e instanceof Error ? e.message : "Request failed."); } finally { setBusy(false); }
  }
  async function load(start = 0) {
    const p = params(); p.set("offset", String(start)); if (filter) p.set("status", filter);
    setRows(await call("leads?" + p)); setOffset(start);
  }
  function login(e: FormEvent) {
    e.preventDefault();
    void run(async () => { const result = await call("auth/login", "POST", { username, password, code }); setCsrf(result.csrf_token); setPassword(""); setCode(""); });
  }
  function change(row: Lead, status: string) {
    void run(async () => { await call("leads/" + row.id + "?" + params(), "PATCH", { expected_version: row.version, status, ...(status === "assigned" ? { assignee: member } : {}), ...(status === "lost" ? { reason } : {}), ...(status === "won" ? { outcome_ref: outcome } : {}) }); await load(offset); });
  }
  return <main className="studio-shell"><header className="studio-header"><Link href="/">GrowthPlatform</Link><span>Staff workspace</span></header><h1 className="text-3xl font-bold">Lead queue</h1>
    <p className="studio-notice">Local synthetic data only. Sign in with your Phase 2 test identity.</p>
    {!csrf ? <form className="studio-card" onSubmit={login}><label>Username<input required value={username} onChange={e => setUsername(e.target.value)} autoComplete="username"/></label><label>Password<input required type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password"/></label><label>MFA code<input required value={code} onChange={e => setCode(e.target.value)} inputMode="numeric" autoComplete="one-time-code"/></label><button className="studio-button" disabled={busy}>Sign in</button></form> : <>
      <section className="studio-card"><label>Tenant UUID<input value={tenant} onChange={e => {setTenant(e.target.value); setRows([]); setReport(null); resetImport();}}/></label><label>Branch UUID<input value={branch} onChange={e => {setBranch(e.target.value); setRows([]); setReport(null); resetImport();}}/></label><div className="studio-actions"><button disabled={busy} onClick={() => void run(() => load())}>Load queue</button><button disabled={busy} onClick={() => void run(async () => setReport(await call("reports/lead-funnel?" + params())))}>Owner report</button><button disabled={busy} onClick={() => void run(async () => { await call("auth/logout", "POST", {}); setCsrf(""); setRows([]); setReport(null); resetImport(); setMessage(""); })}>Sign out</button></div>
      <label>Filter status<select value={filter} onChange={e => setFilter(e.target.value)}><option value="">All</option>{Object.keys(transitions).map(s => <option key={s}>{s}</option>)}</select></label><label>Assignee membership UUID (manager)<input value={member} onChange={e => setMember(e.target.value)}/></label><label>Loss reason<select value={reason} onChange={e => setReason(e.target.value)}>{["timing","price","unavailable","no_reply","other"].map(s => <option key={s}>{s}</option>)}</select></label><label>Manual outcome reference<input value={outcome} onChange={e => setOutcome(e.target.value)}/></label></section>
      <Operations key={tenant + ":" + branch} tenant={tenant} branch={branch} csrf={csrf} />
      <section className="studio-card"><h2>Follow-up operations</h2><p>Manager or owner only. Use the assignee field as the authorized backup membership.</p><div className="studio-actions"><button disabled={busy} onClick={() => void run(async () => { const r = await call("leads/handover?" + params(), "POST", { backup_membership_id: member }); setMessage("Handed over " + r.handed_over + " overdue leads."); await load(); })}>Hand over overdue</button><button disabled={busy} onClick={() => void run(async () => { const r = await call("outbox/ack?" + params(), "POST", {}); setMessage("Acknowledged " + r.acknowledged + " demo events; no messages sent."); })}>Acknowledge outbox</button></div><p role="status">{message}</p></section>
      <section className="studio-card"><h2>CSV import</h2><p>Only synthetic addresses. Preview duplicates and rejected rows before committing.</p><label>CSV text<textarea className="border rounded p-3 min-h-32" value={csv} onChange={e => {setCsv(e.target.value); resetImport();}} maxLength={32000}/></label><label>Email column<input value={emailColumn} onChange={e => {setEmailColumn(e.target.value);resetImport();}}/></label><label>Offer slug column<input value={offerColumn} onChange={e => {setOfferColumn(e.target.value);resetImport();}}/></label><label>Optional date column<input value={dateColumn} onChange={e => {setDateColumn(e.target.value);resetImport();}}/></label><div className="studio-actions"><button disabled={busy} onClick={() => runImport(true)}>Preview / dry run</button><button disabled={busy || !preview || preview.committed} onClick={() => runImport(false)}>Commit approved rows</button><button disabled={!preview} onClick={exportRejected}>Export rejected rows</button></div>{preview && <div role="status"><p>Batch: {preview.batch_id}</p><p>{preview.committed ? "Committed" : "Preview"}: {preview.accepted} accepted, {preview.rejected.length} rejected</p>{preview.rejected.map(r => <p key={r.row}>Row {r.row}: {r.reason}</p>)}</div>}</section>
      {report && <section className="studio-card"><h2>Lead funnel</h2><p>Overdue: {report.overdue}</p><p>Won outcomes are manually attested; all open outcomes are unknown.</p>{Object.entries(report.counts).map(([s,n]) => <p key={s}>{s}: {n}</p>)}</section>}
      <section aria-label="Queue"><h2>Requests</h2>{!rows.length && <p>No loaded leads.</p>}{rows.map(row => <article className="studio-card mb-3" key={row.id}><strong>{row.status} · {row.source}</strong><p>{row.email}</p><p>Ref: {row.reference}</p><p>Due: {new Date(row.due_at).toLocaleString("en-IN", {timeZone:"Asia/Kolkata"})} · version {row.version}</p><div className="studio-actions">{(transitions[row.status] ?? []).map(s => <button key={s} disabled={busy} onClick={() => change(row,s)}>{s}</button>)}{!["won","lost"].includes(row.status) && <button disabled={busy} onClick={() => void run(async () => { await call("leads/" + row.id + "/activities?" + params(),"POST",{expected_version:row.version, kind:"snooze",detail:"staff_busy",snooze_until:new Date(Date.now()+3600000).toISOString()}); await load(offset); })}>Snooze 1 hour</button>}</div></article>)}<div className="studio-actions"><button disabled={busy || offset===0} onClick={() => void run(() => load(Math.max(0,offset-50)))}>Previous</button><button disabled={busy || rows.length<50} onClick={() => void run(() => load(offset+50))}>Next</button></div></section>
    </>}
    {error && <p className="studio-error" role="alert">{error}</p>}
  </main>;
}
