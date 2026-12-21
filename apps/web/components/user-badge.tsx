"use client";

import { useQueryClient } from "@tanstack/react-query";

import { API_BASE, ApiError, api, useMe } from "@/lib/api";

export function UserBadge() {
  const qc = useQueryClient();
  const { data: me, error, isError } = useMe();
  if (isError) {
    if (!(error instanceof ApiError)) {
      // Network error: most often the free API server waking up (see WakeBanner).
      return <span className="text-xs text-muted">API unavailable</span>;
    }
    return (
      <a className="btn" href={`${API_BASE}/api/auth/github/start`}>
        Sign in with GitHub
      </a>
    );
  }
  if (!me) return <span className="text-xs text-muted">…</span>;
  return (
    <div className="flex items-center gap-2 text-sm">
      {me.auth_mode === "dev" && (
        <span className="rounded bg-warn/15 px-1.5 py-0.5 text-xs text-warn">dev auth</span>
      )}
      <span className="text-muted">{me.login}</span>
      {me.auth_mode === "github" && (
        <button
          className="text-xs text-muted hover:text-white"
          onClick={async () => {
            // A plain form can't send the X-CSRF-Token header the API requires.
            await api.logout().catch(() => undefined);
            qc.clear();
            window.location.href = "/";
          }}
        >
          logout
        </button>
      )}
    </div>
  );
}
