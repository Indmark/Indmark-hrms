# VetanAI HRMS (Indmark Group)

VetanAI is the AI-first HRMS platform; this repository is the Indmark Group deployment.

```
Indmark-hrms/
├── backend/            FastAPI (Python 3.12)
│   ├── app/
│   │   ├── main.py             app factory, CORS, routers, static uploads
│   │   ├── core/               settings, security (JWT, roles), RBAC, errors, helpers
│   │   ├── api/routes/         one module per area: auth, employees, attendance, payroll, ...
│   │   ├── repositories/       data access over the in-memory store
│   │   ├── services/           payslip + PDF, daily wages, offer letter, geofence, mailer, ...
│   │   └── db/                 store, persistence (JSON file + optional MongoDB), migrations
│   │       └── data/           imported masters: shift roster, weekly offs, attendance register
│   ├── data/hrms_store.json    the data file
│   └── requirements.txt
├── frontend/           React 19 + Tailwind 4 (Vite)
│   └── src/            pages, components, services (API client), types
├── .env                shared settings for both (not committed)
└── .env.example        template for .env
```

## Settings

One `.env` file at the repository root serves both apps. Copy `.env.example` to `.env` and fill it in.
The backend reads all of it. Vite only passes `VITE_*` values to browser code, so keys and secrets stay on the server.

## Run locally

Backend (port 8000):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/api/docs

Frontend (port 3000; `/api` and `/uploads` are proxied to the backend):

```powershell
cd frontend
npm install        # or: bun install
npm run dev
```

Open http://localhost:3000. Set `VITE_BACKEND_URL` in `.env` if the backend runs elsewhere.

## Deploy on Vercel

One Vercel project hosts both apps (`vercel.json`):

- the React build from `frontend/` is the website;
- `/api/*` and `/uploads/*` go to `api/index.py`, which runs the FastAPI backend as a serverless function.

In the Vercel project settings, keep **Root Directory** empty (the repository root); the framework preset can stay "Other".
Under **Environment Variables** set at least:

| Variable | Value |
|---|---|
| `MONGODB_URI` | MongoDB Atlas connection string. **Required**: a Vercel function's disk is wiped, so without it every change is lost. In Atlas, allow access from anywhere (0.0.0.0/0). |
| `APP_ENV` | `production` |
| `JWT_SECRET` | a random value of 32+ characters (`openssl rand -hex 32`) |
| `APP_URL` | the site address, e.g. `https://indmark-hrms.vercel.app` (defaults to the Vercel production URL) |

Plus the mail and `GEMINI_API_KEY` values if used. Vercel accepts uploads up to 4.5 MB per request.

## Data

Everything is kept in `backend/data/hrms_store.json`. Set `MONGODB_URI` to mirror it to MongoDB as well.
On start-up the backend applies one-off imports (`app/db/migrations.py`): work locations, the shift roster,
weekly offs and the November 2026 attendance register. Imports only add missing records and never overwrite
values that were edited in the app.

## Salary slip

Monthly gross = annual salary / 12, split as on the Indmark slip:

| Component | Share of gross |
|---|---|
| Basic | 31.58% |
| DA | 10.53% |
| HRA | 4.21% |
| Others | 53.68% |

Each component is paid for paid days / working days (days in the month minus weekly offs).
Deductions: PF 12% of Basic + DA (capped at ₹15,000 wage), insurance ₹500, profession tax ₹200 (₹300 in February), MLWF ₹25 in June and December.
The PDF is at `GET /api/payroll/payslips/{id}/pdf`.

Daily-rated workers are paid from the wage register (`GET /api/payroll/wage-register`): day rate × paid days + OT hours at day rate / 8, less PF, ESI 0.75% and PT.
