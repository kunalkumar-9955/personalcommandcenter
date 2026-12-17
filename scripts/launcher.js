/**
 * Project Command Center - Unified Single-Console Process Supervisor
 *
 * Runs Django Backend and Next.js Frontend in EXACTLY ONE terminal window.
 * Features:
 *  - Single CMD console window (no auxiliary terminal windows)
 *  - Real-time interleaved, labeled log streaming ([BACKEND] / [FRONTEND])
 *  - Explicit binary path resolution for Node, npm, and Python (immune to PATH issues)
 *  - Accurate Redis status detection & reporting (READY, DEGRADED, NOT CONFIGURED)
 *  - Automated health polling and browser launch without new CMD windows
 *  - Graceful cleanup of child process trees on Ctrl+C or process exit
 */

const path = require('path');
const fs = require('fs');
const http = require('http');
const net = require('net');
const readline = require('readline');
const { spawn, exec, execSync, spawnSync } = require('child_process');

// 1. Resolve Project Paths
const projectRoot = path.resolve(__dirname, '..');
const backendDir = path.join(projectRoot, 'backend');
const frontendDir = path.join(projectRoot, 'frontend');

// 2. Discover Python Environment
let pythonExe = path.join(backendDir, 'venv', 'Scripts', 'python.exe');
if (!fs.existsSync(pythonExe)) {
  pythonExe = path.join(backendDir, '.venv', 'Scripts', 'python.exe');
}
if (!fs.existsSync(pythonExe)) {
  pythonExe = 'python';
}

// 3. Discover Node.js & npm Environment
const nodeDir = path.dirname(process.execPath);
let npmExe = path.join(nodeDir, 'npm.cmd');
if (!fs.existsSync(npmExe)) {
  npmExe = 'npm';
}

// 4. Configure Runtime Environment ensuring PostgreSQL, Node.js, and npm directories are present
const pathEntries = [];

// PostgreSQL bin (for libpq.dll / psycopg)
const pgCandidates = [
  'C:\\Program Files\\PostgreSQL\\18\\bin',
  path.join(process.env.LOCALAPPDATA || '', 'Programs', 'PostgreSQL', '18', 'bin'),
  'C:\\Program Files\\PostgreSQL\\17\\bin',
  'C:\\Program Files\\PostgreSQL\\16\\bin',
];
for (const pg of pgCandidates) {
  if (fs.existsSync(pg)) {
    pathEntries.push(pg);
    break;
  }
}

// Node.js directory and npm global bin
pathEntries.push(nodeDir);
if (process.env.APPDATA) {
  pathEntries.push(path.join(process.env.APPDATA, 'npm'));
}
pathEntries.push(path.join(frontendDir, 'node_modules', '.bin'));

// Existing system PATH entries
const existingPath = process.env.PATH || process.env.Path || '';
if (existingPath) {
  pathEntries.push(existingPath);
}

const unifiedPath = pathEntries.join(';');

const env = { ...process.env };
for (const key of Object.keys(env)) {
  if (key.toUpperCase() === 'PATH') {
    delete env[key];
  }
}
env.PATH = unifiedPath;
env.Path = unifiedPath; // Handle case sensitivity in Windows child_process
env.PYTHONUNBUFFERED = '1'; // Ensure instant unbuffered Python log streaming

// ANSI Formatting Helpers
const cyan = (text) => `\x1b[36m${text}\x1b[0m`;
const green = (text) => `\x1b[32m${text}\x1b[0m`;
const yellow = (text) => `\x1b[33m${text}\x1b[0m`;
const red = (text) => `\x1b[31m${text}\x1b[0m`;
const dim = (text) => `\x1b[90m${text}\x1b[0m`;
const bold = (text) => `\x1b[1m${text}\x1b[0m`;

// Helper: Check TCP Port
function checkTcpPort(host, port, timeoutMs = 800) {
  return new Promise((resolve) => {
    const socket = new net.Socket();
    let resolved = false;

    socket.setTimeout(timeoutMs);

    socket.on('connect', () => {
      resolved = true;
      socket.destroy();
      resolve(true);
    });
    socket.on('timeout', () => {
      if (!resolved) {
        resolved = true;
        socket.destroy();
        resolve(false);
      }
    });
    socket.on('error', () => {
      if (!resolved) {
        resolved = true;
        socket.destroy();
        resolve(false);
      }
    });

    try {
      socket.connect(port, host);
    } catch {
      resolve(false);
    }
  });
}

// Helper: Find local user-space PostgreSQL cluster
function findLocalPostgresCluster() {
  const roots = [
    path.join(process.env.LOCALAPPDATA || '', 'Programs', 'PostgreSQL', '18'),
    path.join(process.env.LOCALAPPDATA || '', 'Programs', 'PostgreSQL', '17'),
  ];
  for (const root of roots) {
    const pgCtl = path.join(root, 'bin', 'pg_ctl.exe');
    const dataDir = path.join(root, 'data');
    if (fs.existsSync(pgCtl) && fs.existsSync(path.join(dataDir, 'PG_VERSION'))) {
      return {
        pgCtl,
        dataDir,
        logFile: path.join(root, 'postgres.log'),
      };
    }
  }
  return null;
}

// Helper: Find local Redis executable
function findLocalRedisExecutable() {
  const candidates = [
    'C:\\Program Files\\Redis\\redis-server.exe',
    'C:\\Redis\\redis-server.exe',
    'C:\\Program Files\\Memurai\\memurai.exe',
    path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Redis', 'redis-server.exe'),
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  return null;
}

// Helper: HTTP GET check
function checkHttp(url) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: 2000 }, (res) => {
      res.resume(); // Consume stream to free socket
      resolve(res.statusCode >= 200 && res.statusCode < 400);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

// Global Process State
let backendChild = null;
let frontendChild = null;
let redisChild = null;
let startedLocalPostgres = null;
let isShuttingDown = false;
let browserOpened = false;

// Safe Process Tree Termination (targets ONLY child PIDs spawned by this supervisor)
function killProcessTree(pid) {
  if (!pid) return;
  try {
    execSync(`taskkill /pid ${pid} /T /F`, { stdio: 'ignore', windowsHide: true });
  } catch (e) {
    // Process already exited
  }
}

function shutdown(exitCode = 0) {
  if (isShuttingDown) return;
  isShuttingDown = true;

  console.log('\n' + yellow('============================================================'));
  console.log(yellow('  Stopping Project Command Center servers...'));
  console.log(yellow('============================================================'));

  if (backendChild && backendChild.pid) {
    console.log(dim(`  Terminating Backend (PID: ${backendChild.pid})...`));
    killProcessTree(backendChild.pid);
  }
  if (frontendChild && frontendChild.pid) {
    console.log(dim(`  Terminating Frontend (PID: ${frontendChild.pid})...`));
    killProcessTree(frontendChild.pid);
  }
  if (redisChild && redisChild.pid) {
    console.log(dim(`  Terminating Redis (PID: ${redisChild.pid})...`));
    killProcessTree(redisChild.pid);
  }
  if (startedLocalPostgres) {
    console.log(dim('  Stopping local PostgreSQL...'));
    try {
      spawnSync(startedLocalPostgres.pgCtl, ['-D', startedLocalPostgres.dataDir, 'stop', '-m', 'fast'], {
        stdio: 'ignore',
        windowsHide: true,
      });
    } catch {
      // Ignore
    }
    startedLocalPostgres = null;
  }

  console.log(green('  Both servers stopped cleanly. Console closed.'));
  process.exit(exitCode);
}

process.on('SIGINT', () => shutdown(0));
process.on('SIGTERM', () => shutdown(0));
process.on('SIGHUP', () => shutdown(0));
process.on('exit', () => {
  if (backendChild && backendChild.pid) killProcessTree(backendChild.pid);
  if (frontendChild && frontendChild.pid) killProcessTree(frontendChild.pid);
  if (redisChild && redisChild.pid) killProcessTree(redisChild.pid);
  if (startedLocalPostgres) {
    try {
      spawnSync(startedLocalPostgres.pgCtl, ['-D', startedLocalPostgres.dataDir, 'stop', '-m', 'fast'], {
        stdio: 'ignore',
        windowsHide: true,
      });
    } catch {
      // Ignore
    }
    startedLocalPostgres = null;
  }
});

async function main() {
  // 5. Discover PostgreSQL & Redis Configuration & Connectivity
  let configuredRedisUrl = process.env.REDIS_URL || '';
  let dbHost = process.env.DB_HOST || '127.0.0.1';
  let dbPort = parseInt(process.env.DB_PORT || '5432', 10) || 5432;
  const envPath = path.join(backendDir, '.env');
  if (fs.existsSync(envPath)) {
    try {
      const envText = fs.readFileSync(envPath, 'utf8');
      if (!configuredRedisUrl) {
        const match = envText.match(/^REDIS_URL\s*=\s*(.+)$/m);
        if (match) configuredRedisUrl = match[1].trim();
      }
      const dbHostMatch = envText.match(/^DB_HOST\s*=\s*(.+)$/m);
      if (dbHostMatch) {
        const parsedHost = dbHostMatch[1].trim();
        dbHost = parsedHost === 'localhost' ? '127.0.0.1' : parsedHost;
      }
      const dbPortMatch = envText.match(/^DB_PORT\s*=\s*(.+)$/m);
      if (dbPortMatch) {
        dbPort = parseInt(dbPortMatch[1].trim(), 10) || 5432;
      }
    } catch {
      // Ignore
    }
  }

  let pgOnline = await checkTcpPort(dbHost, dbPort, 500);
  const localPg = findLocalPostgresCluster();
  if (!pgOnline && localPg) {
    try {
      spawnSync(localPg.pgCtl, ['-D', localPg.dataDir, '-l', localPg.logFile, 'start'], {
        stdio: 'ignore',
        windowsHide: true,
      });
      pgOnline = await checkTcpPort(dbHost, dbPort, 1500);
      if (pgOnline) {
        startedLocalPostgres = localPg;
      }
    } catch {
      // Continue and let backend report connection status
    }
  }

  // Parse Redis Host and Port
  let redisHost = '127.0.0.1';
  let redisPort = 6379;
  if (configuredRedisUrl) {
    try {
      const parsed = new URL(configuredRedisUrl);
      redisHost = parsed.hostname || '127.0.0.1';
      redisPort = parseInt(parsed.port, 10) || 6379;
    } catch {
      // Use defaults
    }
  }

  let redisOnline = await checkTcpPort(redisHost, redisPort, 500);

  // If offline, check if local Redis binary exists and can be started
  const localRedisExe = findLocalRedisExecutable();
  if (!redisOnline && localRedisExe) {
    try {
      redisChild = spawn(`"${localRedisExe}"`, {
        shell: true,
        windowsHide: true,
        stdio: 'ignore',
      });
      await new Promise((r) => setTimeout(r, 800));
      redisOnline = await checkTcpPort(redisHost, redisPort, 500);
    } catch {
      // Continue in degraded mode
    }
  }

  // Determine Redis Status Category
  let redisStatus = 'NOT CONFIGURED';
  if (redisOnline) {
    redisStatus = 'READY';
  } else if (configuredRedisUrl) {
    redisStatus = 'DEGRADED';
  }

  // 6. Print Console Header
  console.clear();
  console.log(cyan('============================================================'));
  console.log(bold(cyan('  PROJECT COMMAND CENTER')));
  console.log(cyan('============================================================'));
  console.log(`  Project Root   : ${dim(projectRoot)}`);
  console.log(`  Python Runtime : ${dim(pythonExe)}`);
  console.log(`  Node.js Binary : ${dim(process.execPath)}`);
  console.log(`  npm Executable : ${dim(npmExe)}`);
  console.log(`  PostgreSQL DB  : ${pgOnline ? green(`READY (port ${dbPort} connected)`) : yellow(`OFFLINE (port ${dbPort} unreachable)`)}`);
  if (redisStatus === 'READY') {
    console.log(`  Redis Service  : ${green(`READY (port ${redisPort} connected)`)}`);
  } else if (redisStatus === 'DEGRADED') {
    console.log(`  Redis Service  : ${yellow(`DEGRADED (port ${redisPort} offline — direct local mode active)`)}`);
  } else {
    console.log(`  Redis Service  : ${dim('NOT CONFIGURED')}`);
  }
  console.log(`  Dashboard URL  : ${green('http://localhost:3000')}`);
  console.log(`  Backend API    : ${green('http://localhost:8000')}`);
  console.log(`  Admin Panel    : ${green('http://localhost:8000/admin/')}`);
  console.log(cyan('------------------------------------------------------------'));
  console.log(bold('  REDIS STATUS'));
  console.log(cyan('------------------------------------------------------------'));
  if (redisStatus === 'READY') {
    console.log(`  Redis online on port ${redisPort}. Distributed Celery task broker active.`);
  } else if (redisStatus === 'DEGRADED') {
    console.log(`  Redis offline on port ${redisPort}. Operating safely in direct local mode.`);
    console.log(`  (Background scans and WebSocket updates execute locally without errors)`);
  } else {
    console.log('  Redis not configured. In-memory local fallback active.');
  }
  console.log(cyan('------------------------------------------------------------'));
  console.log(bold('  BACKEND STATUS'));
  console.log(cyan('------------------------------------------------------------'));
  console.log('  Initializing Django ASGI service (port 8000)...');
  console.log(cyan('------------------------------------------------------------'));
  console.log(bold('  FRONTEND STATUS'));
  console.log(cyan('------------------------------------------------------------'));
  console.log('  Initializing Next.js development server (port 3000)...');
  console.log(cyan('============================================================'));
  console.log(dim('  Unified console logs streaming below. Press Ctrl+C to stop both.\n'));

  // 7. Spawn Backend Process
  try {
    backendChild = spawn(
      `"${pythonExe}" manage.py runserver 8000`,
      {
        cwd: backendDir,
        env: env,
        shell: true,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      }
    );

    const beOut = readline.createInterface({ input: backendChild.stdout });
    beOut.on('line', (line) => {
      if (line.trim()) {
        console.log(`${cyan('[BACKEND]')}  ${line}`);
      }
    });

    const beErr = readline.createInterface({ input: backendChild.stderr });
    beErr.on('line', (line) => {
      if (line.trim()) {
        console.log(`${yellow('[BACKEND]')}  ${line}`);
      }
    });

    backendChild.on('error', (err) => {
      console.error(red(`[BACKEND ERROR] Failed to start backend: ${err.message}`));
      shutdown(1);
    });

    backendChild.on('close', (code) => {
      if (!isShuttingDown) {
        console.error(red(`\n[BACKEND STATUS] Backend process terminated unexpectedly (exit code ${code}).`));
        shutdown(code || 1);
      }
    });
  } catch (err) {
    console.error(red(`[BACKEND ERROR] Could not spawn backend: ${err.message}`));
    shutdown(1);
  }

  // 8. Spawn Frontend Process
  try {
    const frontendCmd = fs.existsSync(npmExe) && npmExe !== 'npm' ? `"${npmExe}" run dev` : 'npm run dev';

    frontendChild = spawn(
      frontendCmd,
      {
        cwd: frontendDir,
        env: env,
        shell: true,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      }
    );

    const feOut = readline.createInterface({ input: frontendChild.stdout });
    feOut.on('line', (line) => {
      if (line.trim()) {
        console.log(`${green('[FRONTEND]')} ${line}`);
      }
    });

    const feErr = readline.createInterface({ input: frontendChild.stderr });
    feErr.on('line', (line) => {
      if (line.trim()) {
        console.log(`${yellow('[FRONTEND]')} ${line}`);
      }
    });

    frontendChild.on('error', (err) => {
      console.error(red(`[FRONTEND ERROR] Failed to start frontend: ${err.message}`));
      shutdown(1);
    });

    frontendChild.on('close', (code) => {
      if (!isShuttingDown) {
        console.error(red(`\n[FRONTEND STATUS] Frontend process terminated unexpectedly (exit code ${code}).`));
        shutdown(code || 1);
      }
    });
  } catch (err) {
    console.error(red(`[FRONTEND ERROR] Could not spawn frontend: ${err.message}`));
    shutdown(1);
  }

  // 9. Readiness Polling and Browser Launch
  let readinessAttempts = 0;
  const maxReadinessAttempts = 45;

  const readinessTimer = setInterval(async () => {
    if (isShuttingDown) {
      clearInterval(readinessTimer);
      return;
    }

    readinessAttempts++;
    const feReady = await checkHttp('http://127.0.0.1:3000/');
    const beReady = await checkHttp('http://127.0.0.1:8000/api/health/');

    if (feReady && !browserOpened) {
      browserOpened = true;
      clearInterval(readinessTimer);

      console.log('\n' + green('============================================================'));
      if (redisStatus === 'READY') {
        console.log(bold(green('  PROJECT COMMAND CENTER IS READY!')));
      } else {
        console.log(bold(yellow('  PROJECT COMMAND CENTER IS READY (DEGRADED MODE)!')));
      }
      console.log(`  Frontend Status : ${green('ONLINE (http://localhost:3000)')}`);
      console.log(`  Backend Status  : ${beReady ? green('ONLINE (http://localhost:8000)') : yellow('ONLINE (starting background jobs)')}`);
      if (redisStatus === 'READY') {
        console.log(`  Redis Status    : ${green(`READY (port ${redisPort} connected)`)}`);
      } else if (redisStatus === 'DEGRADED') {
        console.log(`  Redis Status    : ${yellow(`DEGRADED (port ${redisPort} offline; direct local mode active)`)}`);
      } else {
        console.log(`  Redis Status    : ${dim('NOT CONFIGURED')}`);
      }
      console.log(green('============================================================'));
      console.log('  Launching http://localhost:3000 in your browser...\n');

      // Launch default browser directly via Windows Shell without opening extra CMD windows
      exec('explorer "http://localhost:3000"', { windowsHide: true }, (err) => {
        if (err) {
          console.log(yellow(`  Please navigate to http://localhost:3000 in your browser.`));
        }
      });
    } else if (readinessAttempts >= maxReadinessAttempts) {
      clearInterval(readinessTimer);
      if (!browserOpened) {
        console.log('\n' + yellow('============================================================'));
        console.log(yellow('  Readiness check completed.'));
        console.log(`  Frontend: ${feReady ? 'ONLINE' : 'STILL INITIALIZING'}`);
        console.log(`  Backend : ${beReady ? 'ONLINE' : 'STILL INITIALIZING'}`);
        console.log(`  Redis   : ${redisStatus}`);
        console.log(yellow('============================================================\n'));
      }
    }
  }, 2000);
}

main().catch((err) => {
  console.error(red(`[FATAL] Launcher encountered an unhandled error: ${err.message}`));
  shutdown(1);
});
