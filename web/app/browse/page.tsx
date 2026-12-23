"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage, getToken } from "@/lib/api";
import type { RestaurantsResponse } from "@/lib/types";

export default function BrowsePage() {
  const [data, setData] = useState<RestaurantsResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [cuisine, setCuisine] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [vegOnly, setVegOnly] = useState(false);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (cuisine) params.set("cuisine", cuisine);
      if (maxEta) params.set("max_eta_minutes", maxEta);
      if (maxPrice) params.set("max_price", maxPrice);
      if (vegOnly) params.set("veg_only", "true");
      params.set("limit", "24");
      setData(await api<RestaurantsResponse>(`/api/restaurants?${params}`));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!getToken()) return;
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Browse restaurants</h1>
      <div className="card flex flex-wrap items-end gap-3 p-4 text-sm">
        <label>
          Cuisine
          <select
            className="ml-2 rounded-xl border border-[#e3e2e7] p-2"
            value={cuisine}
            onChange={(e) => setCuisine(e.target.value)}
          >
            <option value="">All</option>
            {["South Indian", "Chinese", "Biryani", "Street Food", "Healthy", "Desserts", "North Indian", "Seafood"].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Max ETA (min)
          <input
            type="number"
            min={1}
            className="ml-2 w-20 rounded-xl border border-[#e3e2e7] p-2"
            value={maxEta}
            onChange={(e) => setMaxEta(e.target.value)}
          />
        </label>
        <label>
          Max dish ₹
          <input
            type="number"
            min={1}
            className="ml-2 w-24 rounded-xl border border-[#e3e2e7] p-2"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
          />
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} />
          Pure Veg
        </label>
        <button className="btn-primary" onClick={load}>Apply filters</button>
      </div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {loading ? (
        <p className="text-sm text-[#43474f]">Loading kitchens…</p>
      ) : !data || data.restaurants.length === 0 ? (
        <p className="card p-5 text-sm text-[#43474f]">No restaurants match your filters.</p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.restaurants.map((r) => (
            <Link key={r.id} href={`/restaurants/${r.id}`} className="card block p-4 hover:border-[#f97316]">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-semibold">{r.name}</h2>
                <span className="chip">★ {r.rating}</span>
              </div>
              <p className="mt-1 text-xs text-[#43474f]">{r.cuisine} · {r.city} · {r.open_hours}</p>
              <div className="mt-3 flex gap-2 text-xs">
                <span className="chip">From ₹{r.min_price}</span>
                <span className="chip">{r.min_eta_minutes} min</span>
                <span className="chip">Band {r.price_band}</span>
              </div>
              <p className="untrusted mt-3">{r.description}</p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
