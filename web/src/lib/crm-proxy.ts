import "server-only";
import { NextRequest, NextResponse } from "next/server";

const API = "http://127.0.0.1:8000";
const origins = new Set(["http://127.0.0.1:3000", "http://localhost:3000"]);
export const noStore = { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" };
const failure = (status: number) => NextResponse.json({ detail: "Request unavailable" }, { status, headers: noStore });

export async function proxy(req: NextRequest, target: string, staff: boolean) {
  const headers = new Headers();
  const method = req.method;
  if (method !== "GET") {
    const origin = req.headers.get("origin");
    if (!origin || !origins.has(origin)) return failure(403);
    headers.set("origin", origin);
    if (req.headers.get("content-type")?.split(";")[0] !== "application/json") return failure(415);
    headers.set("content-type", "application/json");
  }
  if (staff) {
    const cookie = req.cookies.get("__Host-growth_session")?.value;
    if (cookie && /^[A-Za-z0-9_-]{43}$/.test(cookie)) headers.set("cookie", "__Host-growth_session=" + cookie);
    const csrf = req.headers.get("x-csrf-token");
    if (csrf) headers.set("x-csrf-token", csrf);
  } else {
    const key = req.headers.get("idempotency-key");
    if (key) headers.set("idempotency-key", key);
  }
  try {
    let body: string | undefined;
    if (method !== "GET") {
      const reader = req.body?.getReader();
      let size = 0;
      const decoder = new TextDecoder();
      body = "";
      if (reader) {
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > 65536) { await reader.cancel(); return failure(413); }
          body += decoder.decode(value, { stream: true });
        }
        body += decoder.decode();
      }
    }
    const response = await fetch(API + target, { method, headers, body, redirect: "error", cache: "no-store", signal: AbortSignal.timeout(12000) });
    const resultHeaders = new Headers(noStore);
    if (response.headers.get("content-type")) resultHeaders.set("content-type", response.headers.get("content-type")!);
    if (staff) for (const value of response.headers.getSetCookie()) resultHeaders.append("set-cookie", value);
    return new NextResponse(response.status === 204 ? null : await response.text(), { status: response.status, headers: resultHeaders });
  } catch { return failure(503); }
}
