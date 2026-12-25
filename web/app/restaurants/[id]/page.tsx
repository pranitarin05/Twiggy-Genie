"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, errorMessage, getToken } from "@/lib/api";
import { photoFor } from "@/lib/images";
import type { CartResponse, MenuDish, MenuResponse } from "@/lib/types";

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
    if (!getToken()) return;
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

  const remove = async (dishId: string) => {
    try {
      setCart(await api<CartResponse>("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 0 }),
      }));
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const DishCard = ({ dish, allowed }: { dish: MenuDish; allowed: boolean }) => (
    <div className={`card flex flex-wrap items-center gap-3 p-4 ${allowed ? "" : "border-[#7d2430] bg-[#2a1419]"}`}>
      <img src={photoFor(dish.id + dish.name)} alt={dish.name} className="h-16 w-20 rounded-xl object-cover" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={dish.veg_type === "veg" ? "chip chip-mint" : "chip chip-red"}>{dish.veg_type}</span>
          <span className={dish.spice_level >= 3 ? "chip chip-peach" : "chip"}>
            {dish.spice_level >= 3 ? "Spicy" : "Mild"} {dish.spice_level}/5
          </span>
          <span className="chip">{dish.eta_minutes} min</span>
          {dish.jain_friendly && <span className="chip chip-mint">Jain</span>}
        </div>
        <p className="mt-1 text-sm font-bold">{dish.name}</p>
        <p className="text-xs text-[#a5a9b4]">
          Allergens: {dish.allergens_known ? (dish.allergens.join(", ") || "none listed") : "Not listed"}
          {dish.block_reason ? ` · Blocked: ${dish.block_reason.message}` : ""}
        </p>
      </div>
      <div className="flex flex-col items-end gap-2">
        <span className="font-bold text-[#ffb896]">₹{dish.price}</span>
        {allowed ? (
          <button className="btn-primary text-xs" onClick={() => add(dish.id)}>Add to cart</button>
        ) : (
          <button className="btn-secondary text-xs opacity-60" disabled>Blocked</button>
        )}
      </div>
    </div>
  );

  const safe = menu?.dishes.filter((d) => d.allowed_for_user) ?? [];
  const blocked = menu?.dishes.filter((d) => !d.allowed_for_user) ?? [];

  return (
    <div className="space-y-5 py-4">
      <Link href="/browse" className="text-xs text-[#9bc2f5]">← Back to Browse</Link>
      {!getToken() && (
        <div className="card p-6">
          <p className="font-semibold">Log in to see safe dishes for your profile</p>
          <Link href="/" className="btn-primary mt-3 inline-block">Sign up / Test token →</Link>
        </div>
      )}
      {error && <p className="badge-block text-sm">{error}</p>}
      {notice && <p className="chip chip-mint text-xs">{notice}</p>}
      {!menu ? (
        <p className="text-sm text-[#a5a9b4]">{getToken() ? "Loading menu…" : ""}</p>
      ) : (
        <>
          <div className="card grid overflow-hidden md:grid-cols-[400px_1fr]">
            <img src={photoFor(menu.restaurant.id + menu.restaurant.name)} alt={menu.restaurant.name} className="h-60 w-full object-cover md:h-full" />
            <div className="flex flex-col justify-between p-6">
              <div>
                <h1 className="text-3xl font-extrabold">{menu.restaurant.name}</h1>
                <p className="mt-1 text-sm text-[#a5a9b4]">
                  {menu.restaurant.cuisine} · {menu.restaurant.city} · {menu.restaurant.open_hours}
                </p>
                <p className="untrusted mt-4">{menu.restaurant.description}</p>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <span className="chip chip-mint">{safe.length} safe dishes</span>
                <span className="chip chip-red">{blocked.length} blocked for safety</span>
                {cart && cart.items.length > 0 && (
                  <Link href="/chat" className="chip chip-peach">Cart ₹{cart.total} · {cart.items.length} items →</Link>
                )}
              </div>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="space-y-3">
              <h2 className="text-xl font-bold">Safe for your profile</h2>
              {safe.length === 0 ? <p className="card p-4 text-sm text-[#a5a9b4]">No safe dishes at this restaurant right now.</p> :
                safe.map((d) => <DishCard key={d.id} dish={d} allowed />)}
            </section>
            <section className="space-y-3">
              <h2 className="text-xl font-bold text-[#ffb896]">Blocked for your safety</h2>
              {blocked.length === 0 ? <p className="card p-4 text-sm text-[#a5a9b4]">Nothing was blocked here.</p> :
                blocked.map((d) => <DishCard key={d.id} dish={d} allowed={false} />)}
            </section>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <div className="card flex items-center gap-3 p-4">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-2 border-dashed border-[#c25a12] text-xl">🛡</span>
              <div><p className="text-sm font-bold">Allergen Guardrail Active</p><p className="text-xs text-[#a5a9b4]">Checks run in the backend on add, preview and place.</p></div>
            </div>
            <div className="card flex items-center justify-between gap-3 p-4">
              <div><p className="text-sm font-bold">Want more safe options?</p><p className="text-xs text-[#a5a9b4]">Ask Genie to compare other kitchens.</p></div>
              <Link href="/chat" className="btn-primary text-xs">Open Genie Chat</Link>
            </div>
          </div>
          {cart && cart.items.length > 0 && (
            <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
              <p className="text-sm">Cart: <strong>₹{cart.total}</strong> · {cart.items.map((i) => `${i.quantity}× ${i.name}`).join(", ")}</p>
              <div className="flex gap-2">
                <button className="btn-secondary text-xs" onClick={() => remove(cart.items[0].dish_id)}>Remove last item</button>
                <Link href="/chat" className="btn-primary text-xs">Review order preview →</Link>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
