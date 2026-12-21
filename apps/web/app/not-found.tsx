import Link from "next/link";

export default function NotFound() {
  return (
    <div className="card mx-auto max-w-lg space-y-3 text-sm">
      <h1 className="text-base font-semibold">Page not found</h1>
      <p className="text-muted">There&apos;s nothing at this address.</p>
      <div className="flex gap-2">
        <Link className="btn btn-primary" href="/">
          Home
        </Link>
        <Link className="btn" href="/demo">
          See the demo
        </Link>
      </div>
    </div>
  );
}
