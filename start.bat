@echo off
setlocal
title Project Command Center

:: ============================================================
:: 1. Dynamic Root Directory Resolution
:: ============================================================
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "PROJECT_ROOT=%SCRIPT_DIR%"
cd /d "%PROJECT_ROOT%"

:: ============================================================
:: 2. Proactively augment PATH with standard tool locations
::    (Guarantees node, npm, and postgres are visible when double-clicked)
:: ============================================================
if exist "C:\Program Files\nodejs" set "PATH=C:\Program Files\nodejs;%APPDATA%\npm;%PATH%"
if exist "C:\Program Files\PostgreSQL\18\bin" set "PATH=C:\Program Files\PostgreSQL\18\bin;%PATH%"
if exist "%LOCALAPPDATA%\Programs\PostgreSQL\18\bin" set "PATH=%LOCALAPPDATA%\Programs\PostgreSQL\18\bin;%PATH%"
if exist "C:\Program Files\PostgreSQL\17\bin" set "PATH=C:\Program Files\PostgreSQL\17\bin;%PATH%"
if exist "C:\Program Files\PostgreSQL\16\bin" set "PATH=C:\Program Files\PostgreSQL\16\bin;%PATH%"
if exist "C:\Program Files\Redis" set "PATH=C:\Program Files\Redis;%PATH%"
if exist "C:\Redis" set "PATH=C:\Redis;%PATH%"
if exist "C:\Program Files\Memurai" set "PATH=C:\Program Files\Memurai;%PATH%"

:: ============================================================
:: 3. Locate Frontend and Backend Directories
:: ============================================================
set "BACKEND_DIR=%PROJECT_ROOT%\backend"
set "FRONTEND_DIR=%PROJECT_ROOT%\frontend"

if not exist "%BACKEND_DIR%" (
    echo [ERROR] Backend directory not found at: %BACKEND_DIR%
    echo Please ensure start.bat is in the Project Command Center root.
    echo.
    pause
    exit /b 1
)

if not exist "%FRONTEND_DIR%" (
    echo [ERROR] Frontend directory not found at: %FRONTEND_DIR%
    echo Please ensure start.bat is in the Project Command Center root.
    echo.
    pause
    exit /b 1
)

:: ============================================================
:: 4. Verify Required Application Files
:: ============================================================
if not exist "%BACKEND_DIR%\manage.py" (
    echo [ERROR] Django manage.py not found in: %BACKEND_DIR%
    echo.
    pause
    exit /b 1
)

if not exist "%FRONTEND_DIR%\package.json" (
    echo [ERROR] Frontend package.json not found in: %FRONTEND_DIR%
    echo.
    pause
    exit /b 1
)

:: ============================================================
:: 5. Verify Python Virtual Environment
:: ============================================================
set "PYTHON_EXE=%BACKEND_DIR%\venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    set "PYTHON_EXE=%BACKEND_DIR%\.venv\Scripts\python.exe"
)
if not exist "%PYTHON_EXE%" (
    echo [ERROR] Python virtual environment not found in backend\venv or backend\.venv.
    echo Please ensure the backend virtual environment is created.
    echo.
    pause
    exit /b 1
)

:: ============================================================
:: 6. Verify Node.js and npm
:: ============================================================
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js is not found in your system PATH or C:\Program Files\nodejs.
    echo Please install Node.js 20+ from https://nodejs.org/
    echo.
    pause
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    if not exist "C:\Program Files\nodejs\npm.cmd" (
        echo [ERROR] npm is not found in your system PATH or C:\Program Files\nodejs.
        echo Please verify your Node.js installation.
        echo.
        pause
        exit /b 1
    )
)

:: ============================================================
:: 7. Check Frontend node_modules
:: ============================================================
if not exist "%FRONTEND_DIR%\node_modules" (
    echo [WARNING] frontend\node_modules is missing.
    echo Running npm install in %FRONTEND_DIR%...
    pushd "%FRONTEND_DIR%"
    call npm install
    popd
)

:: ============================================================
:: 8. Launch Unified Single-Window Process Supervisor
:: ============================================================
node "%PROJECT_ROOT%\scripts\launcher.js"

if errorlevel 1 (
    echo.
    echo [NOTICE] Launcher stopped with an error.
    pause
)
endlocal
