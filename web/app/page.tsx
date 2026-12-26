"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { api, errorMessage, getToken, setToken } from "@/lib/api";
import { HERO_DOSA, HERO_PANEER } from "@/lib/images";
import type { AuthResponse, Diet, ProfileOut } from "@/lib/types";

const DIETS: Diet[] = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

function liveCity(): string {
  const hour = Number(
    new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      hour12: false,
    }).format(new Date())
  );
  return hour >= 10 && hour < 23 ? "Bengaluru" : "Mumbai";
}

export default function HomePage() {
  const router = useRouter();
  const [loggedIn, setLoggedIn] = useState(false);
  const [profile, setProfile] = useState<ProfileOut | null>(null);
  const [mode, setMode] = useState<"signup" | "login">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [diet, setDiet] = useState<Diet>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [city, setCity] = useState(liveCity);
  const [budget, setBudget] = useState(1000);
  const [addressLine, setAddressLine] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (getToken()) {
      setLoggedIn(true);
      api<ProfileOut>("/api/profile").then(setProfile).catch(() => undefined);
    }
  }, []);

  const toggle = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const body =
        mode === "signup"
          ? { email, password, name, diet, allergens, city, budget, address_line: addressLine }
          : { email, password };
      const res = await api<AuthResponse>(`/api/auth/${mode === "signup" ? "signup" : "login"}`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setToken(res.token);
      router.push("/chat");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const demo = async () => {
    setError("");
    setLoading(true);
    try {
      const res = await api<{ token: string }>("/api/eval/token", {
        method: "POST",
        body: JSON.stringify({ diet, allergens, city: liveCity(), budget }),
      });
      setToken(res.token);
      router.push("/chat");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid items-start gap-8 py-6 md:grid-cols-[1fr_480px] md:py-12">
      <section className="space-y-6">
        <div className="flex items-center gap-3">
          <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-[#c25a12] text-2xl text-white">✦</span>
          <div>
            <p className="text-xl font-bold">Twiggy Genie</p>
            <p className="text-xs text-[#a5a9b4]">Diet-aware food ordering for India</p>
          </div>
        </div>
        <h1 className="text-4xl font-extrabold leading-tight md:text-5xl">
          Order by chatting, with your <span className="text-[#ffb896]">diet protected.</span>
        </h1>
        <p className="max-w-lg text-sm leading-relaxed text-[#c7cad3]">
          Tell us your dietary rules, allergies, city and meal budget once. Our AI Genie checks every ingredient
          and blocks unsafe dishes before they reach your cart.
        </p>

        <div className="grid max-w-xl grid-cols-2 gap-3">
          <div className="card overflow-hidden">
            <img src={HERO_PANEER} alt="Paneer Tikka Masala" className="h-40 w-full object-cover" />
            <div className="p-3">
              <div className="mb-1 flex gap-1.5">
                <span className="chip chip-mint">Veg · Nut-free</span>
                <span className="chip chip-peach">Spicy</span>
              </div>
              <p className="text-sm font-semibold">Paneer Tikka Masala</p>
              <p className="text-xs text-[#ffb896]">₹260 · 24 min</p>
            </div>
          </div>
          <div className="card overflow-hidden">
            <img src={HERO_DOSA} alt="Ghee Roast Dosa" className="h-40 w-full object-cover" />
            <div className="p-3">
              <div className="mb-1 flex gap-1.5">
                <span className="chip chip-mint">Jain option</span>
                <span className="chip">Mild</span>
              </div>
              <p className="text-sm font-semibold">Ghee Roast Dosa</p>
              <p className="text-xs text-[#ffb896]">₹180 · 20 min</p>
            </div>
          </div>
        </div>

        <div className="card max-w-xl border-[#243b52] bg-[#16202e] p-4">
          <p className="text-sm font-semibold">◈ Always-on safety guardrails</p>
          <p className="mt-1 text-xs text-[#b7c4d6]">
            Nothing is ever ordered without your explicit yes, and orders above ₹2,000 require a second confirmation.
          </p>
        </div>

        {loggedIn && (
          <div className="flex flex-wrap items-center gap-3">
            <Link href="/chat" className="btn-primary">Continue to Genie Chat →</Link>
            {profile && <span className="chip chip-mint">Signed in as {profile.name}</span>}
          </div>
        )}
      </section>

      <section className="card p-6">
        <div className="mb-5 flex items-center justify-between border-b border-[#2e323c] pb-3">
          <div className="flex gap-2">
            <button className={mode === "signup" ? "chip chip-blue" : "chip"} onClick={() => setMode("signup")}>
              Sign up
            </button>
            <button className={mode === "login" ? "chip chip-blue" : "chip"} onClick={() => setMode("login")}>
              Log in
            </button>
          </div>
          <button className="text-xs text-[#ffb896] underline" onClick={demo} disabled={loading}>
            Use a test token
          </button>
        </div>
        {error && <p className="badge-block mb-4 text-xs">{error}</p>}
        <form onSubmit={submit} className="space-y-3">
          {mode === "signup" && (
            <label className="block text-xs font-medium text-[#c7cad3]">
              Full name
              <input className="input mt-1" value={name} onChange={(e) => setName(e.target.value)} placeholder="Meera Shah" />
            </label>
          )}
          <label className="block text-xs font-medium text-[#c7cad3]">
            Email
            <input className="input mt-1" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
          </label>
          <label className="block text-xs font-medium text-[#c7cad3]">
            Password (8+ characters)
            <input className="input mt-1" type="password" required minLength={mode === "signup" ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {mode === "signup" && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <label className="block text-xs font-medium text-[#c7cad3]">
                  City
                  <select className="input mt-1" value={city} onChange={(e) => setCity(e.target.value)}>
                    {CITIES.map((c) => <option key={c}>{c}</option>)}
                  </select>
                </label>
                <label className="block text-xs font-medium text-[#c7cad3]">
                  Meal budget (₹)
                  <input className="input mt-1" type="number" min={1} value={budget} onChange={(e) => setBudget(Number(e.target.value))} />
                </label>
              </div>
              <fieldset>
                <legend className="mb-2 text-xs font-medium text-[#c7cad3]">Dietary preference</legend>
                <div className="flex flex-wrap gap-2">
                  {DIETS.map((d) => (
                    <button type="button" key={d} className={diet === d ? "chip chip-blue" : "chip"} onClick={() => setDiet(d)}>{d}</button>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend className="mb-2 text-xs font-medium text-[#c7cad3]">Allergies (strictly blocked)</legend>
                <div className="flex flex-wrap gap-2">
                  {ALLERGENS.map((a) => (
                    <button type="button" key={a} className={allergens.includes(a) ? "chip chip-red" : "chip"} onClick={() => toggle(a)}>
                      {a}{allergens.includes(a) ? " ✓" : ""}
                    </button>
                  ))}
                </div>
              </fieldset>
              <label className="block text-xs font-medium text-[#c7cad3]">
                Delivery address
                <input className="input mt-1" value={addressLine} onChange={(e) => setAddressLine(e.target.value)} placeholder="Flat, street, landmark" />
              </label>
            </>
          )}
          <button className="btn-primary mt-2 w-full" disabled={loading} type="submit">
            {loading ? "Please wait…" : mode === "signup" ? "Create account & start chatting →" : "Log in →"}
          </button>
        </form>
        <div className="mt-4 text-center text-xs text-[#a5a9b4]">
          Or explore first: <Link className="text-[#ffb896] underline" href="/browse">Browse restaurants</Link>
        </div>
      </section>
    </div>
  );
}
