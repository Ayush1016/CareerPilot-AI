# CareerPilot AI

**CareerPilot AI** is an AI-powered career engineering and interview preparation platform built with **FastAPI**, **React + TypeScript**, **LangChain + OpenRouter**, **PyMuPDF / python-docx**, and **SQLAlchemy (SQLite / PostgreSQL-ready)**.

---

## Core MVP Modules

1. **Dashboard Overview**
   - Live database-backed metrics across resume audits, ATS checks, content rewrites, job compatibility scores, interview readiness, and tracked applications.
   - Resume analysis history, interview completion tracker, application stage pipeline, and unified recent activity feed.
2. **Resume Analyzer**
   - Upload **PDF** and **DOCX** resumes (up to 10 MB, validated on client and server).
   - Extract and inspect full document text using `PyMuPDF` and `python-docx`.
   - Generate structured OpenRouter AI audits covering categorized skills, work experience, projects, education, overall score, strengths, weaknesses, and recommendations.
3. **ATS Compatibility Analyzer**
   - Compare any saved or newly uploaded resume against a **pasted** or **uploaded** (`.pdf`, `.docx`, `.txt`) job description.
   - Combines lexical token pre-scanning with structured LLM evaluation to report ATS score, keyword coverage percentage, matched keywords, missing keywords/skills, parseability findings, and recommendations.
4. **AI Resume Improver**
   - Dedicated modes for **Professional Summary**, **Experience Bullet Points**, and **Project Descriptions**.
   - Enforces factual accuracy guardrails (never invents employers, credentials, or fake metrics; inserts explicit `[X%]` / `[N+]` placeholders where real metrics can be added).
   - Includes primary rewrite, concise alternative version, key changes log, and one-click clipboard copy.
5. **Job Matching & Skill Gap Matrix**
   - Multi-dimensional compatibility scoring (Overall, Technical Fit, Experience Fit, Education Fit).
   - Detailed skill gap matrix filterable by priority (`Critical`, `Important`, `Nice-to-Have`) plus one-click **Save to Application Tracker**.
6. **AI Interview Preparation**
   - Generates tailored **Technical** and **HR / Behavioral** interview loops from your resume and target job description.
   - Interactive answer submission with live AI scoring (0–100), constructive feedback, strengths, areas to improve, and toggleable suggested model answers.
7. **Smart Application Tracker**
   - Full 8-stage career CRM (`Discovered`, `Shortlisted`, `Ready to Apply`, `Applied`, `Assessment`, `Interview`, `Rejected`, `Offer Received`) tracking platform, match score, tailored resume version used, interview stage, applied date, follow-up date, notes, and live conversion analytics.
8. **Autonomous AI Job Hunter**
   - **Resume-Driven Automatic Discovery**: Extracts skills, experience, projects, education, and suitable job titles (`ResumeProfileService`) and queries legitimate public feeds (Remotive, Arbeitnow, The Muse), public ATS feeds (Greenhouse, Lever), and optional credentialed partner APIs (Adzuna, LinkedIn Partner API, Naukri Partner API) + manual LinkedIn/Naukri/portal URL importer (`JobSourceService`).
   - **Deduplication & Date Integrity**: Canonicalizes URLs, fingerprints `(company, role, location)` (`JobDeduplicationService`), and strictly separates **Posted Date** (`posted_at`) from **Discovered Date** (`discovered_at`).
   - **12-Filter Latest Job Search**: Filter by `24h` / `3d` / `7d` / `30d`, location, Remote/Hybrid/On-site, experience range, minimum salary, company, employment type, role, platform, and minimum match %, sorted by latest posting date, match score, or experience.
   - **Transparent 5-Factor Weighted Matching & 3-Category Keyword Intelligence**: Deterministic weighted formula (40% Mandatory Skills, 15% Preferred/Keywords, 20% Experience, 15% Responsibilities & Projects, 10% Education) plus Existing Keywords (A), Missing Keywords with placement & project guidance (B), and Legitimate Recommended Keywords (C).
   - **AI Resume Tailoring & PDF/DOCX Export**: Generates job-specific tailored resumes + cover letters while keeping the original resume untouched, with side-by-side comparison and downloadable **PDF** and **DOCX** exports (`ResumeTailoringService`).
   - **Dual-Mode Application Automation**: Mode A (Manual / Assisted form-fill fields, screening Q&A, cover letter, portal launch & tracker sync) and Mode B (Authorized Auto-Apply with explicit user authorization gate and confirmation receipt verification—never storing LinkedIn/Naukri passwords or bypassing anti-bot protections).

---

## Project Structure

```text
CareerPilot/
├── README.md
├── sample_data/               # Ready-to-use sample PDF/DOCX resumes & JD for local testing
├── backend/
│   ├── .env.example           # Backend environment template
│   ├── requirements.txt       # Python dependencies
│   ├── app/
│   │   ├── main.py            # FastAPI entrypoint & CORS middleware
│   │   ├── config.py          # Dynamic .env settings loader
│   │   ├── db/
│   │   │   ├── database.py    # SQLAlchemy 2.0 engine (SQLite default, Postgres-ready)
│   │   │   ├── models.py      # ORM models
│   │   │   └── repository.py  # Clean data-access layer
│   │   ├── schemas/
│   │   │   └── models.py      # Pydantic v2 API & structured LLM schemas
│   │   ├── services/
│   │   │   ├── document_parser.py # PyMuPDF & python-docx extraction + validation
│   │   │   └── ai_service.py      # LangChain + OpenRouter structured orchestration
│   │   └── routers/           # Modular REST API routers
│   └── tests/
│       └── test_api.py        # Pytest test suite
└── frontend/
    ├── .env.example           # Frontend environment template
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── components/        # Reusable UI components (ScoreRing, ResumePicker, ConfigModal, ErrorBanner)
        ├── pages/             # Landing page + 7 SaaS workspaces
        ├── services/api.ts    # Typed REST API client
        ├── styles/global.css  # Executive SaaS design system
        └── types/index.ts     # Shared TypeScript interfaces
```

---

## Environment Variables

### Backend (`backend/.env`)

Copy `backend/.env.example` to `backend/.env`:

```env
OPENROUTER_API_KEY=sk-or-v1-your-key-here
OPENROUTER_MODEL=openai/gpt-4o-mini
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
APP_SITE_URL=http://localhost:5173
APP_TITLE=CareerPilot AI
DATABASE_URL=sqlite:///./careerpilot.db
MAX_UPLOAD_SIZE_MB=10
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000
```

> **Note on Missing API Key:** CareerPilot AI never returns fake AI scores or dummy LLM text. If `OPENROUTER_API_KEY` is blank, document uploads/text extraction, dashboard metrics, and the Application Tracker continue to work normally, while AI endpoints display a clear configuration prompt instructing you to set `OPENROUTER_API_KEY` in `backend/.env`. Changes to `backend/.env` are detected automatically without restarting the backend.

### Frontend (`frontend/.env` — optional)

Defaults to `http://localhost:8765` automatically. Copy `frontend/.env.example` to `frontend/.env` if running the backend on a custom URL:

```env
VITE_API_BASE_URL=http://localhost:8765
```

---

## Local Startup Instructions (Windows PowerShell)

### 1. Start the Backend (Terminal 1)

```powershell
cd d:\CareerPilot\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload
```

*(Or directly without activating the venv: `d:\CareerPilot\backend\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8765 --reload`)*

### 2. Start the Frontend (Terminal 2)

```powershell
cd d:\CareerPilot\frontend
npm run dev
```

### 3. Local URLs

- **Frontend Application:** http://localhost:5174
- **Backend API Base URL:** http://localhost:8765
- **Interactive Swagger API Docs:** http://localhost:8765/docs
- **Health & Config Diagnostics:** http://localhost:8765/api/config/status

---

## Running Automated Tests

```powershell
# Backend Pytest Suite
cd d:\CareerPilot\backend
.\.venv\Scripts\pytest.exe -v

# Frontend Vitest Suite
cd d:\CareerPilot\frontend
npm test
```

---

## Troubleshooting

- **"OpenRouter API Key Required" Banner Appears:**
  Open `d:\CareerPilot\backend\.env`, paste a valid key from https://openrouter.ai/keys into `OPENROUTER_API_KEY=...`, save the file, and click **Re-check Status** in the top-right **Configure OpenRouter** modal.
- **"Cannot connect to CareerPilot backend at http://localhost:8000":**
  Verify the FastAPI server is running on port `8000` and that `CORS_ORIGINS` in `backend/.env` includes `http://localhost:5173`.
- **"Insufficient readable text extracted from the document":**
  Ensure your uploaded PDF is a text-based PDF rather than a scanned photograph/image without embedded text, and is under `10 MB`.
- **Port Already in Use:**
  Stop any existing process using port `8000` or `5173`, or override the port (`--port 8001` and `VITE_API_BASE_URL=http://localhost:8001`).
