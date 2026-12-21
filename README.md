# OpsFlow

Full-stack expense and approval workflow built with **FastAPI**, **SQLAlchemy (SQLite)**, **JWT auth**, and a **single-file React/HTML UI**.

- **Live Frontend (Netlify):** https://opsflow-html.netlify.app
- **Live Backend (Render):** https://opsflow-vhfj.onrender.com

## Key Features
- **Role-Based Access Control (RBAC):** Public `/auth/register` always creates `employee` accounts; `PATCH /users/{id}/role` allows managers to promote/demote users (with a guard against removing the last manager).
- **Approval Workflow:** Managers can approve or reject submitted expenses (`POST /expenses/{expense_id}/decision`) with optional comments.
- **Multi-Currency Snapshots:** Stores original `amount` + `currency` (`USD`, `INR`, `GBP`, `JPY`, `CNY`, `EUR`) alongside `base_currency`, `fx_rate_used`, and `amount_in_base` (static fallback rates).
- **Audit Trails & CSV Export:** Every submission and decision writes an immutable `AuditLog` entry; filtered expenses export to CSV (`GET /expenses/export`).

## API Endpoints
- `GET /health` — Health check and configured `BASE_CURRENCY`
- `POST /auth/register` | `POST /auth/login` | `GET /auth/me` — JWT auth
- `PATCH /users/{user_id}/role` — Manager role management
- `GET /expenses` | `POST /expenses` — List/filter or submit expenses
- `POST /expenses/{expense_id}/decision` — Manager approve/reject
- `GET /expenses/export` — Download filtered CSV
- `GET /summary` — Pending, approved, and rejected counts/totals in base currency

## Local Quickstart
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example ..\.env
python -m uvicorn main:app --reload
