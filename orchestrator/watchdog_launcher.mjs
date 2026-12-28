import { spawnSync } from "node:child_process";

const result = spawnSync("python", ["-B", "-m", "orchestrator", "watch", "tick"], {
  cwd: process.cwd(),
  stdio: "inherit",
});

if (result.error) {
  process.stderr.write(`watchdog launcher failed: ${result.error.message}\n`);
  process.exit(1);
}

process.exit(result.status ?? 1);
