# Hush Ticketing — IT Support Ticketing System

A web-based IT Support Ticketing System for reporting IT issues, assigning and
tracking support work, enforcing SLAs, and resolving tickets end to end.

See `IT_Support_Ticketing_System_SRS.pdf` in the repository root for the full
functional and non-functional requirements.

## MVP Features

- **Authentication & roles** — JWT login/registration with `end_user`, `agent`
  and `admin` roles, enforced in the API and reflected in the UI.
- **Tickets** — create, search/filter/paginate, detail view, priority and
  category updates, SLA due dates, agent claim/assignment, lifecycle actions
  (`open → in_progress → pending → resolved → closed`), requester confirmation,
  reopen within 48 hours, automatic close after 48 hours resolved, and
  satisfaction ratings.
- **Collaboration** — public comment threads, staff-only internal notes, and
  file attachments (images, PDF, TXT, LOG up to 10 MB) uploaded via multipart
  form and stored on local disk.
- **History & notifications** — immutable ticket history and in-app
  notifications with an unread badge, mark-read and mark-all-read actions.
- **Admin** — user management (create, change roles, activate/deactivate),
  categories, SLA policies and reports (JSON + CSV export).
- **Frontend** — React + TypeScript + Vite single-page app for all of the
  above, with role-aware navigation and dashboards.

## Team Assignments

- Frontend (`frontend/`): Mulasi, Macpride, Besca
- Backend (`backend/`): Backend Team

## Project Structure

```text
Hush-Ticketing/
├── backend/
│   ├── main.py              # FastAPI app: routers, /uploads static mount, CORS
│   ├── controllers/         # HTTP adapters; own commit/rollback boundaries
│   ├── services/            # Business logic (framework-agnostic, stdlib-only)
│   ├── repositories/        # SQL access (SQLAlchemy Core, psycopg v3)
│   ├── routes/              # FastAPI routers and Pydantic request schemas
│   ├── db/
│   │   ├── database.py      # Engine/session, loads .env
│   │   ├── migrate.py       # Applies db/migrations/*.sql
│   │   ├── set_role.py      # CLI helper to promote the first admin
│   │   └── migrations/      # 001 schema, 002 seed categories & SLA policies
│   ├── tests/               # unittest suite (services + controllers)
│   ├── uploads/             # Local attachment storage (gitignored)
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── api.ts           # Fetch client, token/session storage, uploads
    │   ├── auth.tsx         # Auth context (login, register, refresh, logout)
    │   ├── types.ts         # Shared API types
    │   ├── ui.tsx           # Routing, formatting and shared UI components
    │   ├── pages/           # Auth, Dashboard, Tickets, New Ticket, Ticket
    │   │                    # Detail, Notifications, Admin Users/Catalog/Reports
    │   ├── App.tsx          # App shell, sidebar navigation, route switch
    │   └── index.css
    ├── vite.config.ts       # Dev server proxy for /api and /uploads
    └── package.json
```

## Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL 14+ (local instance or hosted, e.g. Supabase)
- Node.js 20.19+ (or 22+) and npm
- Git

### 1. Clone the Repository

```powershell
git clone https://github.com/chisomobanja/Hush-Ticketing.git
cd Hush-Ticketing
```

### 2. Environment Variables

Copy `.env.example` to `backend/.env` (the repository-root `.env` is also
read) and fill in your values:

- `DATABASE_URL` — SQLAlchemy URL using the psycopg v3 driver, e.g.
  `postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres?sslmode=require`.
  Alternatively set `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`.
- `JWT_SECRET` — a long random string used to sign access tokens. Generate
  one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `CORS_ORIGINS` — optional comma-separated list of allowed browser origins.
  Defaults to `http://localhost:5173,http://127.0.0.1:5173`.

```powershell
Copy-Item .env.example backend\.env
```

`.env` files are gitignored — never commit real credentials or secrets.

### 3. Backend Setup (Python + PostgreSQL)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python db/migrate.py              # applies migrations + seed data (categories, SLA policies)
uvicorn main:app --reload --port 8000
```

- API base URL: <http://localhost:8000>
- Interactive docs (Swagger UI): <http://localhost:8000/docs>
- Health check: <http://localhost:8000/api/health> (also `/health`)

`python db/migrate.py` is idempotent: it records applied files in
`schema_migrations` and skips them on later runs.

### 4. Create the First Administrator

Self-registration in the UI always creates an `end_user` account (public
registration must not grant staff access). Register your account in the app,
then promote it from another terminal with the backend virtual environment
active:

```powershell
cd backend
.venv\Scripts\python.exe db\set_role.py --list
.venv\Scripts\python.exe db\set_role.py you@example.com admin
```

Use `agent` for support staff. Reload the app after changing a role so the UI
picks up the new permissions. Additional users (any role) can then be created
from **Administration → Users**.

### 5. Frontend Setup (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. During development the Vite server proxies
`/api` and `/uploads` to `http://localhost:8000`, so no frontend `.env` is
required. To point the UI at a different backend, copy
`frontend/.env.example` to `frontend/.env` and set `VITE_API_URL`.

Production build:

```powershell
npm run build        # outputs to frontend/dist
```

## API Overview

All endpoints except register/login require `Authorization: Bearer <token>`.
Domain errors map to HTTP `400` (validation), `401` (unauthenticated),
`403` (permission), `404` (not found), `409` (invalid transition/conflict).

| Area | Endpoint | Notes |
| --- | --- | --- |
| Auth | `POST /api/auth/register` | Public; always creates an `end_user` |
| Auth | `POST /api/auth/login` | Returns `access_token` + user |
| Auth | `GET /api/auth/me` | Current profile |
| Tickets | `POST /api/tickets` | Create ticket (requester = caller) |
| Tickets | `GET /api/tickets` | Filters: `search`, `status`, `priority`, `category_id`, `assigned_agent_id`, `date_from`, `date_to`, `page`, `page_size` |
| Tickets | `GET /api/tickets/{id}` | Role-based visibility enforced |
| Tickets | `PATCH /api/tickets/{id}` | Update `priority` / `category_id` (agent/admin) |
| Tickets | `GET /api/tickets/{id}/actions` | Permission-aware available lifecycle actions |
| Tickets | `POST /api/tickets/{id}/claim` | Agent claims an open ticket |
| Tickets | `POST /api/tickets/{id}/assign` | Admin assigns/reassigns an agent |
| Tickets | `PATCH /api/tickets/{id}/status` | `in_progress` / `pending` transitions |
| Tickets | `POST /api/tickets/{id}/resolve` | Agent resolves ticket |
| Tickets | `POST /api/tickets/{id}/close` | Agent/admin closes a resolved ticket |
| Tickets | `POST /api/tickets/{id}/confirm-resolution` | Requester confirms fix and closes |
| Tickets | `POST /api/tickets/{id}/reopen` | Reopen a resolved ticket within 48h of resolution |
| Tickets | `POST /api/tickets/{id}/rate` | Requester rates a closed ticket (1–5 + feedback) |
| Tickets | `POST /api/tickets/auto-close` | Admin-only trigger for 48h auto-close job |
| History | `GET /api/tickets/{id}/history` | Paginated, includes actor names |
| Comments | `GET`/`POST /api/tickets/{id}/comments` | Public replies + staff internal notes |
| Attachments | `GET /api/tickets/{id}/attachments` | Visibility filtered for requesters |
| Attachments | `POST /api/tickets/{id}/attachments` | Multipart `file`, optional `comment_id` |
| Attachments | `GET /uploads/{stored_name}` | Served static files |
| Notifications | `GET /api/notifications` | `unread_only`, pagination |
| Notifications | `GET /api/notifications/unread-count` | Badge count |
| Notifications | `POST /api/notifications/{id}/read` | Owner only |
| Notifications | `POST /api/notifications/read-all` | Mark all as read |
| Catalog | `GET /api/categories` | `active_only`; requesters only see active |
| Catalog | `POST /api/categories`, `PATCH /api/categories/{id}` | Admin only |
| Catalog | `GET /api/sla-policies` | Agent/admin |
| Catalog | `PUT /api/sla-policies/{priority}` | Admin only upsert |
| Users | `GET /api/users` | Admin only; filters `role`, `is_active` |
| Users | `POST /api/users` | Admin only; create any role |
| Users | `GET /api/users/{id}` | Admin or self |
| Users | `PATCH /api/users/{id}` | Admin only; role / activation (self-guards apply) |
| Dashboards | `GET /api/dashboard/end-user` | Counts for caller's tickets |
| Dashboards | `GET /api/dashboard/agent` | Queue metrics (agent/admin) |
| Reports | `GET /api/reports/admin` | Admin only; optional `date_from`, `date_to` |
| Reports | `GET /api/reports/admin/export` | Admin only; CSV download |
| Health | `GET /api/health` | Public status check |

## Attachments

- Accepted types: `.jpg`, `.jpeg`, `.png`, `.gif`, `.webp`, `.bmp`, `.pdf`,
  `.txt`, `.log` — max 10 MB each.
- Files are stored on local disk under `backend/uploads/` (created on startup,
  gitignored) with generated names and served at `/uploads/<stored_name>`.
- Metadata lives in `ticket_attachments`; validation failures delete any
  written bytes and roll back the transaction.
- Attachments linked to an internal comment are hidden from requesters.

## Auto-Close (48 Hours)

The auto-close rule is exposed as `POST /api/tickets/auto-close` (admin token
required). It closes every ticket that has been `resolved` for more than 48
hours, recording history and sending a notification to the requester. There
is no in-process scheduler; trigger it from Windows Task Scheduler, cron, or
manually, for example:

```powershell
curl -X POST http://localhost:8000/api/tickets/auto-close -H "Authorization: Bearer <admin-token>"
```

## Tests

Backend (standard library `unittest`, no database required — repositories are
in-memory fakes):

```powershell
cd backend
.venv\Scripts\python.exe -m unittest discover -s tests -t . -p "test_*.py"
```

Frontend type-check and production build:

```powershell
cd frontend
npm run build
```

## Git Workflow

- Do not push directly to `main` once feature work starts — create a branch
  for your feature (e.g. `feature/auth`, `feature/ticket-crud`,
  `frontend/dashboard`).
- Announce the feature you are claiming in the team chat so nobody duplicates
  work.
