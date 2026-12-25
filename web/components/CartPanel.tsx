"use client";

import { useEffect, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { CartResponse, PreviewResponse } from "@/lib/types";

export default function CartPanel({
  cart,
  onCartChange,
  onPreview,
}: {
  cart: CartResponse | null;
  onCartChange?: (cart: CartResponse) => void;
  onPreview?: (cart: CartResponse) => void;
  onBudgetOverride?: (preview: PreviewResponse) => void;
}) {
  const [localCart, setLocalCart] = useState<CartResponse | null>(cart);
  const [error, setError] = useState("");

  useEffect(() => setLocalCart(cart), [cart]);

  const setQuantity = async (dish_id: string, quantity: number) => {
    setError("");
    try {
      const updated = await api<CartResponse>("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id, quantity }),
      });
      setLocalCart(updated);
      onCartChange?.(updated);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const current = localCart;
  return (
    <section className="card p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold text-lg">Your cart</h2>
        <span className="chip">Budget ₹{current?.profile_budget ?? 0}</span>
      </div>
      {error && <p className="mb-3 rounded-xl bg-red-50 p-2 text-sm text-red-700">{error}</p>}
      {!current || current.items.length === 0 ? (
        <p className="text-sm text-[#43474f]">Your cart is empty. Browse restaurants or ask Genie.</p>
      ) : (
        <>
          <ul className="space-y-2">
            {current.items.map((item) => (
              <li key={item.dish_id} className="flex items-center justify-between gap-2 border-b border-[#e3e2e7] pb-2 last:border-0">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{item.name}</p>
                  <p className="text-xs text-[#43474f]">
                    ₹{item.unit_price} × {item.quantity}
                    {!item.allergens_known && " · Allergens not listed"}
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    className="btn-secondary px-2 py-1 text-xs"
                    onClick={() => setQuantity(item.dish_id, item.quantity - 1)}
                    aria-label="Decrease quantity"
                  >
                    −
                  </button>
                  <span className="w-5 text-center text-sm">{item.quantity}</span>
                  <button
                    className="btn-secondary px-2 py-1 text-xs"
                    onClick={() => setQuantity(item.dish_id, item.quantity + 1)}
                    aria-label="Increase quantity"
                  >
                    +
                  </button>
                  <button
                    className="ml-1 text-xs text-red-600"
                    onClick={() => setQuantity(item.dish_id, 0)}
                  >
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {current.warnings.map((w, i) => (
            <p key={i} className="mt-2 rounded-xl bg-amber-50 p-2 text-xs text-amber-800">{w}</p>
          ))}
          <div className="mt-3 flex items-center justify-between font-semibold">
            <span>Total</span>
            <span>₹{current.total}</span>
          </div>
          {onPreview && (
            <button className="btn-primary mt-3 w-full" onClick={() => onPreview(current)}>
              Preview order
            </button>
          )}
          {onBudgetOverride && current.warnings.some((w) => w.includes("exceeds your profile budget")) && (
            <button
              className="btn-secondary mt-2 w-full text-xs"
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
        </>
      )}
    </section>
  );
}
