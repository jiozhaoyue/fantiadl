#!/usr/bin/env node
/**
 * fantiadl npm wrapper — spawns the Python `fantiadl` CLI.
 *
 * Resolution order:
 *  1. FANTIADL_PYTHON env var (explicit override)
 *  2. `python` on PATH (Windows default)
 *  3. `python3` on PATH (Linux/macOS default)
 *
 * Any arguments after `--` are forwarded verbatim to the Python CLI.
 */

const { spawnSync } = require("child_process");

const PY_ENV = "FANTIADL_PYTHON";
const CANDIDATES = process.env[PY_ENV]
  ? [process.env[PY_ENV]]
  : ["python", "python3"];

function trySpawn(candidate, args) {
  return spawnSync(candidate, args, {
    stdio: "inherit",
    shell: process.platform === "win32",
  });
}

function main() {
  const args = process.argv.slice(2);
  if (args.length && args[0] === "--") args.shift();

  let lastError;
  for (const candidate of CANDIDATES) {
    const result = trySpawn(candidate, ["-m", "fantiadl", ...args]);
    if (!result.error) {
      // Success (exit code preserved)
      process.exit(result.status === null ? 0 : result.status);
    }
    lastError = result.error;
  }

  console.error("[fantiadl] Could not start Python.");
  console.error(
    "[fantiadl] Tried: " +
      CANDIDATES.map((c) => JSON.stringify(c)).join(", ") +
      (lastError ? ` (last error: ${lastError.message})` : "")
  );
  console.error("[fantiadl] Install Python 3.9+ from https://www.python.org/ and rerun.");
  console.error(
    `[fantiadl] Or set ${PY_ENV} to a custom interpreter path.`
  );
  process.exit(1);
}

main();
