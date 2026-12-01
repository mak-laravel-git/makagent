"use client";

import { useCallback, useEffect, useState } from "react";
import { LogIn, ServerOff } from "lucide-react";
import { Button, Card, CardHeader, EmptyState, Field, Input, Skeleton } from "@/components/ui";
import { useUI } from "@/components/providers";
import { api } from "@/lib/backend";

export type BackendState = "loading" | "offline" | "anon" | "ready";

/** Session with the real Python service (separate from the demo login). */
export function useBackend() {
  const [state, setState] = useState<BackendState>("loading");
  const [csrf, setCsrf] = useState("");
  const check = useCallback(async () => {
    try {
      await api("/api/health");
    } catch {
      setState("offline");
      return;
    }
    try {
      const s = await api<{ user: unknown; csrf: string }>("/api/auth/session");
      setCsrf(s.csrf || "");
      setState(s.user ? "ready" : "anon");
    } catch {
      setState("anon");
    }
  }, []);
  useEffect(() => { check(); }, [check]);
  const expire = useCallback(() => setState("anon"), []);
  return { state, csrf, check, expire };
}

export function BackendGate({ backend, children }: { backend: ReturnType<typeof useBackend>; children: React.ReactNode }) {
  const { toast } = useUI();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  if (backend.state === "loading") return <Skeleton className="h-64" />;
  if (backend.state === "offline") {
    return (
      <Card>
        <EmptyState icon={<ServerOff className="size-5" />} title="The backend service isn’t running" text="This page needs the Python service. Nothing here is simulated — start the service and try again." action={<Button variant="primary" onClick={backend.check}>Try again</Button>} />
        <p className="border-t border-line px-6 py-4 text-center text-xs text-ink-3">See META_SETUP_GUIDE.md for how to run and deploy it.</p>
      </Card>
    );
  }
  if (backend.state === "anon") {
    const login = async (e: React.FormEvent) => {
      e.preventDefault();
      setBusy(true);
      try {
        await api("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
        setPassword("");
        await backend.check();
      } catch (error) {
        toast((error as Error).message, "error");
      } finally {
        setBusy(false);
      }
    };
    return (
      <Card className="mx-auto max-w-md">
        <CardHeader title="Sign in to the live service" description="Use the owner account created with backend.manage — not the demo login." />
        <form onSubmit={login} className="space-y-4 p-6">
          <Field label="Owner email"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></Field>
          <Field label="Passphrase"><Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></Field>
          <Button type="submit" variant="primary" className="w-full" loading={busy} icon={<LogIn className="size-4" />}>Sign in</Button>
        </form>
      </Card>
    );
  }
  return <>{children}</>;
}
