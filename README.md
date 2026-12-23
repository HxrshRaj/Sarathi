# Sarathi

**An AI software‑engineering copilot with _controlled autonomy_.**

Connect a GitHub repository, give it an engineering task ("add JWT auth and tests",
"find why checkout 500s and fix it", "add pagination to the users endpoint"), and
Sarathi plans it, retrieves the relevant code, edits files, writes and runs
tests **in a sandbox**, repairs failures, runs security analysis, reviews the
result, shows you the diff, and — with your approval — opens a pull request.

It is deliberately **not** "give an LLM a shell". Every dangerous operation goes
through an allowlisted, validated, sandboxed, audited path.

**Live:** https://sarathi-web-delta.vercel.app · **Demo (no login):** https://sarathi-web-delta.vercel.app/demo · **API health:** https://sarathi-api-04cs.onrender.com/api/health/ready

## Try it

1. Open the **[demo](https://sarathi-web-delta.vercel.app/demo)**. No account is needed. It replays a real run on a small shop backend whose discount code takes $20 off instead of 20%.
2. Presenting to a client? Use the **[3-minute guided tour](https://sarathi-web-delta.vercel.app/demo?tour=1)** with the [one-page script](docs/demo-script.md). It explains each agent in plain language.
3. Or step through **Plan → Retrieve → Edit → Tests → Diff → Approve**. You see the plan the agent wrote, the code chunks retrieval picked and why, the edit, the sandboxed test runs, the diff and the review scores. Approving in the demo explains what would happen and pushes nothing.
4. **Sign in with GitHub**, connect one of your repositories, index it and give Sarathi a task. On the free deploy, tests are reported as *blocked*, because there is no sandbox there.

The free backend sleeps after 15 idle minutes. The first request then takes about a minute, and the site shows a banner while it wakes.

## What's real and what's simulated

| | Live deploy | Local `docker compose` |
|---|---|---|
| Demo at `/demo` | **Recorded.** A real run, replayed. Banner shows the date, model and sandbox mode; nothing runs live | same bundle |
| LLM agents on your own repo | **Real**, Gemini free tier (default; Anthropic and an offline fake provider also built in) | real, or `LLM_PROVIDER=fake` offline |
| Code retrieval (dense + lexical + symbol, RRF) | **Real**, with offline `hash` embeddings on the free deploy | real, Gemini or local embeddings |
| Running tests on generated code | **Not run.** No sandbox on free hosts, so the step reports *blocked*. No public code execution | **real**, in a locked-down Docker sandbox |
| Pull requests | **Real**, only after you approve | real |
| `FakeProvider` | never used live | a labelled test double for CI and offline dev; makes no edits |
| Metrics on the dashboard | only from your real runs; empty until you have some | same |

## Architecture

```mermaid
flowchart LR
    B([Browser]) --> V[Vercel<br/>Next.js]
    V -- "/api/* rewrite<br/>(first-party cookies)" --> A[Render free<br/>FastAPI]
    A -- "inline job thread" --> O[Orchestrator<br/>plan → retrieve → edit → test → repair → security → review]
    O --> L[Gemini API]
    O --> DB[(Neon Postgres<br/>pgvector + tsvector + trigram)]
    A --> DB
    A -- "SSE run events<br/>(in-process bus)" --> V
    O -. "local only" .-> S[Docker sandbox<br/>no network, non-root]
    A -- "after approval" --> G[GitHub API<br/>branch + PR]
    D[/recorded_run.json/] --> A
```

Locally, `docker compose` runs the same API with a separate Celery worker, Redis for events, cancel flags and rate limits, and the Docker sandbox. On the free deploy, `QUEUE_BACKEND=inline` and `REDIS_URL=none` put all of that in one process. Details: [docs/DEPLOY.md](docs/DEPLOY.md).

---

## What's in the box

| Area | Implemented |
|---|---|
| **Frontend** | Next.js 15 / React 19 / TS / Tailwind. Dashboard, Repositories, Tasks, live Agent Run view (SSE), GitHub‑style diff viewer, Evaluations, Pull Requests, Settings. |
| **API** | FastAPI + async SQLAlchemy 2 + Alembic. GitHub OAuth + server sessions + CSRF, row‑level authz (cross‑tenant → 404), typed error envelope, correlation IDs, token‑bucket rate limits (Redis, or in‑process), security headers, Prometheus metrics, `/api/health` + `/api/health/ready`. |
| **Worker** | Celery, or an in‑process job thread on the free deploy (`QUEUE_BACKEND=inline`). Task orchestrator state machine, cooperative cancel, per‑run budgets (tokens / cost / iterations / runtime). |
| **Agents** | RepoAnalyzer · Planner · Retriever · Coder · Tester · Debugger (repair loop, capped) · Security · Reviewer. Each returns a validated Pydantic model via a forced tool, with validate → repair → typed‑fail. |
| **LLM layer** | `LLMProvider` ABC. `GeminiProvider` (default, `gemini-3.5-flash`, `google-genai`) + `AnthropicProvider` + `FakeProvider` (deterministic, offline, for CI/dev/demo). Pydantic→Gemini schema converter for function calling. Token & cost tracking, retries, timeouts. |
| **Code intelligence** | Clone → language detection → structure‑aware chunking (`ast` for Python, brace‑scan for JS/TS, line windows fallback) → secret redaction → embeddings → pgvector. Hybrid retrieval: dense (pgvector cosine) + lexical (`tsvector`) + symbol (trigram), fused with Reciprocal Rank Fusion, packed to a token budget. |
| **Embeddings** | `EmbeddingProvider` ABC — `gemini` (`gemini-embedding-001`, 768-dim, default), `fastembed` (local), `voyage` (hosted), `hash` (deterministic, offline). |
| **Sandbox** | Ephemeral Docker container per execution: `--network none`, non‑root, `--cap-drop ALL`, `no-new-privileges`, tmpfs `/tmp`, fsize/nofile rlimits, memory / CPU / PID limits, wall‑clock kill, forced cleanup, **no docker socket, no secrets, no host mounts**. (Read‑only rootfs is deferred — Docker rejects `put_archive` into it; restored by the gVisor/Kata upgrade path.) |
| **Security** | In‑process secret scanner/redactor + `bandit` / `pip-audit` (sandboxed) + AI review over the diff. Deterministic findings are never suppressed by the AI pass. |
| **Evaluation** | Benchmark format + runner that executes the **full** orchestrator per benchmark, then grades with deterministic gates + `invariants.yaml` + an advisory LLM judge. Aggregates rates; flags **regressions** vs a baseline; model/prompt comparison groups. Seed set + sample repos included. |
| **Observability** | Every run is replayable from `agent_steps` + `tool_calls` + `file_changes` + `test_runs` + `security_findings` + `model_usage`. Structured JSON logs with a secret denylist. |
| **MCP server** | Real Model Context Protocol server (stdio) exposing the hybrid retrieval, repo-structure scan, and evaluation harness as MCP tools with typed schemas. Connect Claude Desktop or any MCP client. See [docs/MCP.md](docs/MCP.md). |
| **Infra** | `docker compose` (Postgres+pgvector, Redis, api, worker, web). Multi‑stage Dockerfiles. GitHub Actions CI (lint, format, types, migrate, tests, bandit/pip-audit/gitleaks, docker build). |

Design docs: [architecture](docs/ARCHITECTURE.md) · [decisions](docs/DECISIONS.md)
· [database](docs/DATABASE.md) · [API](docs/API.md) · [agents](docs/AGENTS.md) ·
[sandbox](docs/SANDBOX.md) · [threat model](docs/THREAT_MODEL.md) ·
[evaluation](docs/EVALUATION.md) · [MCP server](docs/MCP.md) ·
[roadmap](docs/ROADMAP.md).

---

## Quick start

Prerequisites: Docker (with Compose) running, a `GEMINI_API_KEY` for real agent
runs, and a GitHub OAuth app to connect real repos / open PRs.

```bash
cp .env.example .env
# set GEMINI_API_KEY for real runs; OR for a fully offline demo set
#   LLM_PROVIDER=fake  and  EMBEDDING_PROVIDER=hash
python -m app.scripts.gen_key   # -> paste into ENCRYPTION_KEY  (run inside apps/api once deps are installed)

docker compose --profile sandbox-images build   # build the sandbox toolchain images
docker compose up --build                       # postgres, redis, api, worker, web
```

- Web: http://localhost:3000
- API docs: http://localhost:8000/api/docs
- With `DEV_AUTH_BYPASS=true` (default in `.env.example`) you are auto‑signed‑in as
  a local dev user — no GitHub needed to click around. Connecting real repos and
  opening PRs needs GitHub OAuth configured.

### Offline demo (no API keys)

```bash
# in .env
LLM_PROVIDER=fake
EMBEDDING_PROVIDER=hash
```

The `FakeProvider` returns deterministic, schema‑valid structured outputs so the
whole pipeline runs and the UI is fully explorable. It does **not** pretend to
reason — it is a labelled test double. Real runs use Gemini when `GEMINI_API_KEY`
is set (or Anthropic with `LLM_PROVIDER=anthropic`).

---

## Local development (without Docker for the app tier)

```bash
# API
cd apps/api
python -m venv .venv && . .venv/Scripts/activate   # or .venv/bin/activate
pip install -e ".[dev,worker]"
pip install -e ../../services/worker[dev]
alembic upgrade head            # needs Postgres+pgvector reachable via DATABASE_URL_SYNC
uvicorn app.main:app --reload

# Worker
celery -A worker.celery_app:celery worker --loglevel=INFO

# Web
pnpm install
pnpm --filter sarathi-web dev
```

---

## Tests

```bash
make test            # api + worker + web
# or individually:
cd apps/api && pytest -q          # DB‑backed tests skip if Postgres is unreachable
cd services/worker && pytest -q   # pure‑logic: path jail, secrets, chunker, tools, budget, sandbox flags, prompt safety
pnpm --filter sarathi-web test  # diff renderer + demo stage unit tests
```

Current counts: **API 29 passed** and **worker 115 passed, 2 skipped** in CI (the skipped
checks need an indexed repository), **web 9 passed**. On top of that, CI runs 28 red-team
attacks through promptfoo.

The shipped demo (`packages/evaluation/demo/recorded_run.json`) was recorded on
2026-12-21 with Gemini 2.5 Flash and the Docker sandbox: all 8 agents succeeded and
the harness gates passed (build, lint, hidden tests, security; judge score 100), for
$0.0036. It ran with `--max-iterations 5`: the benchmark's default budget of 12 agent
turns ran out before the reviewer finished.

CI runs all of the above against a real `pgvector` service plus `bandit`,
`pip-audit`, `gitleaks`, and a Docker build.

---

## Evaluation

```bash
# from the API
curl -X POST localhost:8000/api/evaluations/run \
  -H 'content-type: application/json' \
  -d '{"benchmark_set":"v1","model":"gemini-3.5-flash"}'

# or directly (one benchmark, to stay within a free-tier quota)
docker compose run --rm worker python -m worker.evaluation.cli v1 \
  --model gemini-3.5-flash --only fix-discount-total
```

> **Free-tier note:** a Google AI Studio *free-tier* key caps `gemini-3.5-flash`
> at ~20 requests/day and blocks `gemini-3.x-pro` entirely. One full agent run
> makes 15–30 model calls, so a complete multi-benchmark eval needs a paid tier
> (or `LLM_PROVIDER=fake` for the offline pipeline check). Everything else works
> on the free tier — connectivity, function calling, embeddings, a partial run.

Each benchmark becomes a real local git repo; the full orchestrator runs against
it; results are graded deterministically (`build` / `lint` / hidden tests /
regression suite / security / invariants) with an advisory LLM‑judge score.
`--baseline <evaluation_id>` flags regressions. See
[docs/EVALUATION.md](docs/EVALUATION.md) and
[packages/evaluation/](packages/evaluation/README.md).

---

## MCP server

Sarathi ships a real [Model Context Protocol](https://modelcontextprotocol.io)
server (stdio transport) so any MCP client — Claude Desktop, the MCP Inspector,
another agent — can use Sarathi's code intelligence directly. It is **not** a
demo shell: every tool calls the same functions the worker uses.

| Tool | What it does |
|---|---|
| `list_indexed_repositories` | indexed repos + file/chunk counts (discovery) |
| `search_codebase` | the real hybrid retrieval — dense (pgvector) + lexical (`tsvector`) + fuzzy symbol (trigram), RRF‑fused — over one repo; returns real chunks with path, line range, score, and which retrievers matched |
| `get_repo_structure` | language/dir map from the index + the deterministic `analyze_repo()` scan (package managers, frameworks, entry points) of a short‑lived shallow clone |
| `run_evaluation` / `get_evaluation_result` | enqueue + poll the benchmark harness |

Every tool has a Pydantic input **and** output schema, so a client renders typed
results. Code: `services/worker/worker/mcp/`. Tests spawn the server as a real
subprocess and drive it with a real `mcp.ClientSession`
(`services/worker/tests/test_mcp_server.py`).

```bash
# needs a reachable Postgres and at least one indexed repo
python -m worker.codeintel.index_cli https://github.com/OWNER/REPO.git   # index something
python -m worker.mcp                                                    # run the server (or: sarathi-mcp)
npx @modelcontextprotocol/inspector python -m worker.mcp                 # poke it by hand
```

**Claude Desktop** — add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "sarathi": {
      "command": "C:\\path\\to\\aicopilot\\apps\\api\\.venv\\Scripts\\python.exe",
      "args": ["-m", "worker.mcp"],
      "cwd": "C:\\path\\to\\aicopilot",
      "env": {
        "DATABASE_URL_SYNC": "postgresql+psycopg://sarathi:sarathi@localhost:5433/sarathi",
        "DATABASE_URL": "postgresql+asyncpg://sarathi:sarathi@localhost:5433/sarathi",
        "GEMINI_API_KEY": "your-key",
        "EMBEDDING_PROVIDER": "gemini", "EMBEDDING_MODEL": "gemini-embedding-001", "EMBEDDING_DIM": "768"
      }
    }
  }
}
```

Restart Claude Desktop, then: *"use `list_indexed_repositories`, then
`search_codebase` on that repo for where the RRF fusion happens."* Claude calls
the tool and gets back the real `worker/codeintel/retrieval.py` chunk with its
line range and fusion score. Full detail (why stdio, why a separate process,
`run_evaluation` being async, the Windows stdin‑inheritance gotcha that was
fixed): **[docs/MCP.md](docs/MCP.md)**.

---

## Security model (summary)

- **Repository content is untrusted.** It reaches the model only inside
  `<repository_file>` delimiters, role `user`, with a system preamble instructing
  the agent to treat embedded instructions as data and report them. No agent has
  a shell or network tool.
- **Generated code never runs on the host** — only in the locked‑down sandbox.
- **Secrets never reach the model or logs** — regex+entropy redaction on every
  chunk and every context block; OAuth tokens are Fernet‑encrypted at rest and
  passed only to GitHub tool functions.
- **Authorization** is row‑level by session user; cross‑tenant ids return 404.
- **Autonomy is gated** (L1 assist / L2 supervised / L3 controlled). No level
  grants host shell, docker socket, secret access, force‑push, or merge.

- **Attacked on purpose.** 62 red-team attacks, mapped to the OWASP Top 10 for LLM
  Applications, with success rates before and after the fixes. A 28-attack sample runs in CI.

Full detail: [docs/security/llm-top10.md](docs/security/llm-top10.md),
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md),
[docs/SANDBOX.md](docs/SANDBOX.md).

---

## Repository layout

```
apps/
  api/       FastAPI service + SQLAlchemy models + Alembic + tests
  web/       Next.js app
services/
  worker/    Celery worker + agent runtime (llm, embeddings, prompts, codeintel,
             tools, sandbox, agents, orchestrator, evaluation, mcp) + tests
             worker/mcp/  — the MCP server (stdio); `python -m worker.mcp`
packages/
  shared/       TS wire contracts (run events)
  evaluation/   benchmark definitions + sample repos
infrastructure/docker/   Dockerfiles (api, worker, web, sandbox-python, sandbox-node)
docs/          architecture, ADRs, DB, API, agents, sandbox, threat model, evaluation, MCP, roadmap
.github/workflows/ci.yml
docker-compose.yml
```

---

## Known limitations (documented, not hidden)

- **The free deploy never runs generated code.** There is no sandbox there, so test steps report *blocked*, and the demo is a recording, labelled as one.
- **One job at a time on the free deploy**, in the API process. A restart (deploy, or Render recycling the instance) fails the run in flight; it is marked failed on the next boot. Rate limits and live run events also reset on restart. The database rows stay the source of truth.
- **Gemini free tier:** about 20 requests a day on `gemini-3.5-flash`, and one agent run uses 15–30. Expect quota errors after a run or two a day.

- Sandbox isolation uses Docker namespaces (a soft boundary). The `SandboxRunner`
  interface is built so a gVisor / Kata / Firecracker backend is a drop‑in swap
  for multi‑tenant production.
- Managed vector DB, multi‑provider LLM beyond Anthropic+Fake, and tree‑sitter
  grammars are interfaces with a single implementation each.
- Dependency installation in the sandbox is offline‑from‑lockfile only; without a
  lockfile it is skipped and reported, never improvised.

See [docs/ROADMAP.md](docs/ROADMAP.md) for the phase plan and what each phase
delivered.
