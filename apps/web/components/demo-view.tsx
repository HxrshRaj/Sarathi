"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { clsx } from "@/lib/clsx";
import {
  parseRetrieval,
  STAGES,
  STAGE_LABEL,
  durationS,
  stepsFor,
  testsVerdict,
  type DemoBundle,
  type Stage,
  type StepRec,
} from "@/lib/demo";
import { DiffView } from "@/components/diff-view";
import { Empty, StatusBadge } from "@/components/ui";
import { GuidedTour } from "@/components/guided-tour";

function Json({ value }: { value: unknown }) {
  return (
    <pre className="max-h-80 overflow-auto rounded-md bg-bg p-3 font-mono text-xs leading-5 text-muted">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

function List({ title, items }: { title: string; items: unknown }) {
  if (!Array.isArray(items) || !items.length) return null;
  return (
    <div>
      <div className="label">{title}</div>
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {items.map((it, i) => (
          <li key={i}>
            {typeof it === "string" ? it : (it as { step?: string }).step ?? JSON.stringify(it)}
            {typeof it === "object" && it && "rationale" in it ? (
              <span className="text-muted"> — {String((it as { rationale: string }).rationale)}</span>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function StepCard({ step, children }: { step: StepRec; children?: React.ReactNode }) {
  const secs = durationS(step.started_at, step.finished_at);
  return (
    <div className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-mono text-sm">
          {step.seq}. {step.agent}
        </span>
        <span className="text-xs text-muted">
          <StatusBadge status={step.status} /> {secs != null && `· ${secs}s`}
        </span>
      </div>
      {step.error && <p className="text-sm text-bad">{step.error}</p>}
      {children}
      {step.tool_calls.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs text-muted">
            {step.tool_calls.length} tool call{step.tool_calls.length > 1 ? "s" : ""}
          </summary>
          <ul className="mt-2 space-y-1 text-xs">
            {step.tool_calls.map((t) => (
              <li key={t.seq} className="flex flex-wrap gap-2">
                <span className={t.ok ? "text-ok" : "text-bad"}>{t.ok ? "✓" : "✗"}</span>
                <span className="font-mono">{t.tool}</span>
                <span className="break-all text-muted">{JSON.stringify(t.args_json).slice(0, 160)}</span>
                {t.error && <span className="text-bad">{t.error}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function PlanStage({ steps }: { steps: StepRec[] }) {
  if (!steps.length) return <Empty>No planning steps were recorded.</Empty>;
  return (
    <div className="space-y-3">
      {steps.map((s) => {
        const out = s.output_json ?? {};
        return (
          <StepCard key={s.seq} step={s}>
            {s.agent === "planner" ? (
              <div className="space-y-3">
                {typeof out.objective === "string" && <p className="text-sm">{out.objective}</p>}
                <List title="Implementation plan" items={out.implementation_plan} />
                <List title="Files to modify" items={out.files_to_modify} />
                <List title="Tests required" items={out.tests_required} />
                <List title="Risks" items={out.risks} />
              </div>
            ) : (
              <details>
                <summary className="cursor-pointer text-xs text-muted">Repository analysis</summary>
                <Json value={out} />
              </details>
            )}
          </StepCard>
        );
      })}
    </div>
  );
}

function RetrieveStage({ steps }: { steps: StepRec[] }) {
  if (!steps.length) return <Empty>No retrieval step was recorded.</Empty>;
  return (
    <div className="space-y-3">
      {steps.map((s) => {
        const found = parseRetrieval(s.output_json);
        return (
          <StepCard key={s.seq} step={s}>
            {found ? (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-muted">
                      <tr>
                        <th className="py-1 pr-3">Code found</th>
                        <th className="py-1 pr-3">Lines</th>
                        <th className="py-1 pr-3">Score</th>
                        <th className="py-1">Matched by</th>
                      </tr>
                    </thead>
                    <tbody>
                      {found.chunks.map((c) => (
                        <tr key={`${c.path}:${c.lines}`} className="border-t border-border align-top">
                          <td className="py-1 pr-3 font-mono break-all">
                            {c.path}
                            {c.symbol && <span className="block text-muted">{c.symbol}</span>}
                          </td>
                          <td className="whitespace-nowrap py-1 pr-3">{c.lines}</td>
                          <td className="py-1 pr-3">{c.score?.toFixed(4)}</td>
                          <td className="py-1">{c.matchedBy.join(", ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <List title="What it searched for" items={found.queries} />
              </>
            ) : (
              <Json value={s.output_json ?? {}} />
            )}
          </StepCard>
        );
      })}
    </div>
  );
}

function EditStage({ steps }: { steps: StepRec[] }) {
  if (!steps.length) return <Empty>No editing step was recorded.</Empty>;
  return (
    <div className="space-y-3">
      {steps.map((s) => {
        const out = (s.output_json ?? {}) as Record<string, unknown>;
        return (
          <StepCard key={s.seq} step={s}>
            {typeof out.summary === "string" && <p className="text-sm">{out.summary}</p>}
            <List title="Files touched" items={out.files_touched} />
          </StepCard>
        );
      })}
    </div>
  );
}

function TestsStage({ bundle }: { bundle: DemoBundle }) {
  const runs = bundle.run.test_runs;
  const sandboxed = bundle.recorded_with.sandbox === "docker";
  return (
    <div className="space-y-3">
      <p className="text-sm">
        {testsVerdict(runs)}{" "}
        <span className="text-muted">
          {sandboxed
            ? "These tests ran in a locked-down Docker sandbox (no network, non-root) when the run was recorded."
            : "The sandbox was not available when this run was recorded, so no tests ran."}
        </span>
      </p>
      {runs.map((r, i) => (
        <div key={i} className="card space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="font-mono">
              {r.phase} · {r.command}
            </span>
            <span className={r.exit_code === 0 ? "text-ok" : "text-bad"}>
              {r.passed} passed · {r.failed} failed · {r.errors} errors · exit {r.exit_code}
            </span>
          </div>
          {(r.stdout || r.stderr) && (
            <details>
              <summary className="cursor-pointer text-xs text-muted">Output</summary>
              <pre className="mt-2 max-h-80 overflow-auto rounded-md bg-bg p-3 font-mono text-xs">
                {r.stdout}
                {r.stderr}
              </pre>
            </details>
          )}
        </div>
      ))}
      {stepsFor(bundle.run.steps, "tests").map((s) => (
        <StepCard key={s.seq} step={s} />
      ))}
    </div>
  );
}

function ApproveStage({ bundle }: { bundle: DemoBundle }) {
  const [clicked, setClicked] = useState<null | string>(null);
  const review = bundle.run.review;
  return (
    <div className="space-y-3">
      {review ? (
        <div className="card space-y-2">
          <div className="grid grid-cols-3 gap-2 text-sm md:grid-cols-6">
            {(
              ["overall_score", "correctness", "security", "maintainability", "testing", "performance"] as const
            ).map((k) => (
              <div key={k}>
                <div className="text-[11px] uppercase text-muted">{k.replace("_", " ")}</div>
                <div className="text-lg font-semibold">{review[k]}</div>
              </div>
            ))}
          </div>
          <div className="text-xs">
            production ready:{" "}
            <span className={review.production_ready ? "text-ok" : "text-bad"}>
              {String(review.production_ready)}
            </span>
            {review.escalated_to_human && (
              <span className="ml-2 text-warn">escalated to a human: {review.escalation_reason}</span>
            )}
          </div>
          <List title="Blocking issues" items={review.blocking_issues} />
          <List title="Warnings" items={review.warnings} />
        </div>
      ) : (
        <Empty>The run did not reach review.</Empty>
      )}
      {bundle.run.security_findings.length > 0 && (
        <div className="card">
          <div className="label">Security findings</div>
          <ul className="space-y-1 text-xs">
            {bundle.run.security_findings.map((f, i) => (
              <li key={i}>
                <span className="font-mono">{f.severity}</span> · {f.source} · {f.path ?? ""} {f.message}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="card space-y-3">
        <p className="text-sm">
          Sarathi never pushes on its own. A person reviews the diff and approves it; only then does it
          open a pull request.
        </p>
        <div className="flex flex-wrap gap-2">
          <button className="btn" onClick={() => setClicked("Approved (no PR)")}>
            Approve (no PR)
          </button>
          <button className="btn btn-primary" onClick={() => setClicked("Approve & open PR")}>
            Approve &amp; open PR
          </button>
        </div>
        {clicked && (
          <p className="text-sm text-warn" role="status">
            {clicked}: this is the demo, so nothing was pushed and no pull request was opened. Sign in with
            GitHub to run Sarathi on your own repository.
          </p>
        )}
      </div>
    </div>
  );
}

export function DemoView({ data }: { data: DemoBundle }) {
  const [stage, setStage] = useState<Stage>("plan");
  const [touring, setTouring] = useState(false);
  const endTour = useCallback(() => setTouring(false), []);

  // A presenter can bookmark /demo?tour=1 to open straight into the tour.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("tour")) setTouring(true);
  }, []);

  const recorded = new Date(data.recorded_at);
  const run = data.run;
  return (
    <div className={clsx("space-y-6", touring && "pb-80 sm:pb-64")}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">New here? Take the guided tour: seven steps, about three minutes.</p>
        <button className="btn btn-primary" onClick={() => setTouring(true)} disabled={touring}>
          ▶ Start the guided tour
        </button>
      </div>
      {touring && <GuidedTour data={data} onStage={setStage} onClose={endTour} />}

      <div
        data-tour="recorded"
        className="rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm text-warn"
        role="note"
      >
        <strong>Recorded run, replayed.</strong> This is a real run of Sarathi&apos;s pipeline, recorded on{" "}
        {recorded.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })} with{" "}
        <span className="font-mono">
          {data.recorded_with.llm_provider}/{data.recorded_with.model}
        </span>
        {data.recorded_with.max_iterations ? ` (max_iterations ${data.recorded_with.max_iterations})` : ""}. Nothing
        runs live here: the public deploy has no code sandbox.
      </div>

      <div data-tour="task">
        <h1 className="text-lg font-semibold">{data.task.title}</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">{data.task.description}</p>
        <div className="mt-2 flex flex-wrap gap-x-2 text-xs text-muted">
          <span className="font-mono">{data.task.repository}</span>· {data.task.autonomy} ·{" "}
          <StatusBadge status={run.status} />· {run.total_input_tokens.toLocaleString("en-US")} in /{" "}
          {run.total_output_tokens.toLocaleString("en-US")} out tokens
          {durationS(run.started_at, run.finished_at) != null && <>· {durationS(run.started_at, run.finished_at)}s</>}
        </div>
        <details className="mt-3">
          <summary className="cursor-pointer text-xs text-muted">The demo repository before the run</summary>
          <div className="mt-2 space-y-2">
            {Object.entries(data.repo_files).map(([path, content]) => (
              <details key={path} className="rounded-md border border-border">
                <summary className="cursor-pointer px-3 py-1 font-mono text-xs">{path}</summary>
                <pre className="overflow-x-auto bg-bg p-3 font-mono text-xs">{content}</pre>
              </details>
            ))}
          </div>
        </details>
      </div>

      <nav aria-label="Pipeline stages" className="flex flex-wrap gap-2">
        {STAGES.map((s, i) => (
          <button
            key={s}
            onClick={() => setStage(s)}
            aria-current={stage === s ? "step" : undefined}
            className={clsx("btn", stage === s && "btn-primary")}
          >
            <span className="text-muted">{i + 1}</span> {STAGE_LABEL[s]}
          </button>
        ))}
      </nav>

      <section data-tour="stage">
        {stage === "plan" && <PlanStage steps={stepsFor(run.steps, "plan")} />}
        {stage === "retrieve" && <RetrieveStage steps={stepsFor(run.steps, "retrieve")} />}
        {stage === "edit" && <EditStage steps={stepsFor(run.steps, "edit")} />}
        {stage === "tests" && <TestsStage bundle={data} />}
        {stage === "diff" && (
          <div className="space-y-2">
            <p className="text-sm text-muted">
              +{data.total_added} / -{data.total_removed} across {data.files.length} file
              {data.files.length === 1 ? "" : "s"}
            </p>
            <DiffView files={data.files} />
          </div>
        )}
        {stage === "approve" && <ApproveStage bundle={data} />}
      </section>

      {data.grade && (
        <section className="card space-y-1 text-sm">
          <h2 className="text-sm font-semibold text-muted">Evaluation harness verdict</h2>
          <p>
            {data.grade.passed ? (
              <span className="text-ok">Passed</span>
            ) : (
              <span className="text-bad">Did not pass</span>
            )}{" "}
            the <span className="font-mono">{data.benchmark_id}</span> benchmark: build{" "}
            {data.grade.build_ok ? "ok" : "failed"}, hidden tests {data.grade.tests_ok ? "pass" : "fail"},
            security {data.grade.security_ok ? "clean" : "flagged"}, {data.grade.repair_iterations} repair
            iteration{data.grade.repair_iterations === 1 ? "" : "s"}
            {data.grade.judge_score != null && <>, judge score {data.grade.judge_score}/100 (advisory)</>}.
          </p>
          <p className="text-xs text-muted">
            The hidden tests were not shown to the agent. Grading is deterministic, except the advisory LLM
            judge.
          </p>
        </section>
      )}

      <p className="text-sm text-muted">
        Want it on your own code?{" "}
        <Link className="text-accent hover:underline" href="/dashboard">
          Sign in with GitHub
        </Link>{" "}
        (tests are reported as blocked on the free deploy, which has no sandbox).
      </p>
    </div>
  );
}
