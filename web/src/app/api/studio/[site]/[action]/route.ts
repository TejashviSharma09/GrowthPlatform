import { NextRequest, NextResponse } from "next/server";
import { proxy } from "@/lib/crm-proxy";

export async function POST(req: NextRequest, { params }: { params: Promise<{ site: string; action: string }> }) {
  const { site, action } = await params;
  if (!/^[a-z0-9-]{1,50}$/.test(site) || !["requests", "estimates"].includes(action)) return new NextResponse(null, { status: 404 });
  return proxy(req, "/v1/public/" + action + "?site=" + encodeURIComponent(site), false);
}
