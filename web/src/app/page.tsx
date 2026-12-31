"use client";

import Link from "next/link";
import { useState } from "react";

type Status = "unchecked" | "checking" | "ok" | "unavailable";

export default function Home() {
  const [status, setStatus] = useState<Status>("unchecked");

  async function checkApi() {
    setStatus("checking");
    try {
      const response = await fetch("/api/health/ready", { cache: "no-store", signal: AbortSignal.timeout(15000) });
      const body = await response.json();
      setStatus(response.ok && body.status === "ok" ? "ok" : "unavailable");
    } catch {
      setStatus("unavailable");
    }
  }

  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">GrowthPlatform</h1>
      <p className="mt-4 text-slate-600">Local development workspace. No live customer data.</p>
      <nav className="mt-6 flex gap-4"><Link className="underline" href="/studio/preview-salon">Salon demo</Link><Link className="underline" href="/studio/preview-gym">Gym demo</Link><Link className="underline" href="/staff">Staff queue</Link></nav>
      <section className="mt-8 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold">Application readiness</h2>
        <p className="mt-3 text-slate-600" role="status" aria-live="polite">
          {status === "unchecked" && "Not checked"}
          {status === "checking" && "Checking API and database…"}
          {status === "ok" && "API and database are reachable."}
          {status === "unavailable" && "API or database unavailable. Check local services."}
        </p>
        <button
          type="button"
          onClick={checkApi}
          disabled={status === "checking"}
          className="mt-4 rounded-md bg-slate-900 px-4 py-2 font-medium text-white focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-50"
        >
          Check readiness
        </button>
      </section>
    </main>
  );
}
