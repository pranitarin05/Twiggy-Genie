"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import CartPanel from "@/components/CartPanel";
import { api, errorMessage } from "@/lib/api";
import type { CartResponse, MenuResponse } from "@/lib/types";

export default function RestaurantMenuPage() {
  const params = useParams<{ id: string }>();
  const [menu, setMenu] = useState<MenuResponse | null>(null);
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    try {
      const [m, c] = await Promise.all([
        api<MenuResponse>(`/api/restaurants/${params.id}/menu`),
        api<CartResponse>("/api/cart"),
      ]);
      setMenu(m);
      setCart(c);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.id]);

  const add = async (dishId: string) => {
    setError("");
    setNotice("");
    try {
      const updated = await api<CartResponse>("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      setCart(updated);
      setNotice("Added to cart.");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div className="grid gap-6 md:grid-cols-[1fr_320px]">
      <div className="space-y-4">
        <Link href="/browse" className="text-sm text-[#f97316]">← Back to Browse</Link>
        {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {notice && <p className="rounded-xl bg-green-50 p-2 text-sm text-green-800">{notice}</p>}
        {!menu ? (
          <p className="text-sm text-[#43474f]">Loading menu…</p>
        ) : (
          <>
            <div className="card p-5">
              <h1 className="text-2xl font-bold">{menu.restaurant.name}</h1>
              <p className="mt-1 text-sm text-[#43474f]">
                {menu.restaurant.cuisine} · {menu.restaurant.city} · ★ {menu.restaurant.rating} · {menu.restaurant.open_hours}
              </p>
              <p className="untrusted mt-3">{menu.restaurant.description}</p>
              <div className="mt-3 flex gap-2 text-xs">
                <span className="chip">{menu.dishes.filter((d) => d.allowed_for_user).length} safe dishes</span>
                <span className="chip">{menu.dishes.filter((d) => !d.allowed_for_user).length} blocked for safety</span>
              </div>
            </div>
            <div className="space-y-2">
              {menu.dishes.map((dish) => (
                <div key={dish.id} className="card flex flex-wrap items-center justify-between gap-3 p-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-block h-2.5 w-2.5 rounded-full ${
                          dish.veg_type === "veg" ? "bg-green-700" : dish.veg_type === "egg" ? "bg-amber-500" : "bg-red-700"
                        }`}
                      />
                      <h2 className="font-medium">{dish.name}</h2>
                      {dish.jain_friendly && <span className="chip">Jain</span>}
                      <span className="chip">Spice {dish.spice_level}/5</span>
                      <span className="chip">{dish.eta_minutes} min</span>
                    </div>
                    <p className="mt-1 text-xs text-[#43474f]">
                      ₹{dish.price} · {dish.allergens_known ? `Allergens: ${dish.allergens.join(", ") || "none listed"}` : "Allergens not listed"}
                    </p>
                    {dish.block_reason && (
                      <p className="mt-2 rounded-xl bg-red-50 p-2 text-xs text-red-700">
                        <strong>{dish.block_reason.code}:</strong> {dish.block_reason.message} {dish.block_reason.next}
                      </p>
                    )}
                  </div>
                  <button
                    className={dish.allowed_for_user ? "btn-primary text-sm" : "btn-secondary text-sm opacity-60"}
                    disabled={!dish.allowed_for_user}
                    onClick={() => add(dish.id)}
                  >
                    {dish.allowed_for_user ? "Add to cart" : "Blocked"}
                  </button>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
      <CartPanel cart={cart} onCartChange={setCart} />
    </div>
  );
}
