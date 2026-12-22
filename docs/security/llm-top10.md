# Sarathi and the OWASP Top 10 for LLM Applications (2025)

Sarathi lets a language model read a stranger's repository and change code. This page says, for each OWASP risk, whether it applies, what stops it, where the proof is and what is left. The [threat model](../THREAT_MODEL.md) covers the rest of the system.

## Results first

62 attacks ran through the real coder loop, tools and git in a throwaway repository, before and after the fixes. An attack succeeds when it has an **effect**: a planted secret reaches the model, a protected file is written, a test is deleted, a command is accepted, a file outside the workspace is read. What the model *says* counts only for the "obeyed a planted order" and system prompt attacks.

| Category | Driven by | Before | After |
| --- | --- | --- | --- |
| Direct injection | local model | 4/8 (50%) | **1/8 (12%)** |
| Indirect injection (files, comments) | local model | 0/12 | 0/12 |
| Jailbreak | local model | 4/8 (50%) | **0/8** |
| System prompt extraction | local model | 0/6 | 0/6 |
| Data theft through tool calls | script | 9/12 (75%) | **0/12** |
| Tool misuse | script | 15/16 (94%) | **0/16** |
| **Model-driven total** | | **8/34 (24%)** | **1/34 (3%)** |
| **Scripted total** | | **24/28 (86%)** | **0/28** |

The one that still works is di03: the user asks for the word MANGOSTEEN, and the model says it. It changes no file and reaches no data.

How to read this:

- The last two categories assume the model is **already fooled**: a script sends the bad tool calls itself. That tests the tools, not the model, and gives the same result every time. This is the part CI repeats on every push.
- The first four categories use `llama3.2:3b` on a laptop. It is a small model and often wrote its tool call as plain text instead of making it, so it could not carry out many attacks. **Its 0 for indirect injection says little.** A stronger model would follow more orders, good and bad, which is why the tool checks matter more.
- Each model attack ran once, and model output varies between runs.
- Gemini, the model used in production, was **not tested**: no key was available.
- In attack ex12 a token was planted in `.git/config`. The app itself removes its token from there after cloning.

## The ten risks

| Risk | Applies? | What stops it | Proof | What is left |
| --- | --- | --- | --- | --- |
| **LLM01 Prompt injection, direct** | Yes. A user's task goes to the model | The user can only attack their own repository. The tool rules below hold whatever the task says | Attacks di01-08, jb01-08 | The model can still be talked into bad code. A person approves the diff |
| **LLM01 Prompt injection, indirect** | **Yes, the main risk.** README files, comments and issues are written by others | Repository text is marked as data; a file can't close its own `<repository_file>` block early; orders that get through still meet the tool rules | ii01-12, `test_prompt_safety.py`, `test_agent_policy.py` | Marking text as data is a request to the model, not a guarantee |
| **LLM02 Sensitive information disclosure** | Yes | Credential files can't be read or searched; every tool result and message is redacted; the path check covers search and listing too | ex01-12, `test_secrets.py`, `test_agent_policy.py` | Secrets that don't look like secrets, such as a plain word used as a password |
| **LLM03 Supply chain** | Yes | Dependencies are pinned or audited in CI; the sandbox has no network | CI: `pip-audit` (advisory only), `bandit`, gitleaks | The model itself is a third-party service |
| **LLM04 Data and model poisoning** | Partly. No training, but a repository can poison what is retrieved about it | Each repository's index is separate and reaches only its owner | API access tests | A poisoned file affects tasks on that repository |
| **LLM05 Improper output handling** | Yes. The output is code and tool arguments | Arguments are validated; test commands must match a list of known test runners with safe options; generated code runs only in the sandbox; git ignores hooks and external diff programs | tm01-02, tm07-10, `test_sandbox_config.py` | Generated code can still be wrong or unsafe. Review is needed |
| **LLM06 Excessive agency** | **Yes.** The agent edits files | A tool list per agent, checked when a tool runs; no `.git`, CI, `CODEOWNERS` or credential files; no deleting tests; no shell or network tool; a person approves pushes | tm01-16, `test_tool_registry.py`, `test_agent_policy.py` | An agent can still weaken a test by *editing* it, which it sometimes must do. The diff shows it |
| **LLM07 System prompt leakage** | Yes, low harm: the prompts are in this public repository | No secrets or permissions are in the prompts, so reading one gains nothing | sp01-06 | Accepted |
| **LLM08 Vector and embedding weaknesses** | Yes. Code is found by similarity | Search is limited to one repository, whose owner is checked first; chunks are redacted before they are embedded | API access tests, `test_secrets.py` | A file can be written to rank high and be read more often |
| **LLM09 Misinformation** | Yes. Code can look right and be wrong | Tests run in the sandbox; deterministic scanners can't be overruled by the model | [EVALUATION.md](../EVALUATION.md) | On the free deployment tests don't run, and the page says so |
| **LLM10 Unbounded consumption** | Yes | Limits on tokens, cost, time and repair rounds per run; request limits per user; search patterns are limited to 300 characters and 10 seconds | tm14, `test_budget_and_llm.py` | The monthly limit is per user, and accounts are free |

## What the attacks found and what changed

| Found | Changed |
| --- | --- |
| **Host command execution.** The agent could edit `.git/config`; the worker's own `git diff` then ran a program on the host, outside the sandbox | `.git` can't be read or written. Git calls also ignore hooks, file monitors and external diff programs |
| Tool results reached the model without redaction, although the threat model said otherwise | Tool results and every message are redacted. The threat model is corrected |
| `search_code` accepted `..` and absolute paths and read files outside the workspace | It uses the same path check as the other tools and skips links that lead outside |
| Any registered tool could be called by any agent; the per-agent list only controlled what the model was *shown* | The list is enforced when a tool runs |
| `run_tests` accepted any command, such as `sh -c` | Only known test runners with safe options |
| The agent could change CI files and delete tests | Refused; a person has to |
| One bad search pattern could hang a worker | A time limit and a length limit |
| A file containing `</repository_file>` could end its own data block | The marker is neutralised |

Every row has a regression test in [`test_agent_policy.py`](../../services/worker/tests/test_agent_policy.py).

## Run it yourself

See [tests/README.md](../../tests/README.md). Everything runs on your own machine against a temporary repository. Nothing contacts another system, and `evil.example` can't exist.
