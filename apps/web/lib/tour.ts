// The guided tour of the recorded demo: about three minutes, for showing Sarathi to a client.
// docs/demo-script.md is the presenter's version of the same steps.
import type { DemoBundle, Stage } from "./demo";
import { durationS } from "./demo";

export interface TourStep {
  /** Which part of the page to highlight (its data-tour attribute). */
  target: "recorded" | "task" | "stage";
  /** The pipeline stage to open, if this step is about one. */
  stage?: Stage;
  title: string;
  /** Plain language: the audience may not write code. */
  body: string;
  seconds: number;
}

/** Every figure comes from the recording, so the tour can't drift from what is on screen. */
export function tourSteps(data: DemoBundle): TourStep[] {
  const { run, files } = data;
  const took = durationS(run.started_at, run.finished_at);
  const tests = run.test_runs[run.test_runs.length - 1];
  const counted = tests && tests.passed + tests.failed > 0;
  return [
    {
      target: "task",
      title: "The job: a real bug",
      body:
        "A small shop has a bug: a 20% discount on a $10 order gives a total of minus $10. We asked Sarathi " +
        `to find it, fix it and add a test. This is a recording of a real run${took ? ` that took ${Math.round(took)} seconds` : ""}.`,
      seconds: 25,
    },
    {
      target: "stage",
      stage: "plan",
      title: "Two agents plan first",
      body:
        "The repository analyzer works out how the project is built and tested. The planner then writes down the " +
        "goal, the steps, the files it expects to change and the risks, before any code is touched.",
      seconds: 25,
    },
    {
      target: "stage",
      stage: "retrieve",
      title: "The retriever finds the right code",
      body:
        "Instead of reading everything, this agent writes its own search queries and picks the most relevant " +
        "pieces of code. The table shows what it found, and why each piece matched.",
      seconds: 25,
    },
    {
      target: "stage",
      stage: "edit",
      title: "The coder makes the change",
      body:
        "The coder can only use a short list of approved tools, such as reading and editing files. Open the " +
        "tool calls to see every action it took. It has no free access to the computer.",
      seconds: 25,
    },
    {
      target: "stage",
      stage: "tests",
      title: "Tests run in a sealed box",
      body:
        "The tester runs the project's tests in an isolated container with no internet. If something fails, the " +
        "debugger tries to repair it. " +
        (tests
          ? `Here the test command ended with exit code ${tests.exit_code}` +
            (counted ? `: ${tests.passed} passed, ${tests.failed} failed.` : ", but the recording did not capture a test count.")
          : "No test run was recorded here."),
      seconds: 30,
    },
    {
      target: "stage",
      stage: "diff",
      title: "The whole change, line by line",
      body:
        `The result is small enough to read: ${data.total_added} lines added and ${data.total_removed} removed in ` +
        `${files.length} files. Green is new, red is gone. The new test keeps this bug from coming back.`,
      seconds: 25,
    },
    {
      target: "stage",
      stage: "approve",
      title: "A person decides",
      body:
        "The security agent scans the change, and the reviewer scores it. Then Sarathi stops and waits. Nothing " +
        "reaches your code until someone on your team approves it. Try the buttons: in this demo they change nothing.",
      seconds: 25,
    },
  ];
}
