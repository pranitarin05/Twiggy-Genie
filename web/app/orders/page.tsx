"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage, getToken } from "@/lib/api";
import type { OrdersResponse } from "@/lib/types";

export default function OrdersPage() {
  const [orders, setOrders] = useState<OrdersResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getToken()) return;
    api<OrdersResponse>("/api/orders")
      .then(setOrders)
      .catch((err) => setError(errorMessage(err)));
  }, []);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Order history</h1>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {!orders ? (
        <p className="text-sm text-[#43474f]">Loading orders…</p>
      ) : orders.orders.length === 0 ? (
        <div className="card p-5 text-sm text-[#43474f]">
          No past orders yet. <Link className="text-[#f97316] underline" href="/chat">Start ordering with Genie</Link>.
        </div>
      ) : (
        <div className="space-y-3">
          {orders.orders.map((o) => (
            <div key={o.id} className="card flex flex-wrap items-center justify-between gap-3 p-4">
              <div>
                <p className="font-semibold">#{o.id.slice(0, 8)} · {o.status}</p>
                <p className="text-xs text-[#43474f]">
                  {o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")} · ₹{o.total}
                </p>
              </div>
              <Link className="btn-secondary text-sm" href={`/orders/${o.id}`}>Track order</Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
