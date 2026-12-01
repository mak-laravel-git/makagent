"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import clsx from "clsx";
import { ArrowLeft, Check, CheckCheck, CircleAlert, Clock, Copy, FileText, MessageCircle, Plus, Send, Webhook } from "lucide-react";
import { Avatar, Badge, Button, Card, Checkbox, EmptyState, Field, Input, Modal, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { BackendGate, useBackend } from "@/components/app/backend-gate";
import { useUI } from "@/components/providers";
import { api, ApiError } from "@/lib/backend";

type Num = { id: string; name: string; status: string; error_code?: string | null };
type Hook = { url: string; verify_token_configured: boolean; signing_secret_configured: boolean; api_version_configured: boolean };
type Thread = { id: string; name: string; phone: string; unread: number; last_message_at: number; window_expires_at: number | null; window_open: boolean; preview?: string };
type Msg = { id: string; direction: "in" | "out"; kind: string; status: string; error_code?: string | null; created_at: number; text: string };
type Template = { name: string; language: string; body: string; variables: number; supported: boolean };

const POLL = 5000;
const clock = (s: number) => new Date(s * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const left = (until: number) => { const s = Math.max(0, until - Math.floor(Date.now() / 1000)); return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`; };

export default function WhatsAppPage() {
  const backend = useBackend();
  return (
    <>
      <PageHeader eyebrow="Real messages" title="WhatsApp inbox" description="Live conversations through the WhatsApp Cloud API. Messages you send here reach real people." actions={<Button href="/app/connections" variant="ghost">Manage connections</Button>} />
      <BackendGate backend={backend}><Inbox csrf={backend.csrf} onExpired={backend.expire} /></BackendGate>
    </>
  );
}

function Inbox({ csrf, onExpired }: { csrf: string; onExpired: () => void }) {
  const { toast } = useUI();
  const [numbers, setNumbers] = useState<Num[] | null>(null);
  const [hook, setHook] = useState<Hook | null>(null);
  const [retention, setRetention] = useState(90);
  const [numberId, setNumberId] = useState("");
  const [threads, setThreads] = useState<Thread[]>([]);
  const [active, setActive] = useState("");
  const [detail, setDetail] = useState<{ thread: Thread; messages: Msg[] } | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [subscribing, setSubscribing] = useState(false);
  const [templateFor, setTemplateFor] = useState<"new" | "thread" | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const activeRef = useRef("");
  activeRef.current = active;

  const handle = useCallback((error: unknown, quiet = false) => {
    if (error instanceof ApiError && error.status === 401) return onExpired();
    if (!quiet) toast((error as Error).message, "error");
  }, [onExpired, toast]);

  const loadStatus = useCallback(async () => {
    try {
      const r = await api<{ numbers: Num[]; webhook: Hook; retention_days: number }>("/api/whatsapp/status");
      setNumbers(r.numbers);
      setHook(r.webhook);
      setRetention(r.retention_days);
      setNumberId((current) => (r.numbers.some((n) => n.id === current) ? current : r.numbers[0]?.id ?? ""));
    } catch (error) { handle(error); }
  }, [handle]);
  useEffect(() => { loadStatus(); }, [loadStatus]);

  const markRead = useCallback((id: string) => api(`/api/whatsapp/threads/${id}/read`, { method: "POST", csrf }).catch(() => {}), [csrf]);

  const refresh = useCallback(async (quiet = true) => {
    if (!numberId) return;
    try {
      const list = await api<{ threads: Thread[] }>(`/api/whatsapp/${numberId}/threads`);
      const open = activeRef.current;
      if (open) {
        const d = await api<{ thread: Thread; messages: Msg[] }>(`/api/whatsapp/threads/${open}/messages`);
        if (activeRef.current !== open) return;
        setDetail(d);
        if (d.thread.unread) { await markRead(open); list.threads.forEach((t) => { if (t.id === open) t.unread = 0; }); }
      }
      setThreads(list.threads);
    } catch (error) {
      // A merged thread gets a new id; drop the stale selection and carry on.
      if (error instanceof ApiError && error.status === 404) { setActive(""); setDetail(null); return; }
      handle(error, quiet);
    }
  }, [numberId, handle, markRead]);

  useEffect(() => {
    refresh(false);
    const timer = setInterval(() => { if (document.visibilityState === "visible") refresh(); }, POLL);
    return () => clearInterval(timer);
  }, [refresh, active]);

  const count = detail?.messages.length ?? 0;
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [count, active]);

  const open = (id: string) => { setActive(id); setDetail(null); setDraft(""); };

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || !active || sending) return;
    setSending(true);
    try {
      const r = await api<{ thread_id: string; warning: string | null }>(`/api/whatsapp/threads/${active}/messages`, { method: "POST", csrf, body: JSON.stringify({ text }) });
      setDraft("");
      if (r.warning) toast(r.warning, "warning");
      await refresh();
    } catch (error) { handle(error); await loadStatus(); } finally { setSending(false); }
  };

  const subscribe = async () => {
    setSubscribing(true);
    try {
      await api(`/api/whatsapp/${numberId}/subscribe`, { method: "POST", csrf });
      toast("This WhatsApp account now sends webhooks to your app.", "success");
    } catch (error) { handle(error); await loadStatus(); } finally { setSubscribing(false); }
  };

  const copy = (value: string) => navigator.clipboard?.writeText(value).then(() => toast("Copied.", "success"), () => toast("Copy failed — select the text instead.", "warning"));

  if (!numbers || !hook) return <Skeleton className="h-64" />;
  if (!numbers.length) {
    return <Card><EmptyState icon={<MessageCircle className="size-5" />} title="No WhatsApp number connected" text="Add your system-user token, WABA ID and phone number ID in Connections." action={<Button href="/app/connections" variant="primary">Open Connections</Button>} /></Card>;
  }

  const number = numbers.find((n) => n.id === numberId) ?? numbers[0];
  const ready = hook.verify_token_configured && hook.signing_secret_configured && hook.api_version_configured;
  const thread = detail?.thread;
  const windowOpen = !!thread?.window_expires_at && thread.window_expires_at > Math.floor(Date.now() / 1000);

  return (
    <>
      {number.status === "needs_reconnect" && <div role="alert" className="mb-5 flex gap-3 rounded-xl border border-danger/30 bg-danger/10 p-4 text-sm text-danger"><CircleAlert className="size-5 shrink-0" /> WhatsApp rejected this number’s token. Add a new token in Connections.</div>}

      <Card className="mb-5 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <Select aria-label="WhatsApp number" className="w-60" value={number.id} onChange={(e) => { setNumberId(e.target.value); open(""); setThreads([]); }}>{numbers.map((n) => <option key={n.id} value={n.id}>{n.name}</option>)}</Select>
            <Badge tone={ready ? "success" : "warning"} dot>{ready ? "Webhook settings present" : "Webhook not configured"}</Badge>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button icon={<Webhook className="size-4" />} loading={subscribing} onClick={subscribe}>Subscribe webhooks</Button>
            <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setTemplateFor("new")}>New message</Button>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2 rounded-lg border border-line bg-bg-deep/50 px-3 py-2">
          <span className="shrink-0 text-xs text-ink-3">Callback URL</span>
          <code className="min-w-0 flex-1 truncate font-mono text-[13px]">{hook.url}</code>
          <button aria-label="Copy callback URL" onClick={() => copy(hook.url)} className="grid size-8 place-items-center rounded-md text-ink-3 hover:bg-line hover:text-ink"><Copy className="size-4" /></button>
        </div>
        {!ready && <p className="mt-3 text-[13px] text-warning">Set on the server: {[!hook.verify_token_configured && "WHATSAPP_VERIFY_TOKEN", !hook.signing_secret_configured && "WHATSAPP_APP_SECRET (or META_CLIENT_SECRET)", !hook.api_version_configured && "META_GRAPH_VERSION"].filter(Boolean).join(", ")}</p>}
        <p className="mt-3 text-xs text-ink-4">In the Meta dashboard add this URL with your verify token, subscribe to the “messages” field, then press Subscribe webhooks. Messages are stored encrypted and removed after {retention} days.</p>
      </Card>

      <section className="grid h-[calc(100vh-27rem)] min-h-[440px] overflow-hidden rounded-xl border border-line bg-surface lg:grid-cols-[340px_1fr]">
        <aside className={clsx("flex min-h-0 flex-col border-r border-line", active && "hidden lg:flex")}>
          <div className="flex items-center justify-between border-b border-line px-4 py-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-4"><span>Conversations</span><span className="num">{threads.length}</span></div>
          <div className="scroll-y flex-1">
            {!threads.length && <EmptyState title="No messages yet" text="Send a WhatsApp message to your business number — it appears here within a few seconds." />}
            {threads.map((t) => (
              <button key={t.id} onClick={() => open(t.id)} aria-pressed={active === t.id} className={clsx("flex w-full gap-3 border-b border-line px-4 py-3.5 text-left", active === t.id ? "bg-brand-soft" : "hover:bg-line")}>
                <Avatar name={t.name.replace(/^[+@]/, "") || "?"} size={40} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2"><strong className="truncate text-sm">{t.name}</strong><time className="shrink-0 text-[11px] text-ink-4">{clock(t.last_message_at)}</time></div>
                  <div className="mt-0.5 flex items-center justify-between gap-2"><p className="truncate text-[13px] text-ink-3">{t.preview}</p>{t.unread > 0 && <span className="num grid min-w-5 place-items-center rounded-full bg-brand px-1.5 text-[11px] font-bold leading-5 text-white">{t.unread}</span>}</div>
                </div>
              </button>
            ))}
          </div>
        </aside>

        <div className={clsx("flex min-h-0 min-w-0 flex-col", !active && "hidden lg:flex")}>
          {!active ? <div className="grid flex-1 place-items-center p-10 text-center text-sm text-ink-3">Select a conversation.</div> : !detail || !thread ? <div className="space-y-3 p-5"><Skeleton className="h-10" /><Skeleton className="h-24" /></div> : (
            <>
              <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3.5">
                <div className="flex min-w-0 items-center gap-3">
                  <button className="grid size-9 place-items-center rounded-lg hover:bg-line lg:hidden" aria-label="Back to conversations" onClick={() => open("")}><ArrowLeft className="size-4" /></button>
                  <div className="min-w-0 leading-tight"><div className="truncate text-[15px] font-semibold">{thread.name}</div><div className="truncate text-xs text-ink-3">{thread.phone ? `+${thread.phone}` : "Phone number not shared"}</div></div>
                </div>
                <Badge tone={windowOpen ? "success" : "warning"} dot>{windowOpen ? `Reply window · ${left(thread.window_expires_at!)}` : "Window closed"}</Badge>
              </header>
              <div ref={log} role="log" aria-live="polite" aria-label="Messages" className="scroll-y flex-1 space-y-3 px-5 py-5">
                {detail.messages.map((m) => (
                  <div key={m.id} className={clsx("flex flex-col", m.direction === "in" ? "items-start" : "items-end")}>
                    <div className={clsx("max-w-[78%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2.5 text-[14.5px]", m.direction === "in" ? "rounded-bl-md bg-raised" : "rounded-br-md bg-brand text-white")}>{m.text}</div>
                    <div className="mt-1 flex items-center gap-1.5 text-[11px] text-ink-4">{m.kind === "template" && <><FileText className="size-3" /> Template ·</>} {clock(m.created_at)}{m.direction === "out" && <Status m={m} />}</div>
                  </div>
                ))}
              </div>
              <div className="border-t border-line p-4">
                {windowOpen ? (
                  <form onSubmit={send} className="flex items-end gap-2">
                    <Textarea aria-label="Message to customer" rows={2} maxLength={4096} value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} placeholder="Write a reply…" className="!min-h-[56px] flex-1 resize-none" />
                    <Button type="submit" variant="primary" loading={sending} disabled={!draft.trim()} icon={<Send className="size-4" />}>Send</Button>
                  </form>
                ) : (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/30 bg-warning/10 p-4"><p className="text-[13px] text-ink-2">The 24-hour window is closed. Only an approved template can be sent.</p><Button size="sm" variant="primary" onClick={() => setTemplateFor("thread")}>Send a template</Button></div>
                )}
              </div>
            </>
          )}
        </div>
      </section>

      {templateFor && <TemplateModal csrf={csrf} numberId={number.id} threadId={templateFor === "thread" ? active : ""} onClose={() => setTemplateFor(null)} onError={handle} onSent={(id, warning) => { setTemplateFor(null); toast(warning || "Template sent.", warning ? "warning" : "success"); setActive(id); setDetail(null); refresh(); }} />}
    </>
  );
}

function Status({ m }: { m: Msg }) {
  if (m.status === "failed") return <span className="inline-flex items-center gap-1 text-danger"><CircleAlert className="size-3" /> Failed{m.error_code ? ` (${m.error_code})` : ""}</span>;
  if (m.status === "unconfirmed") return <span className="inline-flex items-center gap-1 text-warning"><CircleAlert className="size-3" /> Not confirmed</span>;
  if (m.status === "read" || m.status === "played") return <span className="inline-flex items-center gap-1 text-info"><CheckCheck className="size-3.5" /> Read</span>;
  if (m.status === "delivered") return <span className="inline-flex items-center gap-1"><CheckCheck className="size-3.5" /> Delivered</span>;
  if (m.status === "sent") return <span className="inline-flex items-center gap-1"><Check className="size-3.5" /> Sent</span>;
  return <span className="inline-flex items-center gap-1"><Clock className="size-3" /> Accepted</span>;
}

function TemplateModal({ csrf, numberId, threadId, onClose, onSent, onError }: { csrf: string; numberId: string; threadId: string; onClose: () => void; onSent: (threadId: string, warning: string | null) => void; onError: (e: unknown) => void }) {
  const [templates, setTemplates] = useState<Template[] | null>(null);
  const [failed, setFailed] = useState("");
  const [key, setKey] = useState("");
  const [to, setTo] = useState("");
  const [params, setParams] = useState<string[]>([]);
  const [optIn, setOptIn] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ templates: Template[] }>(`/api/whatsapp/${numberId}/templates`)
      .then((r) => { const usable = r.templates.filter((t) => t.supported); setTemplates(usable); setKey(usable[0] ? `${usable[0].name}|${usable[0].language}` : ""); })
      .catch((e: Error) => { setFailed(e.message); setTemplates([]); });
  }, [numberId]);

  const chosen = templates?.find((t) => `${t.name}|${t.language}` === key);
  useEffect(() => setParams(Array(chosen?.variables ?? 0).fill("")), [key, chosen?.variables]);
  const preview = chosen ? chosen.body.replace(/\{\{\s*(\d+)\s*\}\}/g, (all, n) => params[Number(n) - 1] || all) : "";
  const complete = !!chosen && optIn && params.every((p) => p.trim()) && (threadId !== "" || to.replace(/\D/g, "").length >= 8);

  const submit = async () => {
    if (!chosen) return;
    setBusy(true);
    try {
      const r = await api<{ thread_id: string; warning: string | null }>(`/api/whatsapp/${numberId}/templates/send`, { method: "POST", csrf, body: JSON.stringify({ thread_id: threadId, to: threadId ? "" : to, template: chosen.name, language: chosen.language, params, opt_in: optIn }) });
      onSent(r.thread_id, r.warning);
    } catch (e) { onError(e); } finally { setBusy(false); }
  };

  return (
    <Modal open onClose={onClose} title="Send an approved template" footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} disabled={!complete} onClick={submit}>Send template</Button></>}>
      {templates === null ? <Skeleton className="h-32" /> : failed ? <p className="text-sm text-danger">{failed}</p> : !templates.length ? <p className="text-sm text-ink-2">No approved template with text variables was found. Create one in WhatsApp Manager (for a first test, Meta provides “hello_world”).</p> : (
        <div className="space-y-4">
          {!threadId && <Field label="Recipient phone number" hint="With country code, e.g. 8801712345678"><Input inputMode="tel" value={to} onChange={(e) => setTo(e.target.value)} placeholder="8801712345678" /></Field>}
          <Field label="Template"><Select value={key} onChange={(e) => setKey(e.target.value)}>{templates.map((t) => <option key={`${t.name}|${t.language}`} value={`${t.name}|${t.language}`}>{t.name} · {t.language}</option>)}</Select></Field>
          {params.map((p, i) => <Field key={i} label={`Variable {{${i + 1}}}`}><Input value={p} maxLength={1024} onChange={(e) => setParams((list) => list.map((v, k) => (k === i ? e.target.value : v)))} /></Field>)}
          <div className="whitespace-pre-wrap rounded-xl border border-line bg-bg-deep/50 p-4 text-sm">{preview}</div>
          <Checkbox checked={optIn} onChange={setOptIn} label="This customer opted in to receive business messages from us." />
          <p className="text-xs text-ink-4">Template messages are billed by Meta according to their category.</p>
        </div>
      )}
    </Modal>
  );
}
