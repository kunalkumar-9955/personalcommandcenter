PROJECT COMMAND CENTER - STARTUP GUIDE
======================================

Quick Start:
  Double-click start.bat (or run `start.bat` from PowerShell/CMD).
  This launches both Django Backend (port 8000) and Next.js Frontend (port 3000)
  in a single unified console via scripts/launcher.js and opens http://localhost:3000.

Stopping Servers:
  Press Ctrl+C inside the launcher window, or run stop.bat
  (which safely stops only processes matching PersonalCommandCenter on ports 8000 & 3000).

URLs:
  Dashboard  : http://localhost:3000
  Backend API: http://localhost:8000
  Admin Panel: http://localhost:8000/admin/
  API Docs   : http://localhost:8000/api/docs/
