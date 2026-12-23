"use client";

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
    if (!getToken()) {
      router.push("/auth");
      return;
    }
    api<ProfileOut>("/api/profile")
      .then(setProfile)
      .catch((err) => setError(errorMessage(err)));
  }, [router]);

  const patch = async (update: ProfileUpdate) => {
    setError("");
    setStatus("");
    try {
      const next = await api<ProfileOut>("/api/profile", {
        method: "PATCH",
        body: JSON.stringify(update),
      });
      setProfile(next);
      setStatus("Saved. Guardrails updated immediately.");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  if (!profile) return <p className="text-sm text-[#43474f]">{error || "Loading profile…"}</p>;

  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold">Profile & safety preferences</h1>
      <div className="rounded-xl bg-[#ffddb3] p-3 text-sm text-[#5c1900]">
        Active guardrail: {profile.diet} · {profile.allergens.length ? profile.allergens.join(", ") : "no allergens"} · budget ₹{profile.default_budget}
      </div>
      {error && <p className="rounded-xl bg-red-50 p-2 text-sm text-red-700">{error}</p>}
      {status && <p className="rounded-xl bg-green-50 p-2 text-sm text-green-800">{status}</p>}
      <section className="card space-y-4 p-5">
        <label className="block text-sm">
          Name
          <input
            className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
            defaultValue={profile.name}
            onBlur={(e) => e.target.value !== profile.name && patch({ name: e.target.value })}
          />
        </label>
        <fieldset className="text-sm">
          <legend className="mb-2 font-medium">Dietary preference</legend>
          <div className="flex flex-wrap gap-2">
            {DIETS.map((d) => (
              <button
                key={d}
                className={profile.diet === d ? "chip bg-[#ffddb3] border-[#f97316]" : "chip"}
                onClick={() => patch({ diet: d })}
              >
                {d}
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset className="text-sm">
          <legend className="mb-2 font-medium">Allergies (strictly blocked)</legend>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((a) => {
              const active = profile.allergens.includes(a);
              return (
                <button
                  key={a}
                  className={active ? "chip bg-[#ffddb3] border-[#f97316]" : "chip"}
                  onClick={() =>
                    patch({
                      allergens: active
                        ? profile.allergens.filter((x) => x !== a)
                        : [...profile.allergens, a],
                    })
                  }
                >
                  {a}
                </button>
              );
            })}
          </div>
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">
            City
            <select
              className="mt-1 w-full rounded-xl border border-[#e3e2e7] p-2"
              value={profile.city}
              onChange={(e) => patch({ city: e.target.value })}
            >
              {CITIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <form
            className="block text-sm"
            onSubmit={(e: FormEvent<HTMLFormElement>) => {
              e.preventDefault();
              const input = e.currentTarget.elements.namedItem("budget") as HTMLInputElement;
              patch({ default_budget: Number(input.value) });
            }}
          >
            Default budget (₹)
            <div className="mt-1 flex gap-2">
              <input
                name="budget"
                type="number"
                min={1}
                defaultValue={profile.default_budget}
                className="w-full rounded-xl border border-[#e3e2e7] p-2"
              />
              <button className="btn-secondary text-xs" type="submit">Save</button>
            </div>
          </form>
        </div>
        <form
          className="block text-sm"
          onSubmit={(e: FormEvent<HTMLFormElement>) => {
            e.preventDefault();
            const input = e.currentTarget.elements.namedItem("address") as HTMLInputElement;
            patch({ address_line: input.value });
          }}
        >
          Address line (default coordinates: {profile.lat}, {profile.lng})
          <div className="mt-1 flex gap-2">
            <input
              name="address"
              defaultValue={profile.address_line}
              className="w-full rounded-xl border border-[#e3e2e7] p-2"
            />
            <button className="btn-secondary text-xs" type="submit">Save</button>
          </div>
        </form>
      </section>
    </div>
  );
}
