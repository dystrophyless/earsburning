"""Set up one checkout. Offline mode verifies the tracked bundle without installing anything."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run([sys.executable, "-B", *args], check=True, cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Only check the tracked files and graph")
    parser.add_argument("--skip-codex", action="store_true", help="Leave .codex/config.toml untouched")
    args = parser.parse_args()
    for path in (".bb/AGENTS.md", ".bb/skills/eb-workflow/SKILL.md", "scripts/mcp/claude-config.json",
                 "scripts/mcp/codex-config.toml"):
        if not (ROOT / path).is_file():
            raise SystemExit(f"Missing project file: {path}")
    run("-m", "orchestrator", "roles")
    run("-m", "orchestrator", "proof")
    if args.offline:
        run("scripts/setup-skills.py")
        return
    run("scripts/setup-skills.py", "--gstack")
    flags = [] if args.skip_codex else ["--codex-config"]
    run("scripts/project_mcp.py", "install", *flags)
    run("scripts/project_mcp.py", "smoke")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
