#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");
const isWin = process.platform === "win32";

const venvPython = isWin
  ? path.join(backendDir, ".venv", "Scripts", "python.exe")
  : path.join(backendDir, ".venv", "bin", "python");
const pythonBin = fs.existsSync(venvPython) ? venvPython : "python3";

const pyRes = spawnSync(pythonBin, ["-m", "pytest", "-v"], { cwd: rootDir, stdio: "inherit" });
if (pyRes.status !== 0) process.exit(pyRes.status ?? 1);

const npmCmd = isWin ? "npm.cmd" : "npm";
const feRes = spawnSync(npmCmd, ["test"], {
  cwd: frontendDir,
  env: { ...process.env, CI: "true" },
  stdio: "inherit",
});
process.exit(feRes.status ?? 1);
