"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { OrderOut, OrderStatus } from "@/lib/types";

const STEPS: OrderStatus[] = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
const CANCELLABLE: OrderStatus[] = ["PLACED", "ACCEPTED", "PREPARING"];

export default function OrderTrackingPage() {
  const params = useParams<{ id: string }>();
  const [order, setOrder] = useState<OrderOut | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setOrder(await api<OrderOut>(`/api/orders/${params.id}`));
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [params.id]);

  useEffect(() => {
    load();
    const timer = setInterval(() => {
      void load();
    }, 5000);
    return () => clearInterval(timer);
  }, [load]);

  const cancel = async () => {
    setError("");
    try {
      setOrder(await api<OrderOut>(`/api/orders/${params.id}/cancel`, { method: "POST" }));
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const advance = async () => {
    setError("");
    try {
      setOrder(await api<OrderOut>(`/api/orders/${params.id}/advance`, { method: "POST" }));
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div className="max-w-3xl space-y-4">
      <Link href="/orders" className="text-sm text-[#f97316]">← View order history</Link>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {!order ? (
        <p className="text-sm text-[#43474f]">Loading order…</p>
      ) : (
        <div className="card space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h1 className="text-2xl font-bold">Order #{order.id.slice(0, 8)}</h1>
            <span className="chip bg-[#ffddb3] text-[#5c1900]">{order.status}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {STEPS.map((step, i) => {
              const currentIndex = STEPS.indexOf(order.status);
              const active = order.status !== "CANCELLED" && i <= currentIndex;
              return (
                <span key={step} className={active ? "chip bg-[#ffddb3] text-[#5c1900]" : "chip opacity-60"}>
                  {i + 1}. {step.replace("_", " ")}
                </span>
              );
            })}
          </div>
          <p className="text-sm text-[#43474f]">Total ₹{order.total}</p>
          <ul className="space-y-1 text-sm">
            {order.items.map((item) => (
              <li key={item.dish_id}>{item.quantity} × {item.name} — ₹{item.unit_price * item.quantity}</li>
            ))}
          </ul>
          <div>
            <h2 className="mb-2 text-sm font-semibold">Timeline</h2>
            <ul className="space-y-1 text-xs text-[#43474f]">
              {order.events.map((e, i) => (
                <li key={i}>{e.status} · {e.note}{e.at ? ` · ${e.at}` : ""}</li>
              ))}
            </ul>
          </div>
          <div className="flex flex-wrap gap-2">
            {CANCELLABLE.includes(order.status) && (
              <button className="btn-secondary text-sm" onClick={cancel}>Cancel order</button>
            )}
            {order.status !== "DELIVERED" && order.status !== "CANCELLED" && (
              <button className="btn-secondary text-sm" onClick={advance}>Advance status (dev simulator)</button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
