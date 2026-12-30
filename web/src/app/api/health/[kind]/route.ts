import { getHealth } from "@/lib/health";

export const dynamic = "force-dynamic";

export async function GET(_request: Request, { params }: { params: Promise<{ kind: string }> }) {
  const { kind } = await params;
  if (kind !== "live" && kind !== "ready") {
    return Response.json({ status: "not_found" }, { status: 404 });
  }
  const result = await getHealth(kind);
  return Response.json(
    { status: result.status },
    { status: result.code, headers: { "Cache-Control": "no-store" } },
  );
}
