"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { photoFor } from "@/lib/images";
import type { CartResponse, PreviewResponse } from "@/lib/types";

export default function CartPanel({
  cart,
  onCartChange,
  onPreview,
  onBudgetOverride,
}: {
  cart: CartResponse | null;
  onCartChange?: (cart: CartResponse) => void;
  onPreview?: (cart: CartResponse) => void;
  onBudgetOverride?: (preview: PreviewResponse) => void;
}) {
  const [localCart, setLocalCart] = useState<CartResponse | null>(cart);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => setLocalCart(cart), [cart]);

  const setQuantity = async (dish_id: string, quantity: number) => {
    setError("");
    setBusy(true);
    try {
      const updated = await api<CartResponse>("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id, quantity }),
      });
      setLocalCart(updated);
      onCartChange?.(updated);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const current = localCart;
  const budget = current?.profile_budget ?? 0;
  const pct = budget > 0 && current ? Math.min(100, Math.round(current.total / budget * 100)) : 0;
  const overBudget = current ? current.total > budget : false;

  return (
    <aside className="card space-y-4 p-5">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-xl font-bold"><span>🛍</span> Your Cart</h2>
        <span className="chip chip-peach">{current?.items.length ?? 0} {current?.items.length === 1 ? "item" : "items"}</span>
      </div>

      <div className="card-soft p-3">
        <div className="flex justify-between text-xs text-[#c7cad3]">
          <span>Meal budget</span>
          <span className={overBudget ? "font-bold text-[#ffb896]" : ""}>₹{current?.total ?? 0} / ₹{budget}</span>
        </div>
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#121317]">
          <div className={`h-full rounded-full ${overBudget ? "bg-[#f97316]" : "bg-[#3ba776]"}`} style={{ width: `${pct}%` }} />
        </div>
      </div>

      {error && <p className="badge-block text-xs">{error}</p>}

      {!current || current.items.length === 0 ? (
        <div className="card-soft p-4 text-center text-sm text-[#a5a9b4]">
          Your cart is empty. Ask Genie for a dish or browse kitchens.
        </div>
      ) : (
        <div className="space-y-2">
          {current.items.map((item) => (
            <div key={item.dish_id} className="card-soft flex items-center gap-3 p-2.5">
              <img src={photoFor(item.dish_id + item.name)} alt={item.name} className="h-14 w-14 rounded-xl object-cover" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold">{item.name}</p>
                <p className="text-xs text-[#a5a9b4]">₹{item.unit_price} each{!item.allergens_known && " · Allergens not listed"}</p>
              </div>
              <div className="flex items-center gap-1">
                <button className="chip px-2" disabled={busy} onClick={() => setQuantity(item.dish_id, item.quantity - 1)}>−</button>
                <span className="w-5 text-center text-sm">{item.quantity}</span>
                <button className="chip px-2" disabled={busy} onClick={() => setQuantity(item.dish_id, item.quantity + 1)}>+</button>
                <button className="ml-1 text-sm text-[#ff9aa6]" disabled={busy} onClick={() => setQuantity(item.dish_id, 0)} title="Remove">🗑</button>
              </div>
            </div>
          ))}
          {current.warnings.map((w, i) => (
            <p key={i} className="badge-block text-xs">{w}</p>
          ))}
          <div className="flex items-center justify-between border-t border-[#2e323c] pt-3 text-sm font-bold">
            <span>Item total</span>
            <span className="text-[#ffb896]">₹{current.total}</span>
          </div>
          {onPreview && (
            <button className="btn-primary w-full" disabled={busy} onClick={() => onPreview(current)}>
              Review order preview →
            </button>
          )}
          {onBudgetOverride && overBudget && (
            <button
              className="btn-secondary w-full text-xs"
              disabled={busy}
              onClick={async () => {
                setError("");
                try {
                  const p = await api<PreviewResponse>("/api/cart/preview", {
                    method: "POST",
                    body: JSON.stringify({ channel: "genie", allow_profile_budget_override: true }),
                  });
                  onBudgetOverride(p);
                } catch (err) {
                  setError(errorMessage(err));
                }
              }}
            >
              Yes, exceed my profile budget once
            </button>
          )}
        </div>
      )}

      <div className="border-t border-[#2e323c] pt-3">
        <p className="mb-2 text-xs font-semibold text-[#a5a9b4]">Try asking Genie</p>
        <div className="flex flex-wrap gap-1.5">
          {["Spicy under ₹300", "Crispy dosa in 20 min", "Light jain lunch"].map((s) => (
            <Link key={s} href={`/chat?q=${encodeURIComponent(s)}`} className="chip text-xs hover:border-[#ffb896]">{s}</Link>
          ))}
        </div>
      </div>
      <div className="card-soft border-[#5c1900] bg-[#241a12] p-3 text-xs text-[#ffd7b8]">
        ◈ Nothing is ordered until you confirm the 10-minute Order Preview.
      </div>
    </aside>
  );
}
