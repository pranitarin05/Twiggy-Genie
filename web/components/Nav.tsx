"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, clearToken, getToken } from "@/lib/api";
import type { ProfileOut } from "@/lib/types";

const items = [
  { href: "/chat", label: "Chat" },
  { href: "/browse", label: "Browse" },
  { href: "/orders", label: "Orders" },
  { href: "/profile", label: "Profile" },
];

export default function Nav() {
  const pathname = usePathname();
  const router = useRouter();
  const [loggedIn, setLoggedIn] = useState(false);
  const [profile, setProfile] = useState<ProfileOut | null>(null);

  useEffect(() => {
    const hasToken = Boolean(getToken());
    setLoggedIn(hasToken);
    if (hasToken) {
      api<ProfileOut>("/api/profile").then(setProfile).catch(() => setProfile(null));
    } else {
      setProfile(null);
    }
  }, [pathname]);

  const logout = () => {
    clearToken();
    setLoggedIn(false);
    setProfile(null);
    router.push("/");
  };

  const guardrail = profile
    ? `${profile.diet} · ${profile.allergens.length ? `No ${profile.allergens.join(", ")}` : "No allergens"}`
    : "Veg · No Peanuts";

  return (
    <header className="sticky top-0 z-30 border-b border-[#2e323c] bg-[#121317]/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
        <Link href="/" className="flex items-center gap-2.5 font-bold text-lg">
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-[#c25a12] text-xl text-white shadow">
            ✦
          </span>
          <span>Twiggy Genie</span>
        </Link>
        <nav className="hidden items-center gap-1 md:flex">
          {items.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                pathname.startsWith(item.href)
                  ? "bg-[#c7ddfa] text-[#1e3a8a]"
                  : "text-[#c7cad3] hover:bg-[#22252c]"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <span className="chip chip-mint hidden sm:inline-flex">◉ {guardrail}</span>
          <span className="chip">⌖ {profile?.city ?? "Bengaluru"}</span>
          {loggedIn ? (
            <button onClick={logout} className="hidden text-xs text-[#a5a9b4] hover:text-white md:inline">
              Log out
            </button>
          ) : (
            <Link href="/auth" className="btn-blue hidden text-xs md:inline">Log in</Link>
          )}
        </div>
      </div>
      <nav className="fixed bottom-0 left-0 right-0 z-30 flex justify-around border-t border-[#2e323c] bg-[#181a1f] py-2 md:hidden">
        <Link href="/" className={`text-xs font-semibold ${pathname === "/" ? "text-[#ffb896]" : "text-[#a5a9b4]"}`}>Home</Link>
        {items.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={`text-xs font-semibold ${pathname.startsWith(item.href) ? "text-[#ffb896]" : "text-[#a5a9b4]"}`}
          >
            {item.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
