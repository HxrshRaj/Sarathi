import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import recording from "../data/demo-run.json";
import { parseRetrieval, STAGES, type DemoBundle } from "./demo";
import { tourSteps } from "./tour";

const data = recording as unknown as DemoBundle;
const steps = tourSteps(data);

describe("guided tour", () => {
  it("lasts three minutes", () => {
    expect(steps.reduce((sum, step) => sum + step.seconds, 0)).toBe(180);
  });

  it("visits every pipeline stage once, in order", () => {
    expect(steps.flatMap((step) => step.stage ?? [])).toEqual([...STAGES]);
  });

  it("leaves time to read each step aloud", () => {
    for (const step of steps) {
      const words = step.body.split(/\s+/).length;
      expect(words / (step.seconds / 60), step.title).toBeLessThan(150);
    }
  });

  it("admits it when the recording has no test count", () => {
    const tests = steps.find((step) => step.stage === "tests");
    expect(tests?.body).toContain("did not capture a test count");
  });

  it("quotes the size of the recorded change", () => {
    const diff = steps.find((step) => step.stage === "diff");
    expect(diff?.body).toContain(`${data.total_added} lines added and ${data.total_removed} removed`);
  });
});

it("ships the same recording as the API", () => {
  const source = resolve(__dirname, "../../../packages/evaluation/demo/recorded_run.json");
  expect(recording).toEqual(JSON.parse(readFileSync(source, "utf-8")));
});

describe("retrieval results", () => {
  const step = data.run.steps.find((s) => s.agent === "retriever");
  const found = parseRetrieval(step?.output_json);

  it("reads the chunks and queries out of the recording", () => {
    expect(found?.chunks).toHaveLength(10);
    expect(found?.chunks[0]).toMatchObject({ path: "app/pricing.py", symbol: "apply_discount", lines: "30–43" });
    expect(found?.chunks.every((c) => c.matchedBy.length > 0)).toBe(true);
    expect(found?.queries).toHaveLength(6);
    expect(found?.queries.at(-1)).toBe("pricing");
  });

  it("gives up on text it doesn't recognise", () => {
    expect(parseRetrieval({ value: "something else" })).toBeNull();
    expect(parseRetrieval(null)).toBeNull();
  });
});
