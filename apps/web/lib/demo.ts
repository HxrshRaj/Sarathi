// The public demo replays one real, recorded agent run (see apps/api/app/schemas/demo.py).
import type { FileChange } from "./types";

export interface ToolCallRec {
  seq: number;
  tool: string;
  args_json: Record<string, unknown>;
  result_json: Record<string, unknown> | null;
  ok: boolean;
  error: string | null;
  duration_ms: number;
}

export interface StepRec {
  seq: number;
  agent: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown> | null;
  error: string | null;
  prompt_version: string | null;
  tool_calls: ToolCallRec[];
}

export interface TestRunRec {
  phase: string;
  command: string;
  framework: string | null;
  exit_code: number;
  passed: number;
  failed: number;
  errors: number;
  duration_ms: number;
  stdout: string;
  stderr: string;
}

export interface ReviewRec {
  overall_score: number;
  correctness: number;
  security: number;
  maintainability: number;
  testing: number;
  performance: number;
  blocking_issues: string[];
  warnings: string[];
  suggestions: string[];
  production_ready: boolean;
  escalated_to_human: boolean;
  escalation_reason: string | null;
}

export interface DemoBundle {
  source: "recorded";
  recorded_at: string;
  recorded_with: {
    llm_provider: string;
    model: string;
    embedding_provider: string;
    sandbox: string;
    sarathi_version: string;
    git_commit?: string | null;
    max_iterations?: number | null;
  };
  benchmark_id: string;
  task: { title: string; description: string; branch: string; autonomy: string; repository: string };
  repo_files: Record<string, string>;
  run: {
    status: string;
    model: string;
    summary: string | null;
    confidence: string | null;
    error_message: string | null;
    total_input_tokens: number;
    total_output_tokens: number;
    total_cost_usd: number;
    started_at: string | null;
    finished_at: string | null;
    steps: StepRec[];
    test_runs: TestRunRec[];
    security_findings: { severity: string; message: string; path: string | null; source: string }[];
    review: ReviewRec | null;
    model_usage: { purpose: string; input_tokens: number; output_tokens: number; latency_ms: number }[];
  };
  files: FileChange[];
  total_added: number;
  total_removed: number;
  grade: {
    passed: boolean;
    build_ok: boolean;
    lint_ok: boolean;
    tests_ok: boolean;
    security_ok: boolean;
    regression: boolean;
    repair_iterations: number;
    judge_score: number | null;
    detail: Record<string, unknown>;
  } | null;
}

export const STAGES = ["plan", "retrieve", "edit", "tests", "diff", "approve"] as const;
export type Stage = (typeof STAGES)[number];

export const STAGE_LABEL: Record<Stage, string> = {
  plan: "Plan",
  retrieve: "Retrieve",
  edit: "Edit",
  tests: "Tests",
  diff: "Diff",
  approve: "Approve",
};

const AGENT_STAGE: Record<string, Stage> = {
  repo_analyzer: "plan",
  planner: "plan",
  retriever: "retrieve",
  coder: "edit",
  tester: "tests",
  debugger: "tests",
  security: "approve",
  reviewer: "approve",
};

/** Which demo stage an agent's step belongs to. */
export function stageOf(agent: string): Stage {
  return AGENT_STAGE[agent] ?? "edit";
}

export function stepsFor(steps: StepRec[], stage: Stage): StepRec[] {
  return steps.filter((s) => stageOf(s.agent) === stage).sort((a, b) => a.seq - b.seq);
}

/** Seconds between two ISO timestamps, or null. */
export function durationS(start: string | null, end: string | null): number | null {
  if (!start || !end) return null;
  const ms = Date.parse(end) - Date.parse(start);
  return Number.isFinite(ms) && ms >= 0 ? Math.round(ms / 100) / 10 : null;
}

/** A one-line verdict for the test stage, from the recorded test runs. */
export function testsVerdict(runs: TestRunRec[]): string {
  if (!runs.length) return "No test runs were recorded.";
  const last = runs[runs.length - 1];
  const repairs = runs.filter((r) => r.phase.startsWith("repair_")).length;
  const tail = repairs ? ` after ${repairs} repair attempt${repairs > 1 ? "s" : ""}` : "";
  if (last.exit_code === 0) return `Final run: ${last.passed} passed, ${last.failed} failed${tail}.`;
  return `Final run failed: ${last.passed} passed, ${last.failed} failed, ${last.errors} errors${tail}.`;
}
