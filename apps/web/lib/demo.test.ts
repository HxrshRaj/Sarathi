import { describe, expect, it } from "vitest";

import { durationS, stageOf, stepsFor, testsVerdict, type StepRec, type TestRunRec } from "./demo";

const step = (seq: number, agent: string): StepRec => ({
  seq,
  agent,
  status: "succeeded",
  started_at: null,
  finished_at: null,
  input_json: {},
  output_json: null,
  error: null,
  prompt_version: null,
  tool_calls: [],
});

const run = (phase: string, exit_code: number, passed: number, failed: number): TestRunRec => ({
  phase,
  command: "pytest -q",
  framework: "pytest",
  exit_code,
  passed,
  failed,
  errors: 0,
  duration_ms: 10,
  stdout: "",
  stderr: "",
});

describe("demo stages", () => {
  it("maps every pipeline agent to a stage", () => {
    expect(stageOf("planner")).toBe("plan");
    expect(stageOf("retriever")).toBe("retrieve");
    expect(stageOf("coder")).toBe("edit");
    expect(stageOf("debugger")).toBe("tests");
    expect(stageOf("reviewer")).toBe("approve");
  });

  it("orders a stage's steps by sequence", () => {
    const steps = [step(5, "debugger"), step(4, "tester"), step(1, "planner")];
    expect(stepsFor(steps, "tests").map((s) => s.seq)).toEqual([4, 5]);
  });

  it("summarises recorded test runs, counting repairs", () => {
    expect(testsVerdict([])).toMatch(/No test runs/);
    expect(testsVerdict([run("initial", 1, 3, 1), run("repair_1", 0, 4, 0)])).toBe(
      "Final run: 4 passed, 0 failed after 1 repair attempt.",
    );
    expect(testsVerdict([run("initial", 1, 3, 1)])).toMatch(/^Final run failed/);
  });

  it("computes durations defensively", () => {
    expect(durationS("2026-01-01T00:00:00Z", "2026-01-01T00:00:02.5Z")).toBe(2.5);
    expect(durationS(null, "2026-01-01T00:00:00Z")).toBeNull();
  });
});
