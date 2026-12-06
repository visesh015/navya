import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function resolveRepoRoot() {
  let current = __dirname;
  for (let i = 0; i < 8; i += 1) {
    const candidate = path.join(current, "backend", "pyproject.toml");
    if (fs.existsSync(candidate)) {
      return current;
    }
    const parent = path.dirname(current);
    if (parent === current) {
      break;
    }
    current = parent;
  }
  throw new Error("Unable to locate repository root from python_runner.js");
}

const REPO_ROOT = resolveRepoRoot();
const BACKEND_DIR = path.join(REPO_ROOT, "backend");
const BRIDGE_SCRIPT = path.join(__dirname, "python_unit_bridge.py");

function resolvePythonExecutable() {
  const winPython = path.join(REPO_ROOT, ".venv", "Scripts", "python.exe");
  if (fs.existsSync(winPython)) {
    return winPython;
  }
  const posixPython = path.join(REPO_ROOT, ".venv", "bin", "python");
  if (fs.existsSync(posixPython)) {
    return posixPython;
  }
  throw new Error(
    `Virtual environment Python executable not found at ${winPython} or ${posixPython}`,
  );
}

const PYTHON_EXECUTABLE = resolvePythonExecutable();

/**
 * Invoke the Python unit bridge with a structured action and payload.
 * Resolves to `{ ok: true, result }` or `{ ok: false, exception }`.
 * Rejects on process failure, timeout, invalid JSON, or unexpected Python crashes.
 */
export function runPythonUnit(action, payload = {}, { timeoutMs = 10000 } = {}) {
  return new Promise((resolve, reject) => {
    const existingPythonPath = process.env.PYTHONPATH;
    const pythonPath = existingPythonPath
      ? `${BACKEND_DIR}${path.delimiter}${existingPythonPath}`
      : BACKEND_DIR;

    const child = spawn(PYTHON_EXECUTABLE, [BRIDGE_SCRIPT], {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        PYTHONPATH: pythonPath,
        PYTHONDONTWRITEBYTECODE: "1",
      },
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
      shell: false,
    });

    let stdout = "";
    let stderr = "";
    let timedOut = false;

    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGKILL");
      reject(new Error(`Python unit bridge timed out after ${timeoutMs}ms for action '${action}'`));
    }, timeoutMs);

    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");

    child.stdout.on("data", (chunk) => {
      stdout += chunk;
    });

    child.stderr.on("data", (chunk) => {
      stderr += chunk;
    });

    child.on("error", (err) => {
      clearTimeout(timer);
      reject(new Error(`Failed to spawn Python bridge: ${err.message}`));
    });

    child.on("close", (code) => {
      clearTimeout(timer);
      if (timedOut) {
        return;
      }

      if (code !== 0) {
        reject(
          new Error(
            `Python bridge exited with code ${code} for action '${action}'.\nStderr: ${stderr}\nStdout: ${stdout}`,
          ),
        );
        return;
      }

      let parsed;
      try {
        parsed = JSON.parse(stdout);
      } catch (parseErr) {
        reject(
          new Error(
            `Invalid JSON from Python bridge for action '${action}': ${parseErr.message}\nStdout: ${stdout}\nStderr: ${stderr}`,
          ),
        );
        return;
      }

      if (parsed && parsed.unexpected === true) {
        reject(
          new Error(
            `Unexpected Python exception in action '${action}': ${parsed.errorType}: ${parsed.message}\n${parsed.traceback || ""}`,
          ),
        );
        return;
      }

      resolve(parsed);
    });

    child.stdin.write(JSON.stringify({ action, payload }));
    child.stdin.end();
  });
}
