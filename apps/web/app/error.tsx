"use client";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="card mx-auto max-w-lg space-y-3 text-sm" role="alert">
      <h1 className="text-base font-semibold">Something went wrong</h1>
      <p className="text-muted">
        {error.message || "The page failed to load."} If the API server was asleep, it may just need a
        minute to wake up.
      </p>
      {error.digest && <p className="font-mono text-xs text-muted">ref {error.digest}</p>}
      <button className="btn btn-primary" onClick={reset}>
        Try again
      </button>
    </div>
  );
}
