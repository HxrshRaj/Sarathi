"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { API_BASE } from "@/lib/api";

/** Loading state that explains the free tier's cold start once it takes more than a moment. */
export function WakeNotice({ label = "Loading" }: { label?: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 3000);
    return () => clearTimeout(t);
  }, []);
  return (
    <div className="card text-sm text-muted" role="status" aria-live="polite">
      {label}…
      {slow && (
        <p className="mt-2">
          The free API server sleeps when nobody has used it for 15 minutes. Waking it takes up to a
          minute; this page will continue on its own.
        </p>
      )}
    </div>
  );
}

/** Thin banner shown while the API doesn't answer /api/health. */
export function WakeBanner() {
  const onDemo = usePathname() === "/demo"; // the demo is built into the site and needs no API
  const [state, setState] = useState<"checking" | "slow" | "up" | "down">("checking");
  useEffect(() => {
    let cancelled = false;
    const slowTimer = setTimeout(() => !cancelled && setState((s) => (s === "checking" ? "slow" : s)), 2500);
    const started = Date.now();
    const ping = async () => {
      while (!cancelled && Date.now() - started < 120_000) {
        try {
          const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
          if (res.ok) {
            if (!cancelled) setState("up");
            return;
          }
        } catch {
          // still waking (Render returns errors while the instance starts)
        }
        await new Promise((r) => setTimeout(r, 4000));
      }
      if (!cancelled) setState("down");
    };
    void ping();
    return () => {
      cancelled = true;
      clearTimeout(slowTimer);
    };
  }, []);
  if (state === "checking" || state === "up") return null;
  return (
    <div
      role="status"
      aria-live="polite"
      className={
        state === "down"
          ? "border-b border-bad/40 bg-bad/10 px-6 py-2 text-xs text-bad"
          : "border-b border-warn/40 bg-warn/10 px-6 py-2 text-xs text-warn"
      }
    >
      {onDemo ? "This demo is ready to use. Only sign-in is affected: " : ""}
      {state === "down"
        ? "The API isn't answering. It may be over its free-tier limits; try again later."
        : "Waking the free API server (it sleeps after 15 idle minutes). This takes up to a minute…"}
    </div>
  );
}
