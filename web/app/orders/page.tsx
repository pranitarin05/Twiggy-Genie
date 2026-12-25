"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage, getToken } from "@/lib/api";
import { photoFor } from "@/lib/images";
import type { OrdersResponse } from "@/lib/types";

export default function OrdersPage() {
  const [orders, setOrders] = useState<OrdersResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getToken()) return;
    api<OrdersResponse>("/api/orders").then(setOrders).catch((err) => setError(errorMessage(err)));
  }, []);

  return (
    <div className="space-y-5 py-4">
      <div>
        <h1 className="text-3xl font-extrabold">Order history</h1>
        <p className="mt-1 text-sm text-[#a5a9b4]">Your past meals, all screened for your diet and allergies.</p>
      </div>
      {!getToken() && (
        <div className="card p-6">
          <p className="font-semibold">Log in to see your orders</p>
          <Link href="/" className="btn-primary mt-3 inline-block">Sign up / Test token →</Link>
        </div>
      )}
      {error && <p className="badge-block text-sm">{error}</p>}
      {getToken() && !orders ? <p className="text-sm text-[#a5a9b4]">Loading orders…</p> : null}
      {orders && orders.orders.length === 0 && (
        <div className="card p-6 text-sm text-[#a5a9b4]">
          No past orders yet. <Link className="text-[#ffb896] underline" href="/chat">Start ordering with Genie</Link>.
        </div>
      )}
      {orders && orders.orders.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          {orders.orders.map((o) => (
            <Link key={o.id} href={`/orders/${o.id}`} className="card flex items-center gap-4 p-4 hover:border-[#ffb896]">
              <img src={photoFor(o.items[0]?.dish_id ?? o.id)} alt="Order" className="h-16 w-20 rounded-xl object-cover" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <p className="font-bold">#{o.id.slice(0, 8)}</p>
                  <span className={o.status === "CANCELLED" ? "chip chip-red" : "chip chip-mint"}>{o.status}</span>
                </div>
                <p className="mt-1 truncate text-xs text-[#a5a9b4]">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</p>
                <p className="mt-1 text-sm font-bold text-[#ffb896]">₹{o.total}</p>
              </div>
              <span className="text-xs text-[#9bc2f5]">Track →</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
