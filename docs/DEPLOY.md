# Deploy: free tier (Vercel + Render + Neon)

$0, no credit card:
- **Vercel** hosts the Next.js frontend and proxies `/api/*` to the backend.
- **Render** runs the FastAPI backend as one free web service.
- **Neon** provides Postgres with pgvector.

There is no Redis and no Celery worker on the free deploy. The API runs jobs itself, one at a time, in a background thread (`QUEUE_BACKEND=inline`). Run events, cancel flags and rate-limit buckets live in that process (`REDIS_URL=none`). A Celery worker polling Redis would use up Upstash's free command quota while doing nothing, and a second process doesn't fit Render's 512 MB.

> Hugging Face Docker Spaces now need a paid plan, so the backend runs on Render. The old Space config is kept in `deploy/hf-space/`.

## What runs where

| | Local `docker compose` | Free deploy |
|---|---|---|
| UI, GitHub sign-in, repositories, tasks, live run view (SSE), diff, review, PRs | ✅ | ✅ |
| Indexing and hybrid retrieval | ✅ | ✅ (`hash` embeddings: no quota, no model download) |
| LLM agents (plan, edit, review…) | ✅ | ✅ Gemini free tier (about 20 requests/day on `gemini-3.5-flash`; one run uses 15–30) |
| **Running tests on generated code** | ✅ Docker sandbox | ❌ never: `SANDBOX_DISABLED=true`, so test steps report **blocked** |
| Public demo at `/demo` | ✅ | ✅ a recorded run, labelled as recorded (see below) |
| Job queue | Celery + Redis | in-process thread (`QUEUE_BACKEND=inline`); a restart fails runs in flight, and they're marked failed on boot |
| MCP server (stdio) | ✅ | run locally against the Neon database |

Render free sleeps after 15 idle minutes, and the first request then takes about a minute. The web app shows a "waking the free API server" banner until `/api/health` answers.

---

## 1. Postgres: Neon

neon.tech → **New project** → **Connect** → copy the connection string and paste it as
`DATABASE_URL` exactly as Neon shows it (`postgresql://…?sslmode=require&channel_binding=require`).
The app sets the driver per connection (asyncpg for the API, psycopg for migrations)
and translates the SSL options; `DATABASE_URL_SYNC` can be left unset.

The start script runs `alembic upgrade head` on every deploy, which also creates the pgvector extension.

## 2. Render (API)

Render dashboard → **New → Blueprint** → pick this repository. It reads `render.yaml` and creates the `sarathi-api` web service. Then open **Environment** and fill in every `sync: false` value:

| Variable | Value |
|---|---|
| `DATABASE_URL`, `DATABASE_URL_SYNC` | from Neon (step 1) |
| `ENCRYPTION_KEY` | `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"` |
| `SESSION_SECRET` | 32+ random characters, e.g. `python -c "import secrets;print(secrets.token_urlsafe(32))"` |
| `GEMINI_API_KEY` | aistudio.google.com → **Get API key** (free tier, no card) |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | step 4 |
| `API_BASE_URL` | **the web origin**, `https://<project>.vercel.app`: GitHub calls back through the Vercel proxy |
| `WEB_BASE_URL`, `CORS_ORIGINS` | `https://<project>.vercel.app` |

The service refuses to start in production if a required value is missing, and the log says which. Check `https://sarathi-api-04cs.onrender.com/api/health/ready`: you should see `database: ok`, `redis: not used (in-process)`, `queue: inline` and `llm_key: present`.

## 3. Vercel (frontend)

**New Project** → import the repository.
- **Root Directory:** `apps/web`. Framework: Next.js (detected).
- **Env:** `API_INTERNAL_BASE_URL` = `https://sarathi-api-04cs.onrender.com`. Leave `NEXT_PUBLIC_API_BASE_URL` **unset**.

With `API_INTERNAL_BASE_URL` set, `next.config.mjs` rewrites `/api/*` to Render. The browser then only talks to the Vercel origin, so the session cookie is first-party (`SameSite=Lax; Secure`). That still works in browsers that block third-party cookies (Safari, Firefox strict mode), where a split-origin setup breaks sign-in. The rewrite is read at **build** time: redeploy after changing it. A leftover `NEXT_PUBLIC_API_BASE_URL` overrides the rewrite on the client: delete it, then redeploy.

<details>
<summary>Split-origin alternative (no proxy)</summary>

Set `NEXT_PUBLIC_API_BASE_URL=https://sarathi-api-04cs.onrender.com` on Vercel, then on Render set `API_BASE_URL=https://sarathi-api-04cs.onrender.com` and `CROSS_SITE_COOKIES=true` (`SameSite=None; Secure`). The GitHub callback is then `https://sarathi-api-04cs.onrender.com/api/auth/github/callback`. Sign-in fails in browsers that block third-party cookies.
</details>

## 4. GitHub OAuth app

github.com/settings/developers → **New OAuth App**:
- **Homepage URL:** `https://<project>.vercel.app`
- **Authorization callback URL:** `https://<project>.vercel.app/api/auth/github/callback`

Copy the client ID, generate a client secret, and put both in Render (step 2). Sarathi asks for the `repo` and `read:user` scopes, because it reads your repositories and opens pull requests only after you approve them. GitHub access tokens are Fernet-encrypted at rest.

## 5. First use

Open `https://<project>.vercel.app`.
- **Try the demo** works without signing in.
- **Sign in with GitHub** → **Repositories** → connect one → **Index** → **Tasks → New task**. Test steps show `blocked`. Planning, retrieval, edits, diff, review and the PR are real.

## Recording the demo

The public demo replays one real run. It is recorded on a machine with Docker, so the tests really run in the sandbox, and it is exported from the rows the run wrote:

```bash
docker compose --profile sandbox-images build      # sandbox-python / sandbox-node images
docker compose up -d postgres redis                # or any pgvector Postgres
cd apps/api && alembic upgrade head && cd ../..
# with GEMINI_API_KEY set, LLM_PROVIDER=gemini, EMBEDDING_PROVIDER=hash
python -m worker.demo --benchmark fix-discount-total --model gemini-2.5-flash --max-iterations 5
git add packages/evaluation/demo/recorded_run.json
```

The recorder refuses to run with the fake model, which makes no edits, or without the sandbox image, because the tests wouldn't run. It also writes the provider, model, sandbox mode, date and git commit into the bundle. The page shows them in a "Recorded run, replayed" banner. The bundle includes the evaluation harness's verdict (build, hidden tests, security), whether the run passed or not.

## Redeploy

Vercel and Render both auto-deploy on push to `main`; Render can also be redeployed by hand with **Manual Deploy**.
