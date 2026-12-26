"use client";

import { useEffect } from "react";
import { API_BASE } from "@/lib/api";

export default function WakeBackend() {
  useEffect(() => {
    void fetch(`${API_BASE}/health`, { method: "GET", mode: "no-cors", keepalive: true }).catch(
      () => undefined
    );
  }, []);
  return null;
}
