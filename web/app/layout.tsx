import type { Metadata } from "next";
import "./globals.css";
import Nav from "@/components/Nav";
import WakeBackend from "@/components/WakeBackend";

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Diet-aware food ordering with always-on safety guardrails",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen">
        <WakeBackend />
        <Nav />
        <main className="mx-auto max-w-6xl px-4 pb-24 pt-5 md:pb-8">{children}</main>
      </body>
    </html>
  );
}
