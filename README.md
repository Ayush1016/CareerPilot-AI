# CareerPilot AI

**CareerPilot AI** is a full-stack AI career engineering, job discovery, and application tracking platform built with **FastAPI**, **React + TypeScript**, **LangChain + OpenRouter**, **SQLAlchemy**, **Neon PostgreSQL 18**, and **AWS Lambda + HTTP API Gateway v2**.

- **GitHub Repository:** https://github.com/Ayush1016/CareerPilot-AI
- **Live Production URL (Single-Origin HTTPS — Frontend + Backend):** https://maokw0po6h.execute-api.us-east-1.amazonaws.com
- **Live Backend API Base URL:** `https://maokw0po6h.execute-api.us-east-1.amazonaws.com/api`
- **Health Check:** https://maokw0po6h.execute-api.us-east-1.amazonaws.com/api/health

> **Hosting Note:** Both the React SPA (`/`, `/assets/*`) and FastAPI backend (`/api/*`) are currently served from the same HTTPS API Gateway HTTP API v2 endpoint (zero CORS errors). A private encrypted S3 bucket is synced on every deploy and ready for CloudFront OAC once AWS Support completes account verification for CloudFront.

---

## Problem Statement & Solution

Job seekers typically juggle disconnected tools to audit resumes, estimate ATS alignment, filter relevant roles across regions/currencies, tailor bullets truthfully, prepare for interviews, and track applications.

**CareerPilot AI** unifies these workflows with a strict **no-fabrication design**:
- **Deterministic scoring & verification** for resume quality, experience duration (date-verified with overlap deduplication), job-to-resume compatibility, and live FX currency conversion.
- **Structured LLM workflows** via OpenRouter + LangChain for qualitative feedback, rewriting, cover letters, RAG career chat, and interview coaching — returning explicit configuration errors when `OPENROUTER_API_KEY` is missing rather than fake responses.

---

## Key Features

- **Dashboard Overview:** Live database-backed metrics across analyzed resumes, ATS checks, matches, interview readiness, and application pipeline.
- **Resume Analyzer:** Upload PDF/DOCX (≤ 10 MB) via `PyMuPDF` and `python-docx`; inspect extracted text; calculate deterministic 8-category quality scores; generate structured AI audits; manage multiple resumes (preview, rename, set active, delete).
- **Autonomous AI Job Hunter:**
  - **India & Global Modes:** Routes backend queries separately for India (city filters, INR/LPA/monthly salary) and Global markets (country selector, original currency + live INR equivalent with FX date/provider).
  - **Authorized Sources:** Active public feeds — **Greenhouse**, **The Muse**, **Remotive**, **Arbeitnow**. Configurable ATS boards — **Lever**, **Ashby** (add/remove/toggle from the UI without code changes). Credential-gated — **Jooble**, **Adzuna**, **Naukri Partner**, **LinkedIn Partner**. Always-active manual job URL importer. (Foundit, Internshala, Shine, Apna, and Unstop have no public self-serve APIs and are reported honestly with zero scraping.)
  - **Deduplication & Freshness:** Canonical URL + SHA-256 `(company, title, location)` deduplication, `content_hash` update detection, multi-source attribution (`job_source_attributions`), and separate `posted_at`, `first_seen_at`, `last_updated_at`, `last_seen_at`, and `last_verified_at` timestamps with expiry detection.
  - **Resilience:** Shared HTTP helper with timeout, retry + exponential backoff, `401`/`403` (`access_denied`), `429` (`rate_limited` + `Retry-After`), malformed JSON rejection, and per-source health tracking.
- **ATS Compatibility Analyzer:** Compares resumes against pasted or uploaded JDs (`.pdf`, `.docx`, `.txt`) for keyword coverage, missing skills, and parseability improvements.
- **AI Resume Improver & Tailoring:** Factual rewriting for summaries, experience bullets, and project descriptions, plus job-specific tailored resumes with side-by-side comparison and **PDF / DOCX export**.
- **AI Interview Coach:** Role- and JD-specific Technical and HR/Behavioral questions, interactive answer evaluation, feedback, and suggested answers.
- **AI Career Assistant (RAG) & Career Intelligence:** Local TF-IDF retrieval over uploaded resumes and saved jobs, skill-gap roadmaps, company/salary/market intelligence, and scam-risk flags.
- **Smart Application Tracker:** 8-stage pipeline (`Discovered` → `Shortlisted` → `Ready to Apply` → `Applied` → `Assessment` → `Interview` → `Rejected` → `Offer Received`) with notes, follow-ups, and analytics.
- **Notifications, Scheduler & Audit Logs:** Deduplicated in-app alerts, quiet hours, digest preview, persistent `SchedulerState` with concurrency lock (`1h`/`3h`/`6h`/`12h`/`24h` interval), and audit logs.

---

## System Architecture

```mermaid
flowchart TD
    User["User Browser (Desktop / Mobile)"] --> APIGW["AWS API Gateway HTTP API v2 (HTTPS)"]
    APIGW --> Lambda["AWS Lambda Container (Python 3.13, x86_64, Mangum)"]
    Lambda --> SPA["Bundled React + TypeScript SPA (/ and /assets/*)"]
    Lambda --> API["FastAPI REST API (/api/*)"]
    API --> Neon["Neon PostgreSQL 18 (us-east-1, SSL)"]
    API --> OR["OpenRouter API (LangChain Structured LLM)"]
    API --> Jobs["Job Feeds (Greenhouse, The Muse, Remotive, Arbeitnow, Lever, Ashby, Jooble, Adzuna)"]
    API --> FX["Live FX Rates (open.er-api.com / Frankfurter)"]
    Lambda --> CW["CloudWatch Logs (14-day retention)"]
    EB["EventBridge Rule (rate 6h, Disabled Initially)"] -.-> Lambda
    CI["GitHub Actions (OIDC)"] --> SAM["AWS SAM Deploy"]
    CI --> S3["Private S3 Bucket (AES-256 Backup, CloudFront-Ready)"]
```

---

## Technology Stack

- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, `psycopg[binary]`, `httpx`, `PyMuPDF`, `python-docx`, `mangum`
- **AI:** OpenRouter API, LangChain (`langchain-core`, `langchain-openai`) structured JSON outputs
- **Frontend:** React 18, TypeScript, Vite, Lucide Icons, custom CSS design system (Dark Futuristic + Coastal Blue with Dark / Light / System themes)
- **Database:** SQLite (local dev default) · **Neon PostgreSQL 18** (production, SSL)
- **Cloud & CI/CD:** AWS Lambda (`x86_64` container), HTTP API Gateway v2, private S3, CloudWatch Logs (14-day retention), EventBridge (disabled), ECR, AWS SAM, GitHub Actions with OIDC (`CareerPilot-GitHub-Actions-Role`)

---

## OpenRouter AI Configuration & Cost Note

- **Environment variables:** `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` (default: `openai/gpt-4o-mini`), `OPENROUTER_BASE_URL` (`https://openrouter.ai/api/v1`).
- **No paid fallbacks:** `AIService` only invokes the configured `OPENROUTER_MODEL`.
- **Cost transparency:** `openai/gpt-4o-mini` is a low-cost paid model (`$0.15/1M` input, `$0.60/1M` output tokens). Deterministic features (Job Hunter, experience calculation, weighted matching, keyword intelligence, tracker, notifications) require **zero** AI calls. Set a spend cap in your OpenRouter dashboard to prevent unexpected usage.

---

## Resume Parsing & Job Matching Workflow

1. **Upload & Parse:** Validates file extension and size (≤ 10 MB), extracts text via `PyMuPDF` / `python-docx`.
2. **Experience Engine:** Extracts individual employment records with dates, separates full-time vs internship/freelance/part-time, deduplicates overlapping periods, and flags missing dates instead of inventing years.
3. **Resume Quality Score:** Deterministic 8-category scoring stored per resume ID.
4. **Job Discovery & Normalization:** Fetches from active sources, normalizes region/currency/work-mode, filters non-engineering roles, deduplicates across sources while preserving attribution, and tracks freshness separately from discovery dates.
5. **Weighted Matching:** Computes transparent compatibility scores (mandatory skills, preferred keywords, verified experience, responsibilities/projects, education) plus 3-category keyword intelligence.

---

## Neon PostgreSQL & AWS Deployment

- **Neon DB:** Serverless PostgreSQL 18 in `us-east-1` (`neondb`, SSL required). `backend/app/db/database.py` automatically normalizes `postgres://` and `postgresql://` URLs to `postgresql+psycopg://` for `psycopg` v3.
- **Cold-start schema init:** `backend/app/lambda_handler.py` calls `init_db()` on Lambda initialization because Mangum runs with `lifespan="off"`.
- **21 tables:** `resumes`, `resume_profiles`, `resume_analyses`, `ats_analyses`, `resume_improvements`, `job_matches`, `interview_sessions`, `interview_questions`, `discovered_jobs`, `discovered_job_evaluations`, `job_source_attributions`, `company_boards`, `scheduler_state`, `tailored_resumes`, `application_packages`, `job_applications`, `source_health`, `ingestion_runs`, `notifications`, `notification_preferences`, `audit_logs`.
- **AWS Stack (`careerpilot-ai-prod`, `us-east-1`):** Defined in [template.yaml](template.yaml). Estimated MVP cost is **~$0.00–$0.20/mo** (no EC2, no NAT Gateway, no paid RDS).

---

## GitHub Actions CI/CD

Workflow: [.github/workflows/deploy.yml](.github/workflows/deploy.yml) (triggered on push to `main` or manual `workflow_dispatch`):
1. Runs backend `pytest` suite (`36` tests) and frontend `tsc -b`, `vitest run`, and `vite build`.
2. Builds the single-origin frontend bundle (`VITE_API_BASE_URL="/"`) into `backend/static`.
3. Authenticates to AWS via **GitHub OIDC** (`CareerPilot-GitHub-Actions-Role`, no long-lived AWS keys).
4. Runs `sam build` and `sam deploy` for `careerpilot-ai-prod`.
5. Syncs backup frontend assets to the private S3 bucket with cache-control headers.
6. Runs post-deployment HTTPS smoke tests against `/api/health`, `/`, and `/api/job-hunter/sources`.

**Required GitHub Repository Secrets:** `AWS_GITHUB_DEPLOY_ROLE_ARN`, `DATABASE_URL`, `OPENROUTER_API_KEY`.

---

## Environment Variables (`.env.example`)

Copy `backend/.env.example` → `backend/.env` (never commit real secrets):

```env
OPENROUTER_API_KEY=
OPENROUTER_MODEL=openai/gpt-4o-mini
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
DATABASE_URL=sqlite:///./careerpilot.db
MAX_UPLOAD_SIZE_MB=10
CORS_ORIGINS=http://localhost:5174,http://127.0.0.1:5174

# Optional Authorized Job Platform Integrations
JOOBLE_API_KEY=
ADZUNA_APP_ID=
ADZUNA_API_KEY=
ADZUNA_COUNTRY=in
GREENHOUSE_BOARDS=
LEVER_SITES=
ASHBY_BOARDS=
NAUKRI_CLIENT_ID=
NAUKRI_API_KEY=
LINKEDIN_PARTNER_CLIENT_ID=
LINKEDIN_PARTNER_ACCESS_TOKEN=

# Optional Scheduler Defaults
JOB_SCHEDULER_ENABLED=false
JOB_REFRESH_INTERVAL_HOURS=6
JOB_EXPIRY_DAYS=30
RATE_LIMIT_PER_MINUTE=240
```

Frontend (`frontend/.env.example`):

```env
VITE_API_BASE_URL=http://localhost:8765
```

---

## Local Setup & Execution

### Backend (Terminal 1)

```powershell
cd d:\CareerPilot\backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8765 --reload
```

### Frontend (Terminal 2)

```powershell
cd d:\CareerPilot\frontend
npm install
npm run dev -- --port 5174
```

- **Local Frontend:** http://localhost:5174
- **Local Backend:** http://127.0.0.1:8765
- **Swagger API Docs:** http://127.0.0.1:8765/docs

---

## Key API Endpoints

| Area | Endpoint | Method |
| :--- | :--- | :--- |
| Health & Config | `/api/health`, `/api/config/status` | `GET` |
| Dashboard | `/api/dashboard/overview` | `GET` |
| Resumes | `/api/resumes`, `/api/resumes/upload`, `/api/resumes/{id}/analyze` | `GET`, `POST` |
| ATS & Match | `/api/ats/analyze`, `/api/job-match/analyze` | `POST` |
| Improver | `/api/improver/rewrite` | `POST` |
| Job Hunter | `/api/job-hunter/sources`, `/api/job-hunter/discover`, `/api/job-hunter/jobs`, `/api/job-hunter/jobs/manual` | `GET`, `POST` |
| Tailoring & Export | `/api/job-hunter/tailor`, `/api/job-hunter/tailored-resumes/{id}/export/pdf` | `POST`, `GET` |
| Company Boards | `/api/intelligence/boards`, `/api/intelligence/boards/{id}` | `GET`, `POST`, `PATCH`, `DELETE` |
| Scheduler & Alerts | `/api/intelligence/scheduler/status`, `/api/intelligence/scheduler/run`, `/api/intelligence/notifications` | `GET`, `POST`, `PUT` |
| Career Intel & RAG | `/api/intelligence/chat`, `/api/intelligence/skill-gaps`, `/api/intelligence/salaries` | `POST`, `GET` |
| Applications | `/api/applications`, `/api/applications/analytics` | `GET`, `POST`, `PATCH`, `DELETE` |

```bash
curl https://maokw0po6h.execute-api.us-east-1.amazonaws.com/api/health
curl https://maokw0po6h.execute-api.us-east-1.amazonaws.com/api/job-hunter/sources
```

---

## Testing & Verification

```powershell
# Backend unit & regression suite (36 tests)
cd d:\CareerPilot\backend
.\.venv\Scripts\pytest.exe -v

# Frontend TypeScript check, Vitest (3 tests), and production build
cd d:\CareerPilot\frontend
npx tsc -b
npm test -- --run
npm run build
```

---

## Known Limitations

- **CloudFront verification:** Account `158031729762` requires AWS Support verification before adding CloudFront distributions. Once verified, CloudFront OAC can be attached directly to the synced private S3 bucket.
- **Job sources without public APIs:** Foundit, Internshala, Shine, Apna, and Unstop do not offer self-serve REST APIs and are reported as unavailable (no scraping).
- **Email digest delivery:** Alerts and digest previews work in-app; SMTP email delivery is optional/unconfigured.
- **Screenshots:** Live production verification screenshots were captured locally during browser QA and are not committed to the repository.
