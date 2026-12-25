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
    try { setOrder(await api<OrderOut>(`/api/orders/${params.id}`)); }
    catch (err) { setError(errorMessage(err)); }
  }, [params.id]);

  useEffect(() => {
    load();
    const timer = setInterval(() => { void load(); }, 5000);
    return () => clearInterval(timer);
  }, [load]);

  const act = async (action: "cancel" | "advance") => {
    setError("");
    try { setOrder(await api<OrderOut>(`/api/orders/${params.id}/${action}`, { method: "POST" })); }
    catch (err) { setError(errorMessage(err)); }
  };

  return (
    <div className="max-w-3xl space-y-5 py-4">
      <Link href="/orders" className="text-xs text-[#9bc2f5]">← View order history</Link>
      {error && <p className="badge-block text-sm">{error}</p>}
      {!order ? <p className="text-sm text-[#a5a9b4]">Loading order…</p> : (
        <div className="card space-y-5 p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-2xl font-extrabold">Order #{order.id.slice(0, 8)}</h1>
              <p className="text-xs text-[#a5a9b4]">Total ₹{order.total}</p>
            </div>
            <span className={order.status === "CANCELLED" ? "chip chip-red" : "chip chip-mint"}>{order.status}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {STEPS.map((step, i) => {
              const active = order.status !== "CANCELLED" && i <= STEPS.indexOf(order.status);
              return <span key={step} className={active ? "chip chip-peach" : "chip opacity-60"}>{i + 1}. {step.replace("_", " ")}</span>;
            })}
          </div>
          <div className="card-soft p-4">
            <p className="mb-2 text-sm font-bold">Your items</p>
            <ul className="space-y-1 text-sm">
              {order.items.map((item) => (
                <li key={item.dish_id} className="flex justify-between">
                  <span>{item.quantity} × {item.name}</span>
                  <span className="text-[#ffb896]">₹{item.unit_price * item.quantity}</span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="mb-2 text-sm font-bold">Timeline</h2>
            <ul className="space-y-1 text-xs text-[#a5a9b4]">
              {order.events.map((e, i) => <li key={i}>✓ {e.status} · {e.note}{e.at ? ` · ${e.at}` : ""}</li>)}
            </ul>
          </div>
          <div className="flex flex-wrap gap-2">
            {CANCELLABLE.includes(order.status) && <button className="btn-secondary text-xs" onClick={() => act("cancel")}>Cancel order</button>}
            {order.status !== "DELIVERED" && order.status !== "CANCELLED" && (
              <button className="btn-primary text-xs" onClick={() => act("advance")}>Advance status (dev simulator)</button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
