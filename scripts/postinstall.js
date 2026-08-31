#!/usr/bin/env node
/**
 * postinstall — ensure Python dependencies are installed.
 *
 * This runs automatically after `npm install -g fantiadl`. It locates a
 * usable Python interpreter, bootstraps pip if needed, and installs the
 * bundled requirements. On failure we print platform-specific instructions
 * and exit with a non-zero code so npm surfaces the problem.
 */

const { spawnSync } = require("child_process");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const PY_ENV = "FANTIADL_PYTHON";
const PIP_ARGS = ["-m", "pip", "install", "-r", path.join(ROOT, "requirements.txt")];
const REQUESTS_TIMEOUT_MS = 120000; // 2 min cap for pip install

function run(command, args, opts = {}) {
  return spawnSync(command, args, {
    stdio: opts.silent ? "pipe" : "inherit",
    encoding: "utf8",
    timeout: REQUESTS_TIMEOUT_MS,
    ...opts,
  });
}

function findPython() {
  const explicit = process.env[PY_ENV];
  const candidates = explicit ? [explicit] : ["python", "python3"];

  for (const cmd of candidates) {
    const res = run(cmd, ["--version"], { silent: true });
    if (!res.error && res.status === 0) {
      return cmd;
    }
  }
  return null;
}

function ensurePip(python) {
  // `python -m pip --version` succeeds when pip is available.
  const res = run(python, ["-m", "pip", "--version"], { silent: true });
  if (res.error || res.status !== 0) {
    console.log("[fantiadl] pip not found; attempting python -m ensurepip... (may require sudo)");
    const ensure = run(python, ["-m", "ensurepip", "--upgrade"]);
    if (ensure.error || ensure.status !== 0) {
      console.error("[fantiadl] Could not bootstrap pip automatically.");
      return false;
    }
  }
  return true;
}

function installRequirements(python) {
  console.log("[fantiadl] Installing Python dependencies via pip…");
  const res = run(python, PIP_ARGS);
  if (res.error) {
    return { ok: false, reason: res.error.message };
  }
  if (res.status !== 0) {
    return { ok: false, reason: `pip exited with code ${res.status}` };
  }
  return { ok: true };
}

function main() {
  const python = findPython();
  if (!python) {
    console.error(
      `[fantiadl] No Python interpreter found on PATH (tried python, python3).\n` +
        `[fantiadl] Install Python 3.9+ from https://www.python.org/ (or set ${PY_ENV}), then run \`fantiadl --version\`.`
    );
    process.exit(1);
  }

  if (!ensurePip(python)) {
    return failAndAdvise(python, "Unable to provision pip automatically.");
  }

  const result = installRequirements(python);
  if (!result.ok) {
    return failAndAdvise(python, `Python dependencies failed to install: ${result.reason}`);
  }

  console.log("[fantiadl] Setup complete. Run `fantiadl --help` to get started.");
}

function failAndAdvise(python, reason) {
  console.error(`[fantiadl] ${reason}`);
  console.error("\nManual fallback (run in your shell of choice):");
  switch (process.platform) {
    case "win32": {
      console.error("  winget install Python.Python.3.12");
      console.error(`  ${python} -m pip install -r "${path.join(ROOT, "requirements.txt")}"`);
      break;
    }
    case "darwin": {
      console.error("  brew install python@3.12");
      console.error(`  ${python} -m pip install -r "${path.join(ROOT, "requirements.txt")}"`);
      break;
    }
    default: {
      console.error("  sudo apt install python3 python3-pip   # Debian/Ubuntu");
      console.error("  sudo dnf install python3 python3-pip   # Fedora");
      console.error(`  ${python} -m pip install -r "${path.join(ROOT, "requirements.txt")}"`);
    }
  }
  console.error("\nAfter that, run `fantiadl --version` to confirm.");
  process.exit(1);
}

main();
