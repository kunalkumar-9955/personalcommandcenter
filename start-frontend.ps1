#!/usr/bin/env pwsh
# Start the Project Command Center frontend

Set-Location "$PSScriptRoot\frontend"

Write-Host "Starting Next.js dev server on http://localhost:3000" -ForegroundColor Cyan
npm run dev
