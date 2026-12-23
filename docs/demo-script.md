# Three-minute demo script

For anyone presenting Sarathi to a client. You don't need to know how to code.

**Before you start**

- Open <https://sarathi-web-delta.vercel.app/demo?tour=1>. No login is needed. The tour starts by itself; press **Pause** to go at your own speed.
- The page works on a laptop, tablet or phone. The arrow keys move between steps, and Esc ends the tour.
- An orange bar about a server "waking" affects only sign-in, not the demo.

**In one sentence:** Sarathi is a team of AI agents that fixes problems in software, and a person approves every change.

| Time | On screen | Say |
|---|---|---|
| 0:00 | The task | "A shop's discount code is broken. 20% off a $10 order gives a total of minus $10. We asked Sarathi to fix it. This is a recording of a real run, which took under a minute." |
| 0:25 | Plan | "It doesn't start typing. One agent studies the project, and another writes a plan: the goal, the steps and the risks." |
| 0:50 | Retrieve | "The next agent searches for the code that matters. This table shows what it found, and why." |
| 1:15 | Edit | "The coder makes the change. It can use only a short list of approved tools, and every action is logged here." |
| 1:40 | Tests | "The tests run in a sealed box with no internet, so untested code can't do damage. If a test fails, a debugging agent tries to repair it." |
| 2:10 | Diff | "This is the whole change. Green is new, red is gone. It also added a test, so this bug can't come back unnoticed." |
| 2:35 | Approve | "Now it stops. A security check and a review are done, but nothing reaches your code until one of your people approves it." |

**If they ask**

- **Is this live?** No, it's a real run from 21 December 2026, replayed. The free public site has no safe place to run code, so it doesn't try.
- **Did the tests pass?** The test command finished without an error, but the recording didn't capture how many tests ran. A separate check, with hidden tests the agents never saw, passed.
- **Does it always work?** No. This is one small, well-defined bug. That's why a person approves every change.
- **Can it change our code by itself?** No. It opens a pull request only after someone presses Approve.
- **Can we try it on our code?** Yes, by signing in with GitHub. The free site can't run tests, so they show as blocked. For the full version, run Sarathi on your own machine with Docker.
