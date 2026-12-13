// Same-origin proxy to the FastAPI backend.
//
// The browser only ever calls /api/*. This handler runs server-side, adds the
// shared secret (X-Internal-Api-Key) and the visitor's real IP (X-Client-IP, used
// for per-visitor rate limiting), and forwards to BACKEND_URL. Judge-LLM keys and
// the internal secret therefore exist only in server environment variables.

import type { NextRequest } from "next/server";

// Regression suites and agent runs can take a while on free-tier judges.
export const maxDuration = 300;

const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const SECRET = process.env.INTERNAL_API_SECRET || "";

function clientIp(req: NextRequest): string {
  const fwd = req.headers.get("x-forwarded-for");
  if (fwd) return fwd.split(",")[0].trim();
  return req.headers.get("x-real-ip") || "127.0.0.1";
}

async function forward(req: NextRequest, ctx: RouteContext<"/api/[...path]">): Promise<Response> {
  const { path } = await ctx.params;
  if (path.some((p) => p === ".." || p === ".")) {
    return Response.json({ detail: "Invalid path" }, { status: 400 });
  }
  // /api/health maps to the backend's /health; everything else keeps its /api prefix.
  const target =
    path.length === 1 && path[0] === "health"
      ? `${BACKEND_URL}/health`
      : `${BACKEND_URL}/api/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;

  const headers: Record<string, string> = { "X-Client-IP": clientIp(req) };
  if (SECRET) headers["X-Internal-Api-Key"] = SECRET;
  const contentType = req.headers.get("content-type");
  if (contentType) headers["Content-Type"] = contentType;

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: req.method,
      headers,
      body: hasBody ? await req.arrayBuffer() : undefined,
      cache: "no-store",
    });
  } catch {
    return Response.json(
      { detail: `Backend unreachable at ${BACKEND_URL}. Is the FastAPI server running?` },
      { status: 502 },
    );
  }

  const out = new Headers({ "Content-Type": upstream.headers.get("content-type") || "application/json" });
  const retryAfter = upstream.headers.get("retry-after");
  if (retryAfter) out.set("Retry-After", retryAfter);
  return new Response(await upstream.arrayBuffer(), { status: upstream.status, headers: out });
}

export const GET = forward;
export const POST = forward;
export const DELETE = forward;
