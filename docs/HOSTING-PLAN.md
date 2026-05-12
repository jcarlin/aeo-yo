# AEO Demo Webapp — Hosting Plan

## Context

The AEO Platform is a Python CLI (Typer) currently at Phase 0 (foundation only — every business-logic subcommand is a stub that raises `typer.Exit(code=2)`). The user wants to host an **internally-used demo webapp** that runs the **full pipeline live**: crawl + audit + simulate (4 LLM providers) + analysis + PDF report.

Key framing from the user: *"this is a demo we will use internally, and will just have chillin out there — this is the production/deployed code."* So this is not a throwaway. It IS the deployed runtime of the platform, just gated to internal users for now.

Constraints:
- **Hosting**: under $10/mo (LLM spend funded separately by the user).
- **Frontend** on Vercel (user-specified).
- **Backend** on Google Cloud under the user's Google Workspace org, in a new GCP project named **`ovation-ai`**.
- **CI/CD**: GitHub Actions workflows for both frontend and backend deploys.
- **Backend** needs Playwright (Crawl4AI), SQLite, LangGraph checkpointing, and four LLM-provider API keys server-side.
- **Deploy timing**: AFTER Phases 1–4 + Phase 7 (PDF) ship. This plan is to execute then, not now.
- CLAUDE.md already anticipates this: *"CLI entrypoint only — API layer comes later by exposing existing modules through a thin web framework."*

## Architecture

**Split deployment**: Next.js on Vercel (free hobby tier) ⇄ FastAPI on Google Compute Engine (e2-small in `ovation-ai` project, ~$7.50/mo with sustained-use discount). Auth via **NextAuth.js + Google OAuth, restricted to your Google Workspace domain** — handled entirely on Vercel; backend trusts a shared-secret header attached server-side by the Vercel proxy.

```
┌────────────────┐   HTTPS    ┌──────────────────────────────┐   HTTPS+secret   ┌─────────────────────┐
│   Browser      │ ─────────► │  Next.js on Vercel           │ ───────────────► │  FastAPI on GCE     │
│   (team)       │            │  ├─ NextAuth.js (Google,     │                  │  (ovation-ai proj)  │
│                │ ◄───────── │  │   hd = workspace domain)  │ ◄─────────────── │  + Playwright       │
└────────────────┘            │  └─ SSE/API proxy            │                  │  + SQLite on PD     │
                              └──────────────────────────────┘                  │  + LLM keys (SM)    │
                                                                                 └─────────────────────┘
```

### Backend: FastAPI on Google Compute Engine

New package `src/aeo/web/`. **Zero business logic** — routes call existing orchestrator functions (mirrors CLAUDE.md §5.1's CLI invariant). Runs as a Docker container on a Container-Optimized OS (COS) VM in the `ovation-ai` GCP project.

Endpoints:
- `POST /api/audits` → calls `orchestrate.driver.run_crawl(...)` via `asyncio.create_task`; returns `run_id` immediately.
- `GET /api/audits/{run_id}/events` → SSE stream that polls the LangGraph `AsyncSqliteSaver` checkpoint at `data/checkpoints/{run_id}.sqlite` and emits node-completion events. Sends `: keepalive\n\n` every 20 s (Caddy and Vercel's edge proxy both close idle streams aggressively; keepalive comments prevent disconnects).
- `GET /api/audits/{run_id}` → final result JSON (read from existing `runs` table via SQLAlchemy ORM — no raw SQL per CLAUDE.md §5.6).
- `GET /api/audits/{run_id}/report.pdf` → serves Phase 7 WeasyPrint output.
- `POST /api/audits/{run_id}/resume` → wraps `orchestrate.driver.resume_run(run_id)` for recovery after a VM/container restart.

**Long-running jobs** (audits take 1–3 min): use `asyncio.create_task` to detach the run from the request, NOT FastAPI `BackgroundTasks` (those live inside the request lifecycle and die on worker restart). The existing LangGraph checkpoint mechanism makes worker-restart recovery cheap: UI shows a "Resume" button that hits `/resume`.

**Job lifecycle storage**: no new tables. Reuse the existing `runs` table + per-run checkpoint DB on the GCE persistent disk. Auth happens at Vercel → no abuse-tracking table needed.

**LLM cost protection** (still matters even with separate budget): server-side daily kill switch reading the existing budget framework in `src/aeo/observe/budget.py`. Demo runs use `config/models.dev.yaml`'s cheap-model profile (Haiku / GPT-4o-mini / Gemini Flash). The `--force` override is CLI-only; not exposed on the web.

**Secrets**: LLM provider keys + the shared-secret header value live in **Google Secret Manager** (free for ≤ 6 active secret versions, $0.06/secret/mo after). Loaded into the container at boot via `gcloud secrets versions access` (or `google-cloud-secret-manager` SDK if rotation matters).

**External HTTP**: any new outbound HTTP (e.g. Vercel revalidation webhooks, Secret Manager fetches) goes through `utils/http.py` + `utils/retry.py` per CLAUDE.md §5.4. No raw `httpx` in route handlers.

### Frontend: Next.js on Vercel

- Next.js 15 App Router, hobby tier ($0).
- Single-page experience: URL input → submit → SSE progress UI → final report + PDF download.
- TypeScript types generated from FastAPI's OpenAPI schema via `openapi-typescript` — no hand-duplication of Pydantic contracts.
- A Next.js route handler (`app/api/audits/[runId]/events/route.ts`) proxies SSE from the GCE backend so the browser only ever talks to the Vercel domain. The shared-secret header and the backend hostname stay server-side; CORS is sidestepped entirely.
- The backend hostname is restricted in firewall rules to Vercel's egress IPs (or kept open + protected only by the shared secret if firewall maintenance feels heavy — see Infrastructure section).

### Auth: NextAuth.js + Google OAuth (Workspace-domain-restricted)

Two-layer model: real user auth at Vercel, simple shared-secret at the backend door.

**Layer 1 — Vercel (user-facing):**
- `next-auth` v5 with the Google provider.
- Browser-side signup: in the GCP `ovation-ai` project, *APIs & Services → Credentials → Create OAuth Client ID → Web application*. Add `https://<vercel-domain>/api/auth/callback/google` as the authorized redirect URI. Copy Client ID + Secret into Vercel env vars (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, plus `NEXTAUTH_SECRET` and `NEXTAUTH_URL`).
- **Domain restriction**: in the NextAuth `signIn` callback, reject any account whose Google `hd` (hosted-domain) claim ≠ your Workspace domain. ~5 lines. This is what makes it "your team only" instead of "the whole internet with a Gmail account."
- Middleware (`middleware.ts`) protects all routes except `/api/auth/*` — unauthenticated visitors get bounced to `/api/auth/signin`.

**Layer 2 — Backend (Vercel → GCE):**
- Env var `AEO_DEMO_TOKEN` set in Vercel (`process.env.AEO_DEMO_TOKEN`) and in GCE Secret Manager. Vercel server-side proxy attaches `Authorization: Bearer ${AEO_DEMO_TOKEN}` to every backend call.
- FastAPI dependency rejects requests without the matching header. Browser never sees the token.
- This protects the backend from being hit directly even if its hostname leaks. Rotate by regenerating the env var on both sides.

**Why not Clerk / Auth0 / Cloudflare Access**: NextAuth + Google is $0, requires no third-party signup, and your team already has Workspace identities. Clerk is the right answer if you later want a hosted user-management UI or non-Workspace external users; easy to swap in.

### Infrastructure (Google Cloud, project `ovation-ai`)

- **GCP project**: new project `ovation-ai`, linked to your Google Workspace billing account.
- **VM**: Compute Engine `e2-small` (2 vCPU shared, 2 GB RAM) in `us-central1`. List price ~$10.22/mo, with automatic sustained-use discount lands near $7.50/mo. Persistent disk: 10 GB standard PD at $0.04/GB-mo = $0.40/mo. **Total ~$7.90/mo**, under budget.
  - Why not e2-micro (Always Free): 1 GB RAM is too tight for Playwright + Chromium peak (~1 GB) plus the FastAPI worker and LangGraph state.
  - Why not Cloud Run: SQLite + LangGraph checkpoints need a persistent filesystem; Cloud Run's ephemeral disk plus GCS FUSE is fragile under the checkpoint write pattern, and keeping `min_instances=1` to preserve state costs ~$50/mo.
- **VM image**: Container-Optimized OS (`cos-stable`). Docker is built in; no package management.
- **Container runtime**: `gce-container-declaration` metadata points at the Artifact Registry image. Updates via `gcloud compute instances update-container` trigger COS to pull and restart automatically.
- **Artifact Registry**: regional Docker repo at `us-central1-docker.pkg.dev/ovation-ai/aeo`. Free tier covers 0.5 GB storage.
- **Secret Manager**: stores `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `PERPLEXITY_API_KEY`, `GOOGLE_API_KEY`, `AEO_DEMO_TOKEN`, `DATABASE_URL` (if ever needed). Free tier covers 6 active versions.
- **Networking**:
  - Static external IP reserved for the VM.
  - Domain `api.<your-domain>` → A record → static IP.
  - **TLS**: Caddy (or `nginx` + certbot) running as a sidecar container in the same `gce-container-declaration`. Caddy auto-renews Let's Encrypt certs. Listens on 443, proxies to the FastAPI container on 8080.
  - Firewall rule: ingress only on 80/443 from `0.0.0.0/0`. Shared-secret header is the access gate.
- **IAM / Workload Identity**: dedicated service account `aeo-web@ovation-ai.iam.gserviceaccount.com` attached to the VM; grants `secretmanager.secretAccessor` + `artifactregistry.reader`. GitHub Actions uses Workload Identity Federation (no JSON keys) to deploy.
- **Dockerfile** (new): base on `mcr.microsoft.com/playwright/python:v1.45.0-jammy` so Chromium is preinstalled. Copy project, `pip install -e .`, run `uvicorn aeo.web.main:app --host 0.0.0.0 --port 8080`. Multi-stage build to keep the image under 800 MB.

### CI/CD: GitHub Actions

Three workflows, all in `.github/workflows/`:

**1. `ci.yml`** (existing or new) — runs on every PR + push to `main`:
- Setup Python via `uv` (or whatever the project already uses).
- `pytest` with VCR cassettes (no live LLM calls).
- `ruff` / `mypy` if configured.
- Frontend lint + typecheck via `pnpm` in the `frontend/` directory.

**2. `backend-deploy.yml`** — runs on push to `main` when `src/aeo/`, `pyproject.toml`, or `Dockerfile` changes:
- Authenticate to GCP via Workload Identity Federation (`google-github-actions/auth@v2` with `workload_identity_provider` + `service_account`). No JSON keys in repo.
- Build image: `docker buildx build --platform linux/amd64 -t us-central1-docker.pkg.dev/ovation-ai/aeo/web:${{ github.sha }} -t .../web:latest --push .`
- Update VM container: `gcloud compute instances update-container aeo-web-vm --container-image=us-central1-docker.pkg.dev/ovation-ai/aeo/web:${{ github.sha }} --zone=us-central1-a`. COS detects the metadata change and restarts the container automatically.
- Smoke test: wait for `/healthz` to return 200 (loop with timeout), fail the workflow if it doesn't come back.

**3. `frontend-types.yml`** (optional but recommended) — runs on push to `main` when backend changes:
- Fetches the deployed OpenAPI schema from `https://api.<domain>/openapi.json`.
- Runs `openapi-typescript` to regenerate `frontend/types/api.ts`.
- Opens a PR if there's a diff. Keeps frontend types in lockstep with backend without hand-syncing.

**Vercel deploys** are handled by Vercel's native GitHub integration — no workflow needed. Preview deploys on every PR; production deploy on merge to `main`.

**One-time GCP bootstrap** (manual, in a browser + a shell — not automated; ~30 min):
1. Create GCP project `ovation-ai`, link billing.
2. Enable APIs: `compute`, `artifactregistry`, `secretmanager`, `iam`, `iamcredentials`.
3. Create Artifact Registry repo `aeo` in `us-central1`.
4. Create service account `aeo-web@ovation-ai.iam.gserviceaccount.com` with `secretmanager.secretAccessor` + `artifactregistry.reader`.
5. Create a deploy SA `github-deploy@ovation-ai.iam.gserviceaccount.com` with `compute.instanceAdmin.v1` + `artifactregistry.writer` + `iam.serviceAccountUser` (to use `aeo-web@`).
6. Create Workload Identity Pool + Provider bound to your GitHub repo (`google-github-actions/auth` docs have copy-paste commands).
7. Set Secret Manager values for LLM keys + `AEO_DEMO_TOKEN`.
8. Create the e2-small VM with `gce-container-declaration` metadata pointing at `:latest`. Reserve static IP. Point DNS.
9. Create OAuth Client ID for Google sign-in (browser, GCP Console).
10. Add all the GitHub secrets (`GCP_WIF_PROVIDER`, `GCP_SERVICE_ACCOUNT`) and Vercel env vars (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `NEXTAUTH_SECRET`, `NEXTAUTH_URL`, `AEO_DEMO_TOKEN`, `AEO_API_URL`).

Steps 1–9 should be scripted in `infra/bootstrap.sh` (gcloud commands) so re-creation is reproducible, even if it's run by hand the first time.

### Roadmap slot

Add **Phase 10 (Web Deployment)** to `docs/ROADMAP.md`. Hard prerequisites:
- Phase 1 (crawl + orchestrator) ✓ needed for `POST /api/audits` to do anything real.
- Phase 2 (audit checkers) ✓ needed for score + findings.
- Phase 3 (simulate) ✓ needed for visibility data.
- Phase 4 (analyze) ✓ needed for matched mentions.
- Phase 7 (PDF) ✓ needed for the report download route.

Phases 5, 6, 8, 9 enrich the demo but aren't strict blockers. To keep `tests/test_no_stubs.py` happy when scaffolding lands early, add `src/aeo/web/__init__.py` with a Phase-10 docstring — same carve-out the CLI uses today.

## Critical files

**New (backend)**:
- `src/aeo/web/main.py` — FastAPI app factory, mounts routers, registers shared-secret auth dependency
- `src/aeo/web/routes.py` — audits endpoints (create, stream, get, pdf, resume)
- `src/aeo/web/sse.py` — SSE generator that polls `AsyncSqliteSaver` checkpoint state and emits node events
- `src/aeo/web/schemas.py` — Pydantic request/response models, re-exporting from `src/aeo/types/`
- `src/aeo/web/auth.py` — `verify_demo_token` FastAPI dependency (reads `AEO_DEMO_TOKEN` from env / Secret Manager)
- `src/aeo/web/secrets.py` — Secret Manager loader (uses `utils/retry.py` for the API call)
- `Dockerfile` — multi-stage build, Playwright Python base image
- `.dockerignore`

**New (infra)**:
- `infra/bootstrap.sh` — gcloud commands for one-time GCP project setup (idempotent where possible)
- `infra/caddy/Caddyfile` — TLS termination + reverse-proxy config for the COS sidecar
- `infra/container-spec.yaml` — `gce-container-declaration` template (FastAPI + Caddy containers)

**New (CI/CD)**:
- `.github/workflows/ci.yml` — tests + lint on PR/push
- `.github/workflows/backend-deploy.yml` — build, push to Artifact Registry, update VM container, smoke test
- `.github/workflows/frontend-types.yml` — regenerate `frontend/types/api.ts` from deployed OpenAPI

**New (frontend)**:
- `frontend/` — Next.js project (separate `package.json`, deployed to Vercel)
- `frontend/app/layout.tsx` — `<SessionProvider>` wrapper
- `frontend/app/page.tsx` — URL input + result UI (protected by middleware)
- `frontend/app/api/auth/[...nextauth]/route.ts` — NextAuth handler with Google provider + `hd` domain check
- `frontend/app/api/audits/route.ts` — server-side proxy: validates session, attaches `Authorization: Bearer ${AEO_DEMO_TOKEN}`, forwards to GCE
- `frontend/app/api/audits/[runId]/events/route.ts` — SSE proxy (streams from GCE through to browser)
- `frontend/middleware.ts` — protects all routes except `/api/auth/*`
- `frontend/types/api.ts` — generated from OpenAPI; do not hand-edit

**Modify**:
- `pyproject.toml` — add `fastapi`, `uvicorn[standard]`, `sse-starlette`
- `docs/ROADMAP.md` — add Phase 10 (Web Deployment) with prereqs listed above
- `src/aeo/cli.py` — add `aeo serve` subcommand for local dev (stub before Phase 10 lands)

**Reuse without modification** — these are the existing functions the web layer calls into:
- `src/aeo/orchestrate/driver.py` — `run_crawl(...)`, `resume_run(run_id)` (resume already implemented at ~line 90)
- `src/aeo/orchestrate/workflow.py` — LangGraph DAG definition
- `src/aeo/orchestrate/checkpoints.py` — `AsyncSqliteSaver` location convention
- `src/aeo/observe/budget.py` — daily LLM kill switch
- `src/aeo/utils/http.py`, `src/aeo/utils/retry.py` — any external HTTP from web layer
- `config/models.dev.yaml` — demo-mode cheap-model profile

## Verification

When Phase 10 ships and this plan is executed:

1. **Local dev**: `aeo serve` boots FastAPI on `:8080`; `cd frontend && pnpm dev` boots Next.js on `:3000`. Submit a fixture URL from `tests/fixtures/sites/wordpress/` → SSE progress streams → final report renders → PDF downloads. End-to-end works without containers.
2. **Container parity**: `docker build -t aeo-web . && docker run -p 8080:8080 -e ANTHROPIC_API_KEY=... -e AEO_DEMO_TOKEN=test aeo-web` reproduces (1), including a real Playwright crawl. Confirms COS will run the same image identically.
3. **Bootstrap**: `bash infra/bootstrap.sh` (or manual gcloud commands) creates the `ovation-ai` project, VM, Artifact Registry, Workload Identity Federation, and Secret Manager entries. Re-running is idempotent (no-op when resources already exist).
4. **CI**: open a throwaway PR — `ci.yml` runs tests + lint and goes green. Merge to `main` — `backend-deploy.yml` builds, pushes to Artifact Registry, updates the VM container, and the `/healthz` smoke test passes.
5. **Auth flow**: visit the Vercel URL incognito → bounced to Google sign-in. Sign in with a Workspace account → land on the audit form. Sign in with a personal `@gmail.com` → rejected by the `hd` check. Sign out and back in → session persists per `NEXTAUTH_SECRET`.
6. **Backend gate**: `curl https://api.<domain>/healthz` → 401 (missing token). `curl -H "Authorization: Bearer $AEO_DEMO_TOKEN" https://api.<domain>/healthz` → 200.
7. **End-to-end**: signed-in user submits a real customer site → SSE events stream node-by-node → final report renders → PDF downloads. No errors in Caddy/FastAPI/Chromium logs.
8. **Worker-restart recovery**: start a long audit, `gcloud compute instances reset aeo-web-vm --zone=us-central1-a` mid-run, click "Resume" in UI → run completes from last checkpoint via existing `resume_run` path.
9. **Budget kill switch**: set daily LLM budget to `$0.01` in Secret Manager (or env), submit an audit → API returns a clean 429-style error once the cap is hit. No silent overspend.
10. **Cost check**: after one week of internal use, `gcloud billing` projection for `ovation-ai` is < $10/mo. Vercel hobby tier still applies.
