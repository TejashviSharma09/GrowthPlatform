import { notFound } from "next/navigation";
import Journey, { type Studio } from "@/components/journey";

export const dynamic = "force-dynamic";

const demos: Record<string, Studio> = {
  salon: { title: "Studio Bloom", branch: "Salon demo", pack: "salon", next_contact: "Demo hours: 10 AM–7 PM IST", offers: [
    { slug: "haircut", name: "Haircut", revision_id: "demo-haircut", form_revision: "demo-form", price_minor: 45000, duration_minutes: 45, variants: [], modifiers: [{ id: "wash", label: "Hair wash", price_delta_minor: 10000, duration_delta_minutes: 10 }] },
    { slug: "beard-service", name: "Beard service", revision_id: "demo-beard", form_revision: "demo-form", price_minor: 25000, duration_minutes: 20, variants: [], modifiers: [] },
    { slug: "bridal-consultation", name: "Bridal consultation", revision_id: "demo-bridal", form_revision: "demo-form", price_minor: null, duration_minutes: 30, variants: [], modifiers: [] },
  ] },
  gym: { title: "Form & Flow", branch: "Gym demo", pack: "gym", next_contact: "Demo hours: 10 AM–7 PM IST", offers: [
    { slug: "trial-class", name: "Trial class", revision_id: "demo-trial", form_revision: "demo-form", price_minor: 0, duration_minutes: 45, variants: [], modifiers: [] },
  ] },
};

export default async function StudioPage({ params }: { params: Promise<{ site: string }> }) {
  const { site } = await params;
  if (!/^[a-z0-9-]{1,50}$/.test(site)) notFound();
  if (!site.startsWith("preview-")) {
    let actual: Studio | null = null;
    let unavailable = false;
    try {
      const result = await fetch("http://127.0.0.1:8000/v1/public/offers?site=" + encodeURIComponent(site), { cache: "no-store", redirect: "error", signal: AbortSignal.timeout(5000) });
      if (result.ok) actual = await result.json() as Studio;
      else unavailable = result.status !== 404;
    } catch { unavailable = true; }
    if (actual) return <Journey studio={actual} site={site} live/>;
    if (unavailable) return <main className="studio-shell"><h1>Catalogue unavailable</h1><p>Start the API or use a preview from the home page.</p></main>;
  }
  const preview = site.replace(/^preview-/, "");
  const studio = Object.hasOwn(demos, preview) ? demos[preview] : null;
  if (!studio) notFound();
  return <Journey studio={studio} site={site}/>;
}
