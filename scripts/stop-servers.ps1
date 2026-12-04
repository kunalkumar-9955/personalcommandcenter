# Stop Project Command Center Servers Safely
# Targets only processes listening on ports 8000/3000 that match Project Command Center commands.
# Never terminates unrelated applications.

[CmdletBinding()]
param()

$ProjectDir = (Split-Path -Parent $PSScriptRoot)

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Project Command Center - Server Stopper" -ForegroundColor Cyan
Write-Host " Target Root: $ProjectDir" -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan

function Stop-ProjectPortProcess {
    param(
        [int]$Port,
        [string]$ServiceName,
        [string[]]$RequiredMatches
    )

    $connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if (-not $connections) {
        Write-Host "[$ServiceName] No process listening on port $Port." -ForegroundColor Gray
        return
    }

    $stoppedAny = $false
    foreach ($conn in $connections) {
        $procId = $conn.OwningProcess
        try {
            $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue
            if (-not $proc) { continue }

            $cmd = $proc.CommandLine
            $name = $proc.Name

            # Verify process belongs to this project
            $belongsToProject = $false
            if ($cmd) {
                foreach ($m in $RequiredMatches) {
                    if ($cmd.IndexOf($m, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
                        $belongsToProject = $true
                        break
                    }
                }
            }

            if ($belongsToProject) {
                Write-Host "[$ServiceName] Stopping $name (PID: $procId) on port $Port..." -ForegroundColor Yellow
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
                $stoppedAny = $true
            } else {
                Write-Host "[$ServiceName] WARNING: Process on port $Port (PID: $procId, $name) does not match Project Command Center keywords." -ForegroundColor Red
                Write-Host "  Command line: $cmd" -ForegroundColor Red
                Write-Host "  Skipping to avoid terminating an unrelated process." -ForegroundColor Red
            }
        } catch {
            Write-Host "[$ServiceName] Error inspecting process ${procId} - $_" -ForegroundColor Red
        }
    }

    if ($stoppedAny) {
        Write-Host "[$ServiceName] Port $Port freed successfully." -ForegroundColor Green
    }
}

# Stop Backend (Port 8000)
Stop-ProjectPortProcess -Port 8000 -ServiceName "Backend" -RequiredMatches @("PersonalCommandCenter", "manage.py", "runserver")

# Stop Frontend (Port 3000)
Stop-ProjectPortProcess -Port 3000 -ServiceName "Frontend" -RequiredMatches @("PersonalCommandCenter", "next", "start-server")

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Stop routine complete." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
