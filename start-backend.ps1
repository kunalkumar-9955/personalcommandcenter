#!/usr/bin/env pwsh
# Start the Project Command Center backend
# Run this from the repo root

$env:PATH += ";C:\Program Files\PostgreSQL\18\bin"

Set-Location "$PSScriptRoot\backend"

# Activate venv
& ".\venv\Scripts\Activate.ps1"

Write-Host "Starting Django development server on http://localhost:8000" -ForegroundColor Cyan
Write-Host "Admin panel: http://localhost:8000/admin/" -ForegroundColor Cyan
Write-Host ""
Write-Host "NOTE: Start Redis and Celery separately for background sync:" -ForegroundColor Yellow
Write-Host "  Terminal 2: celery -A config worker -l INFO -P solo" -ForegroundColor Yellow
Write-Host "  Terminal 3: celery -A config beat -l INFO" -ForegroundColor Yellow
Write-Host ""

python manage.py runserver 8000
