# Quick Setup — Windows (PowerShell)

## Requirements
- Python 3.11+ (3.14 works)
- Node.js 20+
- PostgreSQL 18 (at `C:\Program Files\PostgreSQL\18`)
- Redis (optional in dev — background sync requires it)

## 1. Backend

```powershell
cd backend

# Create and activate venv
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Add PostgreSQL to PATH
$env:PATH += ";C:\Program Files\PostgreSQL\18\bin"

# Configure environment
Copy-Item .env.example .env
# Edit .env — at minimum set DB_PASSWORD

# Create the database
psql -U postgres -c "CREATE DATABASE project_command_center;"

# Run migrations
python manage.py migrate

# Create admin user
python manage.py createsuperuser

# Start server
python manage.py runserver 8000
```

## 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

## 3. Open

- **Dashboard**: http://localhost:3000
- **First-time setup**: http://localhost:3000/setup
- **Admin panel**: http://localhost:8000/admin/
- **API docs**: http://localhost:8000/api/docs/

## Default Scan Locations

On first startup, the app automatically configures:
- **Desktop** — `C:\Users\<your-user>\Desktop` (detected dynamically, no hardcoded username)
- **E:\\** — recursively scanned, skipping Movies/Downloads/Games/$RECYCLE.BIN/etc.

These are seeded automatically on first run. Add more in Settings → Project Scan Locations.

## Default credentials
- Username: `admin`
- Password: `admin123` (change after first login)

## 4. Optional: Background Sync (requires Redis)

Install Redis for Windows: https://github.com/microsoftarchive/redis/releases

```powershell
# Terminal 2 — Celery worker (handles all background sync)
cd backend
.\venv\Scripts\Activate.ps1
celery -A config worker -l INFO -P solo

# Terminal 3 — Celery beat (triggers periodic scans every 5 min)
celery -A config beat -l INFO
```

Without Celery+Redis, you can still trigger scans manually from Settings.

## GitHub OAuth Setup
1. Go to https://github.com/settings/developers → OAuth Apps
2. New OAuth App:
   - Homepage: `http://localhost:3000`
   - Callback: `http://localhost:8000/api/auth/github/callback/`
3. Copy Client ID and Secret to `backend/.env`

## Architecture

```
Windows Laptop
│
├── Desktop   ──► Project Scanner (auto-detected)
│
├── E:\       ──► Project Scanner (intelligent filtering)
│
└── Project Command Center (localhost only)
        │
        ├── Django API         :8000
        ├── PostgreSQL
        ├── Redis + Celery     (background sync every 5 min)
        └── Next.js Dashboard  :3000
                │
                ├── GitHub API
                ├── Vercel API
                ├── Netlify API
                └── Render API
```

## What happens on startup

1. Desktop path detected dynamically from `%USERPROFILE%\Desktop`
2. E:\\ and Desktop configured as default scan locations
3. Startup scan queued automatically (3 second delay)
4. Filesystem watcher starts (watchdog) — detects new/deleted project folders
5. Celery beat triggers full scan every 5 minutes
6. Dashboard updates in real-time via WebSocket
