"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import CartPanel from "@/components/CartPanel";
import { api, errorMessage, getToken } from "@/lib/api";
import { reconnectChat, streamChat } from "@/lib/sse";
import type { ApiError, CartResponse, ChatEvent, OrderOut, PreviewResponse } from "@/lib/types";

type TraceItem = {
  call_id: string;
  name: string;
  arguments?: Record<string, unknown>;
  ok?: boolean;
  error?: ApiError;
};

export default function ChatPage() {
  const [sessionId] = useState(() => `s-${Math.random().toString(36).slice(2, 14)}`);
  const [messages, setMessages] = useState<{ role: "user" | "genie"; text: string }[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [secondStep, setSecondStep] = useState(false);
  const [trace, setTrace] = useState<TraceItem[]>([]);
  const [blocks, setBlocks] = useState<ApiError[]>([]);
  const [clarification, setClarification] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [order, setOrder] = useState<OrderOut | null>(null);
  const lastEventIdRef = useRef<number | undefined>(undefined);
  const currentMessageRef = useRef<string>("");

  useEffect(() => {
    if (!getToken()) return;
    api<CartResponse>("/api/cart").then(setCart).catch((err) => setError(errorMessage(err)));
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
      case "tool_call": {
        setTrace((prev) => [
          ...prev,
          { call_id: ev.data.call_id, name: ev.data.name, arguments: ev.data.arguments },
        ]);
        break;
      }
      case "tool_result": {
        setTrace((prev) =>
          prev.map((item) =>
            item.call_id === ev.data.call_id
              ? { ...item, ok: ev.data.ok, error: ev.data.error }
              : item
          )
        );
        break;
      }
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
        setError(`${ev.data.code}: ${ev.data.message} ${ev.data.next}`);
        break;
      case "done":
        if (ev.data.order) setOrder(ev.data.order);
        currentMessageRef.current = "";
        break;
    }
  };

  const send = async (text: string) => {
    setError("");
    setBusy(true);
    currentMessageRef.current = "";
    setMessages((prev) => [...prev, { role: "user", text }]);
    try {
      await streamChat(text, sessionId, handleEvent);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || busy) return;
    const text = input.trim();
    setInput("");
    void send(text);
  };

  const confirmPreview = async () => {
    if (!preview) return;
    setError("");
    setBusy(true);
    try {
      await api("/api/chat/confirm", {
        method: "POST",
        body: JSON.stringify({ preview_id: preview.preview_id }),
      });
      if (preview.requires_second_confirmation && preview.second_confirmation_id) {
        setSecondStep(true);
        setBusy(false);
        return;
      }
      await send("yes");
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  const confirmHighValue = async () => {
    if (!preview?.second_confirmation_id) return;
    setError("");
    setBusy(true);
    try {
      const placed = await api<OrderOut>("/api/orders/place", {
        method: "POST",
        body: JSON.stringify({
          preview_id: preview.preview_id,
          second_confirmation_id: preview.second_confirmation_id,
        }),
      });
      setOrder(placed);
      setPreview(null);
      setSecondStep(false);
      setMessages((prev) => [...prev, { role: "genie", text: `Order ${placed.id} placed (₹${placed.total}).` }]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const reconnect = async () => {
    setError("");
    try {
      await reconnectChat(sessionId, lastEventIdRef.current, handleEvent);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div className="grid gap-6 md:grid-cols-[1fr_340px]">
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Ask the Genie</h1>
            <p className="text-xs text-[#43474f]">Filtered by your profile · All checks run in the backend</p>
          </div>
          <button className="btn-secondary text-xs" onClick={reconnect}>Reconnect stream</button>
        </div>
        {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {clarification && (
          <div className="rounded-xl bg-[#ffddb3] p-3 text-sm text-[#5c1900]">
            <strong>One quick question:</strong> {clarification}
          </div>
        )}
        <div className="card min-h-72 space-y-3 p-4">
          {messages.length === 0 && (
            <p className="text-sm text-[#43474f]">
              Try: “something spicy under ₹300 in 30 minutes, no peanuts, I am vegetarian”
            </p>
          )}
          {messages.map((m, i) => (
            <div
              key={i}
              className={`max-w-[85%] rounded-2xl p-3 text-sm ${
                m.role === "user" ? "ml-auto bg-[#ffddb3] text-[#5c1900]" : "bg-[#faf9fe]"
              }`}
            >
              {m.text}
            </div>
          ))}
          {busy && <p className="text-xs text-[#43474f]">Genie is working…</p>}
        </div>

        {preview && (
          <div className="card border-[#f97316] p-4">
            <h2 className="font-semibold">Order preview · ₹{preview.total}</h2>
            <p className="text-xs text-[#43474f]">
              Expires in {preview.expires_in_minutes} minutes · Nothing is ordered until you confirm.
            </p>
            <ul className="mt-2 space-y-1 text-sm">
              {preview.items.map((item) => (
                <li key={item.dish_id}>
                  {item.quantity} × {item.name} — ₹{item.line_total}
                </li>
              ))}
            </ul>
            {preview.warnings.map((w, i) => (
              <p key={i} className="mt-2 rounded-xl bg-amber-50 p-2 text-xs text-amber-800">{w}</p>
            ))}
            {!secondStep ? (
              <button className="btn-primary mt-3" disabled={busy} onClick={confirmPreview}>
                Yes, confirm this order
              </button>
            ) : (
              <div className="mt-3 rounded-xl bg-[#ffddb3] p-3">
                <p className="text-sm font-medium text-[#5c1900]">
                  High-value order above ₹2,000: please confirm once more.
                </p>
                <button className="btn-primary mt-2" disabled={busy} onClick={confirmHighValue}>
                  Yes, confirm the ₹{preview.total} order
                </button>
              </div>
            )}
          </div>
        )}
        {order && (
          <div className="rounded-xl bg-green-50 p-3 text-sm text-green-800">
            Order {order.id} · {order.status} · ₹{order.total} ·{" "}
            <a className="underline" href={`/orders/${order.id}`}>Track order</a>
          </div>
        )}

        {trace.length > 0 && (
          <details className="card p-4" open>
            <summary className="cursor-pointer text-sm font-semibold">What I am doing ({trace.length} tool calls)</summary>
            <ul className="mt-2 space-y-1 text-xs">
              {trace.map((t) => (
                <li key={t.call_id} className="font-mono">
                  <span className={t.ok === false ? "text-red-700" : "text-green-800"}>
                    {t.ok === undefined ? "→" : t.ok ? "✓" : "✗"}
                  </span>{" "}
                  {t.name}({JSON.stringify(t.arguments)})
                </li>
              ))}
            </ul>
          </details>
        )}
        {blocks.length > 0 && (
          <div className="card space-y-2 p-4">
            <h3 className="text-sm font-semibold">Blocked by guardrails</h3>
            {blocks.map((b, i) => (
              <p key={i} className="rounded-xl bg-red-50 p-2 text-xs text-red-700">
                <strong>{b.code}:</strong> {b.message} {b.next}
              </p>
            ))}
          </div>
        )}

        <form onSubmit={onSubmit} className="flex gap-2">
          <input
            className="w-full rounded-xl border border-[#e3e2e7] bg-white p-3 text-sm"
            placeholder="Ask Genie for food…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={busy}
          />
          <button className="btn-primary" disabled={busy || !input.trim()} type="submit">
            Send
          </button>
        </form>
      </div>
      <CartPanel
        cart={cart}
        onCartChange={setCart}
        onBudgetOverride={(p) => {
          setPreview(p);
          setSecondStep(false);
        }}
      />
    </div>
  );
}
