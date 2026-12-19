# OpsFlow

Full-stack expense and approval workflow built with **FastAPI**, **SQLAlchemy (SQLite)**, **JWT auth**, and a **single-file React/HTML UI**.

## Key Features
- **Role-Based Access Control (RBAC):** Public `/auth/register` always creates `employee` accounts; `PATCH /users/{id}/role` allows managers to promote/demote users (with a guard against removing the last manager).
- **Separation of Duties:** Managers cannot approve or reject their own expenses (`403 Forbidden`).
- **Multi-Currency Snapshots:** Stores original `amount` + `currency` (`USD`, `INR`, `GBP`, `JPY`, `CNY`, `EUR`) alongside `base_currency`, `fx_rate_used`, and `amount_in_base` (static fallback rates).
- **Audit Trails & CSV Export:** Every submission and decision writes an immutable `AuditLog` entry; filtered expenses export to CSV.

## Local Quickstart
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example ..\.env
python -m uvicorn main:app --reload
