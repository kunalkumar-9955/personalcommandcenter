# Project Command Center

A production-grade personal project inventory dashboard that automatically discovers, syncs, and tracks all your projects — local, GitHub, and deployed.

## What it does

Open the dashboard and immediately know:

- How many projects you have in total
- Which are **LOCAL ONLY** (exist only on your machine)
- Which are **GITHUB ONLY** (pushed but not deployed)
- Which are **GITHUB + DEPLOYED** (live projects with URLs)
- Which are **NEEDS REVIEW** (ambiguous matches)
- The exact **GitHub repository name** for each project
- The **live deployment URL** for each deployed project
- The **deployment platform** (Vercel / Netlify / Render)

No manual entry. The system continuously auto-syncs from your local filesystem, GitHub API, and deployment provider APIs.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14, React, TypeScript, Tailwind CSS |
| Backend | Django 4.2, Django REST Framework |
| Database | PostgreSQL |
| Background Jobs | Celery + Redis |
| Real-time Updates | Django Channels (WebSockets) |
| Auth | JWT (simplejwt) + GitHub OAuth |

---

## Prerequisites

- Python 3.11+
- Node.js 20+
- PostgreSQL 15+
- Redis 7+

---

## Quick Setup

### 1. Clone and set up the backend

```powershell
cd backend

# Create virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Copy and configure .env
Copy-Item .env.example .env
# Edit .env with your values
```

### 2. Configure the database

Create the PostgreSQL database:
```sql
CREATE DATABASE project_command_center;
```

### 3. Run Django setup

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic --noinput
```

### 4. Start backend services

Terminal 1 — Django (ASGI with Daphne):
```powershell
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

Terminal 2 — Celery worker:
```powershell
celery -A config worker -l INFO -P solo
```

Terminal 3 — Celery beat (periodic tasks):
```powershell
celery -A config beat -l INFO
```

### 5. Set up the frontend

```powershell
cd frontend

# Install dependencies
npm install

# Copy env
Copy-Item .env.local.example .env.local

# Start dev server
npm run dev
```

### 6. Open the app

- **Dashboard**: http://localhost:3000
- **Admin Panel**: http://localhost:8000/admin/
- **API Docs**: http://localhost:8000/api/docs/

---

## First-Time Setup

1. Open http://localhost:3000/setup
2. Create your account
3. Add your local project directories (e.g., `D:\Projects`)
4. Connect GitHub via OAuth
5. Add Vercel/Netlify/Render API tokens (optional)
6. Run the initial scan

---

## Environment Variables

### Backend (.env)

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | Yes | Django secret key |
| `DEBUG` | No | True in development |
| `DB_NAME` | Yes | PostgreSQL database name |
| `DB_USER` | Yes | PostgreSQL username |
| `DB_PASSWORD` | Yes | PostgreSQL password |
| `REDIS_URL` | Yes | Redis connection URL |
| `GITHUB_CLIENT_ID` | For GitHub OAuth | GitHub OAuth App client ID |
| `GITHUB_CLIENT_SECRET` | For GitHub OAuth | GitHub OAuth App client secret |
| `GITHUB_WEBHOOK_SECRET` | For webhooks | Secret for GitHub webhook validation |

### Frontend (.env.local)

| Variable | Default | Description |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend API URL |
| `NEXT_PUBLIC_WS_URL` | `ws://localhost:8000` | WebSocket URL |

---

## GitHub OAuth App Setup

1. Go to https://github.com/settings/developers
2. Create a new OAuth App
3. Set Homepage URL: `http://localhost:3000`
4. Set Authorization callback URL: `http://localhost:8000/api/auth/github/callback/`
5. Copy Client ID and Client Secret to `.env`

---

## Webhook Configuration (Optional)

To receive real-time updates when you push code or deploy:

### GitHub Webhook
- URL: `http://your-server/api/webhooks/github/`
- Content type: `application/json`
- Events: Push, Repository

### Vercel Webhook
- URL: `http://your-server/api/webhooks/vercel/`
- Events: deployment, project

### Netlify Webhook
- URL: `http://your-server/api/webhooks/netlify/`
- Events: deploy_succeeded, deploy_failed

---

## Project Status Model

| Status | Meaning |
|---|---|
| `LOCAL ONLY` | Exists on disk, no GitHub repo detected |
| `GITHUB ONLY` | Has a GitHub repo, not deployed |
| `GITHUB + DEPLOYED` | Has GitHub repo AND active deployment |
| `NEEDS REVIEW` | System couldn't confidently determine state |
| `ARCHIVED` | Manually archived |

---

## Running Tests

```powershell
cd backend
pytest tests/ -v
```

---

## Admin Panel

Access at http://localhost:8000/admin/

The admin panel lets you:
- View all projects and their status
- Inspect sync jobs and errors
- Manage GitHub repository mappings
- View webhook events
- Configure system settings
- Audit logs

---

## Architecture

```
┌─────────────────────────────────────────┐
│            Next.js Frontend              │
│  Dashboard │ Projects │ Settings │ etc.  │
└──────────────────┬──────────────────────┘
                   │ REST API + WebSocket
┌──────────────────▼──────────────────────┐
│           Django Backend                 │
│  DRF APIs │ Channels │ Admin            │
└──────┬───────────┬───────────┬──────────┘
       │           │           │
┌──────▼──┐  ┌─────▼──┐  ┌────▼──────────┐
│PostgreSQL│  │  Redis  │  │ Celery Workers│
│         │  │ Broker  │  │ GitHub Sync   │
│ Projects│  │ Cache   │  │ Vercel Sync   │
│ Repos   │  │ WS      │  │ Netlify Sync  │
│ Deploys │  │         │  │ Local Scanner │
└─────────┘  └─────────┘  └──────────────┘
```
