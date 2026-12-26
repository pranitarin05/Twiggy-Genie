"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage, getToken } from "@/lib/api";
import { photoFor } from "@/lib/images";
import type { ProfileOut, RestaurantsResponse } from "@/lib/types";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function BrowsePage() {
  const [data, setData] = useState<RestaurantsResponse | null>(null);
  const [upcoming, setUpcoming] = useState<RestaurantsResponse | null>(null);
  const [profile, setProfile] = useState<ProfileOut | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [vegOnly, setVegOnly] = useState(false);
  const [under30, setUnder30] = useState(false);
  const [under300, setUnder300] = useState(false);
  const [cuisine, setCuisine] = useState("");
  const [cityOverride, setCityOverride] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ limit: "24" });
      if (query.trim()) params.set("query", query.trim());
      if (cuisine) params.set("cuisine", cuisine);
      if (vegOnly) params.set("veg_only", "true");
      if (under30) params.set("max_eta_minutes", "30");
      if (under300) params.set("max_price", "300");
      if (cityOverride) params.set("city", cityOverride);
      const result = await api<RestaurantsResponse>(`/api/restaurants?${params}`);
      setData(result);
      if (result.restaurants.length === 0) {
        const upcomingParams = new URLSearchParams({ limit: "8", show_upcoming: "true" });
        if (cityOverride) upcomingParams.set("city", cityOverride);
        setUpcoming(await api<RestaurantsResponse>(`/api/restaurants?${upcomingParams}`));
      } else {
        setUpcoming(null);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!getToken()) {
      setLoading(false);
      return;
    }
    api<ProfileOut>("/api/profile").then(setProfile).catch((err) => setError(errorMessage(err)));
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const clear = () => {
    setQuery(""); setCuisine(""); setVegOnly(false); setUnder30(false); setUnder300(false);
    setTimeout(load, 0);
  };

  const switchCity = async (city: string) => {
    setCityOverride(city);
    try {
      await api("/api/profile", { method: "PATCH", body: JSON.stringify({ city }) });
      const p = await api<ProfileOut>("/api/profile");
      setProfile(p);
    } catch { /* keep override for this view */ }
    setTimeout(load, 0);
  };

  const city = cityOverride || profile?.city || "your city";
  const ist = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: true }).format(new Date());

  return (
    <div className="space-y-6 py-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold md:text-4xl">
            Browse restaurants in <span className="text-[#ffb896]">{city}</span>
          </h1>
          <p className="mt-1 text-sm text-[#a5a9b4]">
            Filtered for {profile?.diet ?? "your diet"}{profile?.allergens.length ? ` · No ${profile.allergens.join(", ")}` : ""} · IST {ist}
          </p>
        </div>
        <div className="flex gap-2">
          <span className="chip chip-blue">Ready</span>
          <span className="chip">{loading ? "Loading…" : "Loaded"}</span>
          <span className="chip">{data?.restaurants.length ?? 0} open</span>
        </div>
      </div>

      <div className="card flex flex-wrap items-center gap-3 p-4">
        <input
          className="input max-w-xs flex-1"
          placeholder="Search restaurants, dishes, or cuisines..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && load()}
        />
        <select className="input max-w-[180px]" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
          <option value="">All cuisines</option>
          {["South Indian", "Chinese", "Biryani", "Street Food", "Healthy", "Desserts", "North Indian", "Seafood"].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <button className={vegOnly ? "chip chip-peach" : "chip"} onClick={() => setVegOnly((v) => !v)}>Pure Veg</button>
        <button className={under30 ? "chip chip-peach" : "chip"} onClick={() => setUnder30((v) => !v)}>Under 30 min</button>
        <button className={under300 ? "chip chip-peach" : "chip"} onClick={() => setUnder300((v) => !v)}>Under ₹300</button>
        <button className="btn-blue text-xs" onClick={load}>Apply filters</button>
        <button className="text-xs text-[#a5a9b4] underline" onClick={clear}>Clear filters</button>
      </div>

      {!getToken() && (
        <div className="card p-6 text-center">
          <p className="text-lg font-semibold">Log in to see kitchens near you</p>
          <p className="mt-1 text-sm text-[#a5a9b4]">Your diet, allergens and city decide which dishes are safe.</p>
          <Link href="/" className="btn-primary mt-4 inline-block">Sign up / Use a test token →</Link>
        </div>
      )}
      {error && <p className="badge-block text-sm">{error}</p>}

      {getToken() && loading && <p className="text-sm text-[#a5a9b4]">Checking live kitchen availability in IST…</p>}

      {getToken() && !loading && data && data.restaurants.length === 0 && (
        <div className="space-y-4">
          <div className="card p-5">
            <p className="text-lg font-semibold text-[#ffb896]">Kitchens in {city} are closed right now ({ist} IST)</p>
            <p className="mt-1 text-sm text-[#a5a9b4]">
              We never show closed kitchens as open. Below are Bengaluru kitchens opening soon — or switch to a city
              with late-night service (18:00–02:00 IST).
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {["Mumbai", "Hyderabad", "Chennai"].map((c) => (
                <button key={c} className="btn-primary text-xs" onClick={() => switchCity(c)}>Switch to {c} (open now)</button>
              ))}
              <button className="text-xs text-[#ffb896] underline" onClick={clear}>Clear filters</button>
              <Link href="/chat" className="btn-secondary text-xs">Ask Genie</Link>
            </div>
          </div>
          {upcoming && upcoming.restaurants.length > 0 && (
            <div>
              <h2 className="mb-3 text-lg font-bold">Opening soon in {city}</h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {upcoming.restaurants.map((r) => (
                  <div key={r.id} className="card overflow-hidden opacity-90">
                    <div className="relative h-36 overflow-hidden">
                      <img src={photoFor(r.id + r.name)} alt={r.name} className="h-full w-full object-cover" />
                      <span className="chip chip-peach absolute left-2 top-2">Opens {r.open_hours.split("-")[0]} IST</span>
                    </div>
                    <div className="space-y-1 p-3">
                      <p className="font-bold">{r.name}</p>
                      <p className="text-xs text-[#a5a9b4]">{r.cuisine} · {r.city}</p>
                      <div className="flex justify-between border-t border-[#2e323c] pt-2 text-xs text-[#ffb896]">
                        <span>From ₹{r.min_price}</span><span>★ {r.rating}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {getToken() && !loading && data && data.restaurants.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {data.restaurants.map((r) => (
            <Link key={r.id} href={`/restaurants/${r.id}`} className="card group overflow-hidden transition hover:border-[#ffb896]">
              <div className="relative h-40 overflow-hidden">
                <img src={photoFor(r.id + r.name)} alt={r.name} className="h-full w-full object-cover transition group-hover:scale-105" />
                <span className="chip chip-mint absolute left-2 top-2">Pure Veg · Jain</span>
              </div>
              <div className="space-y-1 p-3">
                <h2 className="font-bold">{r.name}</h2>
                <p className="text-xs text-[#a5a9b4]">{r.cuisine} · {r.city}</p>
                <div className="flex items-center justify-between border-t border-[#2e323c] pt-2 text-xs text-[#ffb896]">
                  <span>{r.min_eta_minutes} min · From ₹{r.min_price}</span>
                  <span>★ {r.rating}</span>
                </div>
                <p className="untrusted mt-2 line-clamp-2">{r.description}</p>
              </div>
            </Link>
          ))}
        </div>
      )}

      <div className="grid gap-3 md:grid-cols-3">
        <div className="card flex items-center gap-3 p-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-2 border-dashed border-[#c25a12] text-xl">✦</span>
          <div><p className="text-sm font-bold">Genie Shortcut</p><p className="text-xs text-[#a5a9b4]">Spicy under ₹300 in 30 min</p></div>
        </div>
        <div className="card flex items-center gap-3 p-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#d7f7e4] text-xl">🛡</span>
          <div><p className="text-sm font-bold">Active Guardrail</p><p className="text-xs text-[#a5a9b4]">Unsafe dishes flagged on every menu</p></div>
        </div>
        <div className="card flex items-center gap-3 p-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#c25a12] text-xl">⚡</span>
          <div><p className="text-sm font-bold">Fast Dispatch</p><p className="text-xs text-[#a5a9b4]">Live ETA from distance + prep time</p></div>
        </div>
      </div>
    </div>
  );
}
