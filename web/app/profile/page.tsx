"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { api, errorMessage, getToken } from "@/lib/api";
import type { Diet, ProfileOut, ProfileUpdate } from "@/lib/types";

const DIETS: Diet[] = ["veg", "jain", "eggetarian", "nonveg"];
const ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<ProfileOut | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (!getToken()) { router.push("/"); return; }
    api<ProfileOut>("/api/profile").then(setProfile).catch((err) => setError(errorMessage(err)));
  }, [router]);

  const patch = async (update: ProfileUpdate) => {
    setError("");
    setStatus("");
    try {
      setProfile(await api<ProfileOut>("/api/profile", { method: "PATCH", body: JSON.stringify(update) }));
      setStatus("Saved. Guardrails updated immediately.");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  if (!profile) return <p className="text-sm text-[#a5a9b4]">{error || "Loading profile…"}</p>;

  return (
    <div className="max-w-2xl space-y-5 py-4">
      <div>
        <h1 className="text-3xl font-extrabold">Profile & safety preferences</h1>
        <p className="mt-1 text-sm text-[#a5a9b4]">Changes apply immediately to Genie Chat and every menu in the backend.</p>
      </div>
      <div className="card-soft flex items-center gap-3 border-[#3ba776] bg-[#14241d] p-4">
        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#d7f7e4] text-xl">🛡</span>
        <div>
          <p className="text-sm font-bold text-[#d7f7e4]">Active Genie Guardrail: {profile.diet} · {profile.allergens.length ? profile.allergens.join(", ") : "no allergens"}</p>
          <p className="text-xs text-[#a5c9b4]">Every dish is screened before it reaches your cart · Budget ₹{profile.default_budget}</p>
        </div>
      </div>
      {error && <p className="badge-block text-sm">{error}</p>}
      {status && <p className="chip chip-mint text-xs">{status}</p>}
      <section className="card space-y-5 p-6">
        <label className="block text-xs font-semibold text-[#c7cad3]">
          Name
          <input className="input mt-1" defaultValue={profile.name}
            onBlur={(e) => e.target.value !== profile.name && patch({ name: e.target.value })} />
        </label>
        <fieldset>
          <legend className="mb-2 text-xs font-semibold text-[#c7cad3]">Dietary preference</legend>
          <div className="flex flex-wrap gap-2">
            {DIETS.map((d) => (
              <button key={d} className={profile.diet === d ? "chip chip-blue" : "chip"} onClick={() => patch({ diet: d })}>{d}</button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-2 text-xs font-semibold text-[#c7cad3]">Allergies (strictly blocked)</legend>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((a) => {
              const active = profile.allergens.includes(a);
              return (
                <button key={a} className={active ? "chip chip-red" : "chip"}
                  onClick={() => patch({ allergens: active ? profile.allergens.filter((x) => x !== a) : [...profile.allergens, a] })}>
                  {a}{active ? " ✓" : ""}
                </button>
              );
            })}
          </div>
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-xs font-semibold text-[#c7cad3]">
            City
            <select className="input mt-1" value={profile.city} onChange={(e) => patch({ city: e.target.value })}>
              {CITIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <form className="block text-xs font-semibold text-[#c7cad3]"
            onSubmit={(e: FormEvent<HTMLFormElement>) => {
              e.preventDefault();
              const input = e.currentTarget.elements.namedItem("budget") as HTMLInputElement;
              patch({ default_budget: Number(input.value) });
            }}>
            Default budget (₹)
            <div className="mt-1 flex gap-2">
              <input name="budget" type="number" min={1} defaultValue={profile.default_budget} className="input" />
              <button className="btn-secondary text-xs" type="submit">Save</button>
            </div>
          </form>
        </div>
        <form className="block text-xs font-semibold text-[#c7cad3]"
          onSubmit={(e: FormEvent<HTMLFormElement>) => {
            e.preventDefault();
            const input = e.currentTarget.elements.namedItem("address") as HTMLInputElement;
            patch({ address_line: input.value });
          }}>
          Delivery address <span className="font-normal text-[#a5a9b4]">(default coordinates {profile.lat}, {profile.lng})</span>
          <div className="mt-1 flex gap-2">
            <input name="address" defaultValue={profile.address_line} className="input" />
            <button className="btn-secondary text-xs" type="submit">Save</button>
          </div>
        </form>
        <Link href="/browse" className="btn-primary inline-block text-sm">Browse safe kitchens →</Link>
      </section>
    </div>
  );
}
