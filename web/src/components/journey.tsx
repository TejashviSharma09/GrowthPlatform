"use client";

import Link from "next/link";
import { useState, useRef, type FormEvent } from "react";

export type Choice = { id: string; label: string; price_delta_minor: number; duration_delta_minutes: number };
export type Service = { slug: string; name: string; revision_id: string; form_revision: string; price_minor: number | null; duration_minutes: number; variants: Choice[]; modifiers: Choice[] };
export type Studio = { title: string; branch: string; pack: "salon" | "gym"; offers: Service[]; next_contact: string };
export type Receipt = { reference: string; status: string; due_at?: string };
export type RequestBody = { offer_revision: string; form_revision: string; variant_id: string | null; modifier_ids: string[]; answers: { preferred_date?: string }; contact: { email: string }; marketing_opt_in: boolean };
const money = (amount: number | null) => amount === null ? "Request an estimate" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(amount / 100);

export default function Journey({ studio, site, live = false }: { studio: Studio; site: string; live?: boolean }) {
  const [query, setQuery] = useState("");
  const [free, setFree] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [compare, setCompare] = useState(false);
  const [selected, setSelected] = useState<Service | null>(null);
  const [variant, setVariant] = useState("");
  const [modifiers, setModifiers] = useState<string[]>([]);
  const [email, setEmail] = useState("");
  const [date, setDate] = useState("");
  const [marketing, setMarketing] = useState(false);
  const [pending, setPending] = useState(false);
  const [serverTotal, setServerTotal] = useState<{ price_minor: number | null; duration_minutes: number } | null>(null);
  const [error, setError] = useState("");
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [slider, setSlider] = useState(50);
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const inFlight = useRef(false);
  const formRef = useRef<HTMLElement>(null);
  const choices = selected ? [...selected.variants.filter(v => v.id === variant), ...selected.modifiers.filter(m => modifiers.includes(m.id))] : [];
  const total = selected?.price_minor == null ? null : selected.price_minor + choices.reduce((sum, c) => sum + c.price_delta_minor, 0);
  const duration = (selected?.duration_minutes ?? 0) + choices.reduce((sum, c) => sum + c.duration_delta_minutes, 0);
  const filtered = studio.offers.filter(o => o.name.toLowerCase().includes(query.toLowerCase()) && (!free || o.price_minor === 0) && (!compare || saved.includes(o.slug)));
  function choose(offer: Service) {
    setSelected(offer); setServerTotal(null); setVariant(""); setModifiers([]); setReceipt(null); setError("");
    requestAnimationFrame(() => formRef.current?.focus());
  }
  async function verifyEstimate() {
    if (!selected || inFlight.current) return;
    inFlight.current = true; setPending(true); setError("");
    try {
      const response = await fetch("/api/studio/" + encodeURIComponent(site) + "/estimates", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ offer_revision: selected.revision_id, form_revision: selected.form_revision, variant_id: variant || null, modifier_ids: modifiers }), signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw new Error("Selection unavailable. Refresh the catalogue.");
      setServerTotal(await response.json());
    } catch { setError("Could not verify selection. Refresh the catalogue and try again."); }
    finally { inFlight.current = false; setPending(false); }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || inFlight.current) return;
    if (!live) { setReceipt({ reference: "DEMO-PREVIEW", status: "preview only" }); return; }
    const payload: RequestBody = { offer_revision: selected.revision_id, form_revision: selected.form_revision, variant_id: variant || null, modifier_ids: [...modifiers].sort(), answers: date ? { preferred_date: date } : {}, contact: { email: email.trim() }, marketing_opt_in: marketing };
    const body = JSON.stringify(payload);
    if (attempt.current?.body !== body) attempt.current = { body, key: crypto.randomUUID() };
    inFlight.current = true;
    setPending(true); setError("");
    try {
      const result = await fetch("/api/studio/" + encodeURIComponent(site) + "/requests", { method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": attempt.current.key }, body, signal: AbortSignal.timeout(12000) });
      if (!result.ok) throw new Error(result.status === 409 ? "This selection changed. Refresh the catalogue before submitting." : result.status === 422 ? "Check your contact details and preferred date." : "Request not confirmed. Retry with the same details.");
      setReceipt(await result.json() as Receipt);
    } catch (e) {
      setError(e instanceof Error && e.name === "Error" ? e.message : "Request not confirmed. Retry with the same details.");
    } finally { inFlight.current = false; setPending(false); }
  }
  return (
    <main className="studio-shell">
      <header className="studio-header"><Link href="/">GrowthPlatform</Link><span>{studio.branch}</span></header>
      <section className="studio-hero">
        <div><p className="studio-kicker">{studio.pack === "salon" ? "Personal care" : "Movement & strength"}</p><h1>{studio.title}</h1><p>Choose your service, find the right option and send a request.</p><p className="studio-hours">{studio.next_contact}</p><a className="studio-button" href="#catalogue">Explore services</a></div>
        {studio.pack === "salon" ? <div className="studio-visual"><div className="studio-compare" style={{ "--split": slider + "%" } as React.CSSProperties}><span>Before</span><span>After</span></div><label>Compare illustration <input type="range" min="10" max="90" value={slider} onChange={e => setSlider(Number(e.target.value))}/></label></div> : <div className="studio-visual"><strong>Trial class</strong><p>Request a place — staff confirm availability.</p><span className="studio-seat">Availability: on request</span></div>}
      </section>
      {!live && <p className="studio-notice" role="status">Synthetic preview. Requests are not sent or stored. Use test details only.</p>}
      <section id="catalogue" aria-label="Catalogue"><h2>Find your service</h2><div className="studio-filters"><label>Search<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search services"/></label><label className="studio-check"><input type="checkbox" checked={free} onChange={e => setFree(e.target.checked)}/> Free only</label><button type="button" aria-pressed={compare} onClick={() => setCompare(!compare)}>{compare ? "Show all" : "Compare saved (" + saved.length + ")"}</button></div>
        <div className="studio-grid">{filtered.map(o => <article className="studio-card" key={o.slug}><h3>{o.name}</h3><p>{o.duration_minutes} min</p><strong>{money(o.price_minor)}</strong><div className="studio-actions"><button type="button" className="studio-button" disabled={pending} onClick={() => choose(o)}>Choose</button><button type="button" aria-pressed={saved.includes(o.slug)} onClick={() => setSaved(old => old.includes(o.slug) ? old.filter(s => s !== o.slug) : [...old, o.slug])}>{saved.includes(o.slug) ? "Saved" : "Save"}</button></div></article>)}</div>
        {!filtered.length && <div role="status"><p>No services match. Try another search or ask the branch.</p><button type="button" onClick={() => { setFree(false); setQuery(""); setCompare(false); }}>Reset filters</button></div>}
      </section>
      {selected && <section className="studio-card studio-intake" tabIndex={-1} ref={formRef}><h2>{selected.name}</h2>
        {receipt ? <div role="status"><h3>Request {receipt.status}</h3><p>Reference: {receipt.reference}</p>{receipt.due_at && <p>Response expected by {new Date(receipt.due_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}</p>}<p>{live ? "Keep your reference for branch follow-up." : "Nothing was stored."}</p><button type="button" onClick={() => {attempt.current = null; setSelected(null); setEmail(""); setDate(""); setMarketing(false);}}>Back to services</button></div> : <form onSubmit={submit}>
          <fieldset disabled={pending}><legend>Customize your service</legend>{selected.variants.length > 0 && <label>Variation<select value={variant} onChange={e => { setVariant(e.target.value); setServerTotal(null); }}><option value="">Standard</option>{selected.variants.map(v => <option key={v.id} value={v.id}>{v.label} (+{money(v.price_delta_minor)})</option>)}</select></label>}
          {selected.modifiers.map(m => <label className="studio-check" key={m.id}><input type="checkbox" checked={modifiers.includes(m.id)} onChange={() => { setServerTotal(null); setModifiers(old => old.includes(m.id) ? old.filter(x => x !== m.id) : [...old, m.id]); }}/>{m.label} (+{money(m.price_delta_minor)})</label>)}
          <p aria-live="polite">{serverTotal ? "Server estimate" : "Indicative total"}: <strong>{money(serverTotal ? serverTotal.price_minor : total)}</strong> · {serverTotal?.duration_minutes ?? duration} min</p>{live && <button type="button" onClick={verifyEstimate}>Verify estimate</button>}
          <label>Email for the reply<input required type="email" maxLength={254} autoComplete="email" value={email} onChange={e => setEmail(e.target.value)}/></label><label>Preferred date (optional)<input type="date" value={date} onChange={e => setDate(e.target.value)}/></label><label className="studio-check"><input type="checkbox" checked={marketing} onChange={e => setMarketing(e.target.checked)}/> Optional: receive marketing updates</label></fieldset>
          {error && <p className="studio-error" role="alert">{error}</p>}
          <button className="studio-button" type="submit" disabled={pending}>{pending ? "Sending…" : error ? "Retry request" : "Request service"}</button>
        </form>}
      </section>}
      <footer className="studio-footer">No payment or confirmed booking is made by submitting a request.</footer>
    </main>
  );
}
