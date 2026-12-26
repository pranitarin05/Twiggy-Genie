"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import CartPanel from "@/components/CartPanel";
import { api, errorMessage, getToken } from "@/lib/api";
import { photoFor } from "@/lib/images";
import { reconnectChat, streamChat } from "@/lib/sse";
import type { ApiError, CartResponse, ChatEvent, OrderOut, PreviewResponse, ProfileOut } from "@/lib/types";

type TraceItem = {
  call_id: string;
  name: string;
  label?: string;
  arguments?: Record<string, unknown>;
  ok?: boolean;
  error?: ApiError;
};

export default function ChatPage() {
  const [sessionId] = useState(() => `s-${Math.random().toString(36).slice(2, 14)}`);
  const [loggedIn, setLoggedIn] = useState(false);
  const [profile, setProfile] = useState<ProfileOut | null>(null);
  const [messages, setMessages] = useState<{ role: "user" | "genie"; text: string }[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [secondStep, setSecondStep] = useState(false);
  const [trace, setTrace] = useState<TraceItem[]>([]);
  const [blocks, setBlocks] = useState<ApiError[]>([]);
  const [clarification, setClarification] = useState<string | null>(null);
  const [error, setError] = useState<{ code: string; message: string; next: string } | null>(null);
  const [order, setOrder] = useState<OrderOut | null>(null);
  const lastEventIdRef = useRef<number | undefined>(undefined);
  const currentMessageRef = useRef<string>("");

  useEffect(() => {
    const has = Boolean(getToken());
    setLoggedIn(has);
    const q = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("q") : null;
    if (q) setInput(q);
    if (has) {
      api<CartResponse>("/api/cart").then(setCart).catch(() => undefined);
      api<ProfileOut>("/api/profile").then(setProfile).catch(() => undefined);
    }
  }, []);

  const handleEvent = (event: string, data: unknown, id?: number) => {
    if (id !== undefined) lastEventIdRef.current = id;
    const ev = { event, data } as ChatEvent;
    switch (ev.event) {
      case "text_delta": {
        currentMessageRef.current += ev.data.delta;
        const text = currentMessageRef.current;
        setMessages((prev) => {
          const copy = [...prev];
          if (copy.length && copy[copy.length - 1].role === "genie") {
            copy[copy.length - 1] = { role: "genie", text };
          } else {
            copy.push({ role: "genie", text });
          }
          return copy;
        });
        break;
      }
      case "tool_call":
        setTrace((prev) => [...prev, { call_id: ev.data.call_id, name: ev.data.name, label: ev.data.label, arguments: ev.data.arguments }]);
        break;
      case "tool_result":
        setTrace((prev) => prev.map((item) => item.call_id === ev.data.call_id ? { ...item, ok: ev.data.ok, error: ev.data.error } : item));
        break;
      case "cart_update":
        setCart(ev.data);
        break;
      case "confirmation_needed":
        setPreview(ev.data);
        setSecondStep(false);
        setClarification(null);
        break;
      case "clarifying_question":
        setClarification(ev.data.question);
        break;
      case "blocked_by_guardrail":
        setBlocks((prev) => [...prev, ev.data]);
        break;
      case "error":
        setError(ev.data);
        break;
      case "done":
        if (ev.data.order) setOrder(ev.data.order);
        currentMessageRef.current = "";
        break;
    }
  };

  const send = async (text: string) => {
    setError(null);
    setBusy(true);
    currentMessageRef.current = "";
    setMessages((prev) => [...prev, { role: "user", text }]);
    try {
      await streamChat(text, sessionId, handleEvent);
    } catch (err) {
      setError({ code: "CONNECTION_ERROR", message: errorMessage(err), next: "Check the backend and retry." });
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || busy || !loggedIn) return;
    const text = input.trim();
    setInput("");
    void send(text);
  };

  const confirmPreview = async () => {
    if (!preview) return;
    setError(null);
    setBusy(true);
    try {
      await api("/api/chat/confirm", { method: "POST", body: JSON.stringify({ preview_id: preview.preview_id }) });
      if (preview.requires_second_confirmation && preview.second_confirmation_id) {
        setSecondStep(true);
        setBusy(false);
        return;
      }
      await send("yes");
    } catch (err) {
      setError({ code: "CONFIRM_FAILED", message: errorMessage(err), next: "Try confirming again or refresh the preview." });
      setBusy(false);
    }
  };

  const confirmHighValue = async () => {
    if (!preview?.second_confirmation_id) return;
    setError(null);
    setBusy(true);
    try {
      const placed = await api<OrderOut>("/api/orders/place", {
        method: "POST",
        body: JSON.stringify({ preview_id: preview.preview_id, second_confirmation_id: preview.second_confirmation_id }),
      });
      setOrder(placed);
      setPreview(null);
      setSecondStep(false);
      setMessages((prev) => [...prev, { role: "genie", text: `Order ${placed.id} placed (₹${placed.total}).` }]);
    } catch (err) {
      setError({ code: "HIGH_VALUE_FAILED", message: errorMessage(err), next: "Confirm again above ₹2,000." });
    } finally {
      setBusy(false);
    }
  };

  const friendlyError = error
    ? error.code === "LLM_ERROR"
      ? "Genie's language model is temporarily rate-limited (free-tier quota). Your cart and safety checks are intact — retry shortly or upgrade the Groq plan."
      : error.code === "AUTH_REQUIRED" || error.code === "AUTH_INVALID"
        ? "Your session is missing or expired. Log in or get a fresh test token."
        : `${error.message} ${error.next}`
    : null;

  const filterLine = profile
    ? `Filtering for ${profile.diet}${profile.allergens.length ? `, No ${profile.allergens.join(", ")}` : ""}, under ₹${profile.default_budget} budget`
    : "Your diet, allergens and budget are checked in the backend";

  return (
    <div className="grid items-start gap-6 py-4 md:grid-cols-[1fr_360px]">
      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#2e323c] p-5">
          <div>
            <h1 className="text-2xl font-extrabold">Ask the Genie</h1>
            <p className="mt-0.5 text-xs text-[#ffb896]">{filterLine}</p>
          </div>
          <div className="flex gap-1.5">
            <span className="chip chip-blue">{busy ? "Finding safe dishes…" : "Ready"}</span>
            {error && <span className="chip chip-red">Error</span>}
          </div>
        </div>

        <div className="space-y-4 p-5">
          {!loggedIn && (
            <div className="card-soft border-[#5c1900] bg-[#241a12] p-5 text-center">
              <p className="text-lg font-bold">Start by signing in or getting a test token</p>
              <p className="mt-1 text-sm text-[#c7cad3]">Genie needs your diet, allergens and city to keep every order safe.</p>
              <Link href="/" className="btn-primary mt-4 inline-block">Sign up / Use a test token →</Link>
            </div>
          )}

          {friendlyError && (
            <div className="badge-block flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs font-bold">{error?.code}</p>
                <p className="text-sm">{friendlyError}</p>
              </div>
              <button className="btn-secondary text-xs" onClick={() => { setError(null); if (messages.length) void send(messages[messages.length - 1].text); }}>Retry</button>
            </div>
          )}

          {clarification && (
            <div className="card-soft border-[#c25a12] bg-[#241a12] p-3 text-sm">
              <strong className="text-[#ffb896]">One quick question:</strong> {clarification}
            </div>
          )}

          <div className="min-h-40 space-y-3">
            {messages.length === 0 && loggedIn && (
              <div className="space-y-3">
                <p className="text-sm text-[#a5a9b4]">Try one of these:</p>
                <div className="flex flex-wrap gap-2">
                  {[
                    "Something spicy under ₹300 in 30 minutes, no peanuts, I am vegetarian",
                    "Get me a light jain lunch",
                    "Chicken biryani for two",
                  ].map((s) => (
                    <button key={s} className="chip chip-blue text-xs hover:opacity-90" onClick={() => send(s)}>{s}</button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div
                key={i}
                className={`max-w-[88%] rounded-2xl p-3 text-sm ${
                  m.role === "user" ? "ml-auto bg-[#4b82cf] text-white" : "bg-[#1f2128] text-[#f7f7fb]"
                }`}
              >
                {m.text}
              </div>
            ))}
            {busy && <p className="text-xs text-[#a5a9b4]">Genie is checking kitchens and ingredient lists…</p>}
          </div>

          {trace.length > 0 && (
            <details className="card-soft px-4 py-2.5">
              <summary className="cursor-pointer text-xs text-[#a5a9b4]">
                How Genie checked your order ({trace.length} steps) — click for details
              </summary>
              <ul className="mt-2 space-y-1 text-xs">
                {trace.map((t) => (
                  <li key={t.call_id} className={t.ok === false ? "text-[#ff9aa6]" : "text-[#b7c4d6]"}>
                    {t.ok === undefined ? "◎" : t.ok ? "✓" : "✗"} {t.label ?? t.name}
                    <span className="ml-2 text-[10px] text-[#7b808c]">
                      <details className="inline">
                        <summary className="cursor-pointer">details</summary>
                        <span className="font-mono">{t.name}({JSON.stringify(t.arguments ?? {})})</span>
                      </details>
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {blocks.length > 0 && (
            <div className="space-y-2">
              {blocks.map((b, i) => (
                <div key={i} className="badge-block">
                  <p className="text-xs font-bold">🛡 Blocked for your safety · {b.code}</p>
                  <p className="text-sm">{b.message} {b.next}</p>
                </div>
              ))}
            </div>
          )}

          {preview && (
            <div className="card-soft border-[#c25a12] bg-[#241a12] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-bold text-[#ffb896]">Safe pick for you · ₹{preview.total}</h2>
                <span className="chip chip-peach">Expires in {preview.expires_in_minutes} min</span>
              </div>
              <p className="mt-1 text-xs text-[#c7cad3]">Screened for your diet, allergens and budget. Nothing is ordered until you say yes.</p>
              <div className="mt-3 space-y-2">
                {preview.items.map((item) => (
                  <div key={item.dish_id} className="flex items-center gap-3 rounded-xl bg-[#181a1f] p-2.5">
                    <img src={photoFor(item.dish_id + item.name)} alt={item.name} className="h-16 w-20 rounded-lg object-cover" />
                    <div className="flex-1 text-sm">
                      <p className="font-bold">{item.quantity} × {item.name}</p>
                      <p className="text-xs text-[#a5a9b4]">
                        {item.veg_type} · {item.allergens_known ? (item.allergens.join(", ") || "no listed allergens") : "allergens not listed"}
                      </p>
                      <p className="mt-0.5 text-sm font-bold text-[#ffb896]">₹{item.line_total}</p>
                    </div>
                  </div>
                ))}
              </div>
              {preview.warnings.map((w, i) => <p key={i} className="mt-2 text-xs text-[#ffb896]">{w}</p>)}
              {!secondStep ? (
                <button className="btn-primary mt-3 w-full" disabled={busy} onClick={confirmPreview}>
                  Yes, confirm this order →
                </button>
              ) : (
                <div className="mt-3 rounded-xl bg-[#3a1219] p-3">
                  <p className="text-sm font-semibold">High-value order above ₹2,000: please confirm once more.</p>
                  <button className="btn-primary mt-2 w-full" disabled={busy} onClick={confirmHighValue}>
                    Yes, confirm the ₹{preview.total} order
                  </button>
                </div>
              )}
            </div>
          )}

          {order && (
            <div className="card-soft border-[#3ba776] bg-[#14241d] p-3 text-sm text-[#d7f7e4]">
              ✓ Order {order.id.slice(0, 8)} · {order.status} · ₹{order.total} ·{" "}
              <Link className="underline" href={`/orders/${order.id}`}>Track order</Link>
            </div>
          )}

          <form onSubmit={onSubmit} className="flex gap-2">
            <input
              className="input flex-1"
              placeholder="Ask Genie for another dish, spice level, or budget..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={busy || !loggedIn}
            />
            <button className="btn-blue" disabled={busy || !input.trim() || !loggedIn} type="submit">Send ▷</button>
          </form>
        </div>
      </section>

      <CartPanel
        cart={cart}
        onCartChange={setCart}
        onBudgetOverride={(p) => { setPreview(p); setSecondStep(false); }}
      />
    </div>
  );
}
