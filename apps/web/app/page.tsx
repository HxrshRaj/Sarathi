import Link from "next/link";

// Read directly: lib/api is a client module, so its exports aren't plain values here.
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

export default function Home() {
  return (
    <div className="mx-auto max-w-3xl space-y-10 py-6">
      <section className="space-y-4">
        <h1 className="text-3xl font-semibold leading-tight">
          An AI software-engineering copilot with <span className="text-accent">controlled autonomy</span>.
        </h1>
        <p className="text-muted">
          Give Sarathi a task on a GitHub repository. It plans, retrieves the relevant code, edits files,
          runs tests in a sandbox, repairs failures, checks security, reviews the result and shows you the
          diff. Only after you approve does it open a pull request.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link href="/demo" className="btn btn-primary">
            Try the demo (no login)
          </Link>
          <Link href="/demo?tour=1" className="btn">
            Take the 3-minute guided tour
          </Link>
          <a href={`${API_BASE}/api/auth/github/start`} className="btn">
            Sign in with GitHub
          </a>
        </div>
      </section>

      <section className="card space-y-3">
        <h2 className="text-sm font-semibold">Try it in 3 steps</h2>
        <ol className="list-decimal space-y-2 pl-5 text-sm">
          <li>
            Open the <Link className="text-accent hover:underline" href="/demo">demo</Link>: a real run on a
            small shop backend with a discount bug.
          </li>
          <li>Step through Plan → Retrieve → Edit → Tests → Diff → Approve to see what each agent did.</li>
          <li>Sign in with GitHub to connect your own repository, index it and give Sarathi a task.</li>
        </ol>
      </section>

      <section className="grid gap-4 text-sm md:grid-cols-3">
        <div className="card">
          <h3 className="font-semibold">Not a shell</h3>
          <p className="mt-1 text-muted">
            Agents get validated, allowlisted tools. Repository content is treated as untrusted data.
          </p>
        </div>
        <div className="card">
          <h3 className="font-semibold">Sandboxed tests</h3>
          <p className="mt-1 text-muted">
            Generated code runs only in a Docker container with no network. The free public deploy has no
            sandbox, so it never runs code: tests show as blocked.
          </p>
        </div>
        <div className="card">
          <h3 className="font-semibold">You approve</h3>
          <p className="mt-1 text-muted">Nothing is pushed until a person reviews the diff and approves it.</p>
        </div>
      </section>
    </div>
  );
}
