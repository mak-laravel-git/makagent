"use client";

/* Client for the real Python service. Requests are same-origin (/api/*), so its HttpOnly cookie works. */

export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, opts: RequestInit & { csrf?: string } = {}): Promise<T> {
  const { csrf, ...init } = opts;
  const res = await fetch(path, {
    credentials: "include",
    ...init,
    headers: { "Content-Type": "application/json", ...(csrf ? { "X-CSRF-Token": csrf } : {}), ...(init.headers || {}) },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(body?.message || body?.detail?.message || `Request failed (${res.status})`, res.status, body?.code);
  return body;
}
