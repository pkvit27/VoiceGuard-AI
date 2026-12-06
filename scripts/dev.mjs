#!/usr/bin/env node
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");

const backendOnly = process.argv.includes("--backend-only");
const isWin = process.platform === "win32";

const venvPython = isWin
  ? path.join(backendDir, ".venv", "Scripts", "python.exe")
  : path.join(backendDir, ".venv", "bin", "python");

const pythonBin = fs.existsSync(venvPython) ? venvPython : "python3";

function isPortFree(port, host = "127.0.0.1") {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once("error", () => resolve(false));
    srv.once("listening", () => {
      srv.close(() => resolve(true));
    });
    srv.listen(port, host);
  });
}

async function findAvailablePort(startPort, maxAttempts = 20) {
  for (let p = startPort; p < startPort + maxAttempts; p++) {
    if (await isPortFree(p)) return p;
  }
  throw new Error(`No free port found starting at ${startPort}`);
}

const backendPort = Number(process.env.BACKEND_PORT) || (await findAvailablePort(8000));

const backendEnv = {
  ...process.env,
  PYTHONPATH: path.join(rootDir, "src"),
  DATABASE_URL: process.env.DATABASE_URL || `sqlite:///${path.join(rootDir, "voiceguard_dev.db")}`,
  CELERY_TASK_ALWAYS_EAGER: process.env.CELERY_TASK_ALWAYS_EAGER || "true",
  LLM_MODE: process.env.LLM_MODE || "demo",
};

console.log("[VoiceGuard] Running Alembic migrations...");
const migrate = spawnSync(pythonBin, ["-m", "alembic", "upgrade", "head"], {
  cwd: rootDir,
  env: backendEnv,
  stdio: "inherit",
});
if (migrate.status !== 0) {
  console.error("[VoiceGuard] Alembic migration failed. Ensure Python dependencies are installed.");
  process.exit(migrate.status ?? 1);
}

const children = [];

function shutdown(signal) {
  for (const child of children) {
    if (!child.killed) {
      child.kill(signal);
    }
  }
  process.exit(0);
}

process.on("SIGINT", () => shutdown("SIGINT"));
process.on("SIGTERM", () => shutdown("SIGTERM"));

if (backendPort !== 8000) {
  console.log(`[VoiceGuard] Port 8000 is busy; using free backend port ${backendPort}.`);
}
console.log(`[VoiceGuard] Starting FastAPI backend on http://127.0.0.1:${backendPort} ...`);

const backendProc = spawn(
  pythonBin,
  [
    "-m",
    "uvicorn",
    "voiceguard.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    String(backendPort),
    "--reload",
    "--reload-dir",
    "src",
  ],
  {
    cwd: rootDir,
    env: backendEnv,
    stdio: "inherit",
  }
);
children.push(backendProc);

backendProc.on("exit", (code) => {
  if (code !== null && code !== 0) {
    console.error(`[VoiceGuard] Backend exited with code ${code}`);
    shutdown("SIGTERM");
  }
});

if (!backendOnly) {
  const frontendPort = Number(process.env.FRONTEND_PORT) || (await findAvailablePort(5173));
  if (frontendPort !== 5173) {
    console.log(`[VoiceGuard] Port 5173 is busy; using free frontend port ${frontendPort}.`);
  }
  console.log(`[VoiceGuard] Starting Vite frontend on http://localhost:${frontendPort} ...`);
  const npmCmd = isWin ? "npm.cmd" : "npm";
  const frontendProc = spawn(npmCmd, ["run", "dev", "--", "--port", String(frontendPort), "--strictPort"], {
    cwd: frontendDir,
    env: {
      ...process.env,
      VITE_PROXY_TARGET: `http://127.0.0.1:${backendPort}`,
    },
    stdio: "inherit",
  });
  children.push(frontendProc);

  frontendProc.on("exit", (code) => {
    if (code !== null && code !== 0) {
      console.error(`[VoiceGuard] Frontend exited with code ${code}`);
    }
    shutdown("SIGTERM");
  });
}
