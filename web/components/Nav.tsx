"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { clearToken, getToken } from "@/lib/api";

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

  useEffect(() => {
    setLoggedIn(Boolean(getToken()));
  }, [pathname]);

  const logout = () => {
    clearToken();
    setLoggedIn(false);
    router.push("/auth");
  };

  return (
    <header className="border-b border-[#e3e2e7] bg-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <Link href="/chat" className="flex items-center gap-2 font-bold text-lg">
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[#f97316] text-white">
            ✦
          </span>
          Twiggy Genie
        </Link>
        <nav className="hidden gap-1 md:flex">
          {items.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`rounded-xl px-4 py-2 text-sm font-medium ${
                pathname.startsWith(item.href)
                  ? "bg-[#ffddb3] text-[#5c1900]"
                  : "text-[#43474f] hover:bg-[#faf9fe]"
              }`}
            >
              {item.label}
            </Link>
          ))}
          {loggedIn ? (
            <button onClick={logout} className="rounded-xl px-4 py-2 text-sm text-[#43474f] hover:bg-[#faf9fe]">
              Log out
            </button>
          ) : (
            <Link href="/auth" className="btn-primary text-sm">
              Log in
            </Link>
          )}
        </nav>
        <span className="chip md:hidden">Veg · Safe</span>
      </div>
      <nav className="fixed bottom-0 left-0 right-0 z-20 flex justify-around border-t border-[#e3e2e7] bg-white py-2 md:hidden">
        {items.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className={`rounded-xl px-3 py-1 text-xs font-medium ${
              pathname.startsWith(item.href) ? "bg-[#ffddb3] text-[#5c1900]" : "text-[#43474f]"
            }`}
          >
            {item.label}
          </Link>
        ))}
        {!loggedIn && (
          <Link href="/auth" className="rounded-xl px-3 py-1 text-xs font-medium text-[#f97316]">
            Login
          </Link>
        )}
      </nav>
    </header>
  );
}
