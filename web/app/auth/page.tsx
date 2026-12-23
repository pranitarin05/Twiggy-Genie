"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { api, errorMessage, setToken } from "@/lib/api";
import type { AuthResponse, Diet } from "@/lib/types";

const DIETS: Diet[] = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function AuthPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"signup" | "login">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [diet, setDiet] = useState<Diet>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState(1000);
  const [addressLine, setAddressLine] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const toggleAllergen = (a: string) =>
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

  const testToken = async () => {
    setError("");
    setLoading(true);
    try {
      const res = await api<{ token: string }>("/api/eval/token", {
        method: "POST",
        body: JSON.stringify({ diet, allergens, city, budget }),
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
    <div className="grid gap-6 md:grid-cols-2">
      <section className="card p-6">
        <div className="mb-4 flex gap-2">
          <button
            className={mode === "signup" ? "btn-primary" : "btn-secondary"}
            onClick={() => setMode("signup")}
          >
            Sign up
          </button>
          <button
            className={mode === "login" ? "btn-primary" : "btn-secondary"}
            onClick={() => setMode("login")}
          >
            Log in
          </button>
        </div>
        {error && <p className="mb-3 rounded-xl bg-red-50 p-2 text-sm text-red-700">{error}</p>}
        <form onSubmit={submit} className="space-y-3">
          <label className="block text-sm">
            Email
            <input
              className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="block text-sm">
            Password (8+ characters)
            <input
              className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
              type="password"
              required
              minLength={mode === "signup" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {mode === "signup" && (
            <>
              <label className="block text-sm">
                Full name
                <input
                  className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <fieldset className="text-sm">
                <legend className="mb-1 font-medium">Dietary preference</legend>
                <div className="flex flex-wrap gap-2">
                  {DIETS.map((d) => (
                    <button
                      type="button"
                      key={d}
                      className={diet === d ? "chip bg-[#ffddb3] border-[#f97316]" : "chip"}
                      onClick={() => setDiet(d)}
                    >
                      {d}
                    </button>
                  ))}
                </div>
              </fieldset>
              <fieldset className="text-sm">
                <legend className="mb-1 font-medium">Allergies (strictly blocked)</legend>
                <div className="flex flex-wrap gap-2">
                  {ALLERGENS.map((a) => (
                    <button
                      type="button"
                      key={a}
                      className={allergens.includes(a) ? "chip bg-[#ffddb3] border-[#f97316]" : "chip"}
                      onClick={() => toggleAllergen(a)}
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </fieldset>
              <div className="grid grid-cols-2 gap-3">
                <label className="block text-sm">
                  City
                  <select
                    className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                  >
                    {CITIES.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm">
                  Default budget (₹)
                  <input
                    className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
                    type="number"
                    min={1}
                    value={budget}
                    onChange={(e) => setBudget(Number(e.target.value))}
                  />
                </label>
              </div>
              <label className="block text-sm">
                Address line
                <input
                  className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
                  value={addressLine}
                  onChange={(e) => setAddressLine(e.target.value)}
                />
              </label>
            </>
          )}
          <button className="btn-primary w-full" disabled={loading} type="submit">
            {loading ? "Please wait…" : mode === "signup" ? "Create account" : "Log in"}
          </button>
        </form>
        <button className="btn-secondary mt-3 w-full text-sm" disabled={loading} onClick={testToken}>
          Use a fresh test token (for demos)
        </button>
      </section>
      <section className="card p-6">
        <p className="chip mb-3">Always-on safety guardrails · {diet} · {allergens.length} allergens blocked</p>
        <h1 className="text-2xl font-bold">Diet-aware food ordering for India</h1>
        <p className="mt-2 text-sm text-[#43474f]">
          Order by chatting with Genie or browse the menu. Every dish is screened against your diet,
          allergens and budget in the backend — never by a prompt alone.
        </p>
        <div className="mt-4 space-y-2 text-sm">
          <div className="rounded-xl bg-[#faf9fe] p-3">Verified user · Passwords hashed with PBKDF2</div>
          <div className="rounded-xl bg-[#faf9fe] p-3">Preview before order · Nothing is ordered until you say yes</div>
          <div className="rounded-xl bg-[#faf9fe] p-3">6 cities · Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune</div>
        </div>
      </section>
    </div>
  );
}
