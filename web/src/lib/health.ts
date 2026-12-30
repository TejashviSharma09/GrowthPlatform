export type HealthKind = "live" | "ready";

export type HealthResult = { status: "ok" | "unavailable"; code: 200 | 503 };

// Only these two fixed routes are forwarded in Phase 1. No caller-supplied upstream.
export async function getHealth(kind: HealthKind): Promise<HealthResult> {
  try {
    const response = await fetch(`http://127.0.0.1:8000/health/${kind}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(12000),
      redirect: "error",
    });
    const body: unknown = await response.json();
    if (
      response.ok &&
      typeof body === "object" &&
      body !== null &&
      "status" in body &&
      body.status === "ok"
    ) {
      return { status: "ok", code: 200 };
    }
  } catch {
    // Upstream details are intentionally hidden.
  }
  return { status: "unavailable", code: 503 };
}
