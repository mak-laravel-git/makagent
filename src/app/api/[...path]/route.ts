import { request as httpRequest, type OutgoingHttpHeaders } from "node:http";
import { request as httpsRequest } from "node:https";

/*
 * Forwards /api/* to the Python service (BACKEND_URL, read at run time).
 * The browser's Host and X-Forwarded-* headers are kept because the service checks them.
 * A next.config rewrite replaces Host, so it cannot be used for this.
 */

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// The largest body the service accepts is a 3 MB webhook; it enforces its own tighter limits.
const MAX_BODY = 4 * 1024 * 1024;
const TIMEOUT_MS = 60_000;
// Connection-level headers that must not be copied. Content-Length is recalculated.
const SKIP = new Set(["connection", "content-length", "expect", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade"]);

type Upstream = { status: number; headers: string[]; body: Buffer };

async function readBody(request: Request) {
  const chunks: Uint8Array[] = [];
  let size = 0;
  if (request.body) {
    for await (const chunk of request.body as unknown as AsyncIterable<Uint8Array>) {
      size += chunk.length;
      if (size > MAX_BODY) return null;
      chunks.push(chunk);
    }
  }
  return Buffer.concat(chunks);
}

function send(target: URL, method: string, headers: OutgoingHttpHeaders, body?: Buffer) {
  return new Promise<Upstream>((resolve, reject) => {
    const secure = target.protocol === "https:";
    const open = secure ? httpsRequest : httpRequest;
    const options = { method, headers, signal: AbortSignal.timeout(TIMEOUT_MS), ...(secure ? { servername: target.hostname } : {}) };
    const upstream = open(target, options, (res) => {
      const chunks: Buffer[] = [];
      res.on("data", (chunk: Buffer) => chunks.push(chunk));
      res.on("end", () => resolve({ status: res.statusCode ?? 502, headers: res.rawHeaders, body: Buffer.concat(chunks) }));
      res.on("error", reject);
    });
    upstream.on("error", reject);
    upstream.end(body);
  });
}

const failure = (status: number, code: string, message: string) => Response.json({ code, message }, { status, headers: { "Cache-Control": "no-store" } });

async function proxy(request: Request) {
  const { pathname, search } = new URL(request.url);
  const headers: OutgoingHttpHeaders = {};
  request.headers.forEach((value, key) => {
    if (!SKIP.has(key)) headers[key] = value;
  });

  let body: Buffer | undefined;
  if (request.method !== "GET" && request.method !== "HEAD") {
    const read = await readBody(request);
    if (!read) return failure(413, "request_too_large", "Request exceeds the safety limit.");
    body = read;
    headers["content-length"] = body.length;
  }

  try {
    const target = new URL(pathname + search, process.env.BACKEND_URL || "http://localhost:8082");
    const upstream = await send(target, request.method, headers, body);
    const out = new Headers();
    for (let i = 0; i < upstream.headers.length; i += 2) {
      if (!SKIP.has(upstream.headers[i].toLowerCase())) out.append(upstream.headers[i], upstream.headers[i + 1]);
    }
    const empty = request.method === "HEAD" || [204, 205, 304].includes(upstream.status);
    return new Response(empty ? null : new Uint8Array(upstream.body), { status: upstream.status, headers: out });
  } catch (error) {
    // No query string in the log: OAuth callbacks carry codes there.
    const { code, name } = error as NodeJS.ErrnoException;
    console.error(`API proxy failed: ${code ?? name} (${request.method} ${pathname})`);
    return failure(502, "backend_unavailable", "The backend service is not reachable.");
  }
}

export const GET = proxy;
export const HEAD = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
