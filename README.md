# SupportIQ — AI-Powered Customer Support Platform with RAG & Guardrails

**"Intelligent Support. Trusted Answers. Human When It Matters."**

SupportIQ is a full-stack AI customer support SaaS platform built with **Next.js (TypeScript + Tailwind CSS)**, **FastAPI (Python)**, **PostgreSQL (Supabase / Alembic)**, and **ChromaDB**. It provides verified email authentication, role-based access control, knowledge-base document ingestion (PDF, DOCX, TXT), semantic RAG retrieval with verifiable source citations, layered input/output guardrails, human support ticket escalation, and a dedicated administrator console.

---

## Architecture Overview

```
supportiq/
├── frontend/                 # Next.js App Router (Public, Auth, Customer & Admin Dashboards)
│   ├── app/                  # All 21+ public, auth, customer, and admin routes
│   ├── components/           # Shared UI components (Navbar, Footer, DashboardShell, BrandLogo)
│   ├── hooks/                # AuthContext provider & session management
│   ├── services/             # Cookie/CSRF-aware API fetch client with refresh rotation
│   └── types/                # Shared TypeScript interfaces
├── backend/                  # FastAPI REST API + RAG + Guardrails + Auth
│   ├── alembic/              # Database schema migrations
│   ├── app/
│   │   ├── config.py         # Strict environment configuration & Credential checks
│   │   ├── database/         # SQLAlchemy engine & sessions
│   │   ├── models/           # Relational ORM entities
│   │   ├── schemas/          # Pydantic request/response contracts
│   │   ├── security/         # Argon2id hashing, JWT, opaque token hashing, CSRF, rate limiter
│   │   ├── services/         # Auth, SMTP email, Document ingestion, Tickets, Audit logging
│   │   ├── rag/              # Loaders (PDF/DOCX/TXT), cleaner, chunker, embeddings, ChromaDB, LLM
│   │   ├── guardrails/       # Input (injection/privacy/unsafe/off-topic) & output guardrails
│   │   └── routes/           # REST API routers + OpenAPI Swagger UI (/docs)
│   ├── scripts/
│   │   └── create_admin.py   # CLI to provision administrator accounts securely
│   └── tests/                # Pytest suite (Auth, RAG, 20 normal + 20 adversarial eval, Handoff)
├── data/sample_documents/    # Sample company policy documents for initial knowledge base seeding
├── docker-compose.yml        # Full local stack (PostgreSQL + FastAPI + Next.js)
└── .env.example              # Required environment variable placeholders
```

---

## Required Environment Variables

Copy `.env.example` to `.env` in `supportiq/` (or `supportiq/backend/.env`) and configure:

| Variable | Description |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string (e.g. Supabase pooler/direct Postgres URI) |
| `JWT_SECRET_KEY` | Random secret >= 32 chars (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `LLM_PROVIDER` | `openai` or `anthropic` |
| `OPENAI_API_KEY` | Required when `LLM_PROVIDER=openai` or using `text-embedding-3-small` |
| `ANTHROPIC_API_KEY` | Required when `LLM_PROVIDER=anthropic` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` (OpenAI) or `all-MiniLM-L6-v2` (local ONNX) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM` | Required for real email verification, password reset, and support notifications |
| `FRONTEND_URL`, `BACKEND_URL`, `CORS_ORIGINS` | Public URLs for CORS and verification/reset links |
| `CHROMA_PERSIST_DIRECTORY` | Persistent path for ChromaDB vector data |

The backend raises clear `ConfigurationError` (HTTP `503`) responses if required credentials (database, JWT secret, LLM keys, or SMTP credentials) are missing.

---

## Local Development Setup

### 1. Backend (FastAPI + Python 3.12)

```bash
cd supportiq/backend
# Create virtual environment and install dependencies
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.txt

# Apply Alembic migrations against your PostgreSQL database
.venv/Scripts/python.exe -m alembic upgrade head

# Provision an administrator account (public signup creates customers only)
.venv/Scripts/python.exe -m scripts.create_admin --name "Support Admin" --email admin@yourdomain.com

# Run FastAPI backend (Swagger UI available at http://localhost:8000/docs)
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Next.js)

```bash
cd supportiq/frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. Running Automated Backend Tests (pytest)

```bash
cd supportiq/backend
.venv/Scripts/python.exe -m pytest -v
```

---

## Production Deployment

- **Frontend (Vercel):** Deploy `supportiq/frontend` to Vercel and set `NEXT_PUBLIC_API_URL` in **Project Settings → Environment Variables** (Production & Preview) to your deployed FastAPI backend URL (no trailing slash), then redeploy.
- **Backend (Vercel FastAPI, Render, or Railway):**
  - **Vercel FastAPI:** Deploy `supportiq/backend` as a Vercel project (`framework: fastapi`). `supportiq/backend/app/config.py` automatically uses `/tmp/chroma_db` and `/tmp/uploads` on Vercel, and `backend/.python-version` pins `3.12`. Set `APP_ENV=production`, `COOKIE_SECURE=true`, `FRONTEND_URL`, `BACKEND_URL`, `CORS_ORIGINS`, `CORS_ORIGIN_REGEX=https://.*\.vercel\.app`, `JWT_SECRET_KEY`, `DATABASE_URL` (Supabase Pooler URI), `OPENAI_API_KEY` (or `ANTHROPIC_API_KEY`), and `SMTP_*` variables (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`).
  - **Render / Railway:** Deploy `supportiq/backend` using `render.yaml`, `backend/Dockerfile`, or `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Attach a persistent disk volume for `CHROMA_PERSIST_DIRECTORY` and `UPLOAD_STORAGE_DIRECTORY`.
- **Database (Managed PostgreSQL / Supabase):** Use the Supabase Pooler connection URI for `DATABASE_URL` and run `alembic upgrade head`. Row-Level Security (RLS) is enabled across all `public` tables to prevent unauthorized PostgREST Data API access.
