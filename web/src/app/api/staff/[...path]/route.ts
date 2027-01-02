import { NextRequest, NextResponse } from "next/server";
import { proxy } from "@/lib/crm-proxy";

const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
async function handle(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const joined = path.join("/");
  if (req.method === "POST" && ["auth/login", "auth/logout"].includes(joined)) return proxy(req, "/" + joined, true);
  const tenant = req.nextUrl.searchParams.get("tenant") ?? "";
  const branch = req.nextUrl.searchParams.get("branch") ?? "";
  if (!uuid.test(tenant) || !uuid.test(branch)) return new NextResponse(null, { status: 422 });
  const allowed = (req.method === "POST" && ["leads/handover", "outbox/ack", "imports", "operations/commercial/staff-time"].includes(joined)) || (req.method === "GET" && ["leads", "reports/lead-funnel", "operations/staff", "operations/manager", "operations/owner", "operations/report-details"].includes(joined))
    || (path[0] === "leads" && uuid.test(path[1] ?? "") && (
      (req.method === "PATCH" && path.length === 2) || (req.method === "POST" && path.length === 3 && path[2] === "activities")
    ));
  if (!allowed) return new NextResponse(null, { status: 404 });
  const query = new URLSearchParams({ tenant, branch });
  for (const key of ["status", "offset", "limit", "days", "source", "start", "end", "basis"]) {
    const value = req.nextUrl.searchParams.get(key);
    if (value !== null) query.set(key, value);
  }
  return proxy(req, "/v1/" + joined + "?" + query.toString(), true);
}
export const GET = handle;
export const POST = handle;
export const PATCH = handle;
