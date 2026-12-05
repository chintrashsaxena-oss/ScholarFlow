# ScholarFlow — Digital Scholarship Distribution & Approval Platform

**Tagline:** *Every Scholarship. One Transparent Digital Journey.*

ScholarFlow digitizes the complete scholarship distribution lifecycle—reusable student profiles ("Apply Once"), scheme discovery, rule-based eligibility & duplicate pre-checks, document uploads, role-based Institute Verification, Department Approval & Sanction, Payment Batch / UTR tracking, immutable-style audit logs, grievance tickets, and CSV reporting.

## Tech Stack

- **Backend:** Python, FastAPI, Pydantic, Uvicorn
- **Database:** SQL (SQLAlchemy ORM + `backend/schema.sql`; SQLite locally, PostgreSQL via `DATABASE_URL` in production)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Deployment Ready:** Render (`render.yaml`) & Vercel (`vercel.json`)

## Project Structure

```text
ScholarFlow/
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI endpoints + static SPA mount
│   │   ├── models.py       # SQLAlchemy SQL tables
│   │   ├── schemas.py      # Pydantic request/response models
│   │   ├── workflow.py     # Eligibility pre-checks, duplicate detection, audit logs
│   │   ├── security.py     # PBKDF2 hashing & HMAC-SHA256 bearer tokens
│   │   ├── seed.py         # Demo accounts, schemes & sample lifecycle data
│   │   ├── database.py     # SQLAlchemy engine & session setup
│   │   └── config.py       # Environment configuration
│   ├── tests/
│   │   └── test_api.py     # End-to-end API workflow tests
│   ├── schema.sql          # Relational SQL DDL reference
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── config.js           # API base URL switch for Vercel + Render split deploy
│   ├── css/styles.css
│   └── js/app.js
├── render.yaml             # Render full-stack Blueprint (FastAPI + PostgreSQL)
├── vercel.json             # Vercel static frontend config (Root Directory: frontend)
└── .gitignore
```

## Run Locally

```powershell
cd C:\Users\jmd\OneDrive\Desktop\ScholarFlow
python -m pip install -r backend\requirements.txt
uvicorn app.main:app --app-dir backend --reload --port 8000
```

Open **http://localhost:8000** in your browser.

### Demo Accounts (Password: `demo1234`)

| Role | Email |
|---|---|
| Student | `student@scholarflow.in` |
| Institute Verifier | `verifier@scholarflow.in` |
| Department Approver | `approver@scholarflow.in` |
| Platform Admin | `admin@scholarflow.in` |

## Run Tests

```powershell
python -m pytest backend\tests -v
```

## Push to GitHub

1. Create a new empty repository on GitHub (e.g., `ScholarFlow`).
2. Run inside `C:\Users\jmd\OneDrive\Desktop\ScholarFlow`:
   ```powershell
   git branch -M main
   git remote add origin https://github.com/<your-username>/ScholarFlow.git
   git push -u origin main
   ```

## Deploy

### Option A: Render (Full Stack: FastAPI + Frontend + PostgreSQL)
1. Push this repo to GitHub.
2. In Render Dashboard, choose **New + -> Blueprint**, select your `ScholarFlow` repo.
3. Render reads `render.yaml`, provisions the `scholarflow-db` PostgreSQL database and `scholarflow` web service automatically.

### Option B: Vercel (Frontend) + Render (Backend API)
1. Deploy the backend on Render (using `render.yaml`).
2. Copy your Render service URL (e.g., `https://scholarflow.onrender.com`) into `frontend/config.js`:
   ```js
   window.SCHOLARFLOW_API_URL = "https://scholarflow.onrender.com";
   ```
3. In Vercel, import the GitHub repo and set **Root Directory** to `frontend`.
