"""Set up one checkout. Offline mode verifies the tracked bundle without installing anything."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run([sys.executable, "-B", *args], check=True, cwd=ROOT)


def install_push_guard():
    """Install only in a trusted checkout without an existing custom hook."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)

    configured = git("config", "--get", "core.hooksPath")
    if configured.stdout.strip() == ".githooks":
        return
    path = git("rev-parse", "--git-path", "hooks/pre-push")
    if configured.returncode != 1 or path.returncode or (ROOT / path.stdout.strip()).exists():
        raise SystemExit("Existing Git hook configuration: integrate .githooks/pre-push manually.")
    # A new hooks path would silently switch off every other hook already installed.
    folder = (ROOT / path.stdout.strip()).parent
    if folder.is_dir() and any(item.suffix != ".sample" for item in folder.iterdir()):
        raise SystemExit("Existing Git hooks: integrate .githooks/pre-push manually.")
    subprocess.run(["git", "config", "--local", "core.hooksPath", ".githooks"], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Only check the tracked files and role policy")
    parser.add_argument("--skip-codex", action="store_true", help="Leave .codex/config.toml untouched")
    args = parser.parse_args()
    for path in (".bb/AGENTS.md", ".bb/skills/eb-workflow/SKILL.md", "scripts/mcp/claude-config.json",
                 "scripts/mcp/codex-config.toml"):
        if not (ROOT / path).is_file():
            raise SystemExit(f"Missing project file: {path}")
    run("-m", "orchestrator", "roles")
    if args.offline:
        run("scripts/setup-skills.py")
        return
    install_push_guard()
    run("scripts/setup-skills.py", "--gstack")
    flags = [] if args.skip_codex else ["--codex-config"]
    run("scripts/project_mcp.py", "install", *flags)
    run("scripts/project_mcp.py", "smoke")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
