"""Check the tracked bundle offline. Install gstack only on request."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents/skills"
SOURCE = ROOT / ".claude/skills/gstack"
CLAUDE = ROOT / ".claude/skills"


def claude_skills():
    """Every project skill in .agents/skills. gstack is installed separately with its own entry."""
    return sorted(path.parent.name for path in local(SKILLS).glob("*/SKILL.md")
                  if not path.parent.name.startswith("gstack"))


def local(path):
    if not path.resolve().is_relative_to(ROOT):
        raise ValueError(f"Path leaves checkout: {path}")
    return path


def check_bundle(lock):
    hashes = lock["superpowers"]["sha256"]
    if "superpowers-LICENSE" not in hashes or sum(k.endswith("/SKILL.md") for k in hashes) != 6:
        raise ValueError("Incomplete Superpowers lock")
    for name, expected in hashes.items():
        raw = local(SKILLS / name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Superpowers content changed: {name}")
    for name in ("eb-groom-issue", "eb-qa-evidence"):
        for path in ("SKILL.md", "scripts/check.py"):
            if not local(SKILLS / name / path).is_file():
                raise ValueError(f"Missing {name}/{path}")
    check_claude()
    print("Offline bundle verified: Superpowers, both project checks and Claude Code entries.")


def claude_entry(name):
    """A thin Claude Code entry that points at the single tracked copy in .agents/skills."""
    text = local(SKILLS / name / "SKILL.md").read_text(encoding="utf8").replace("\r\n", "\n")
    parts = text.split("---\n", 2)
    if len(parts) != 3 or parts[0] or f"name: {name}\n" not in parts[1]:
        raise ValueError(f"Invalid skill header: {name}")
    return (f"---\n{parts[1]}---\n\n"
            f"Project skill. Read and follow `.agents/skills/{name}/SKILL.md` from the repository root.\n"
            f"Its helper files are in the same folder.\n")


def check_claude(write=False):
    names = claude_skills()
    extra = sorted(path.parent.name for path in CLAUDE.glob("*/SKILL.md")
                   if path.parent.name not in names and path.parent.name != "gstack")
    if extra and not write:
        raise ValueError(f"Claude Code entry without a project skill: {', '.join(extra)}")
    for name in names:
        path = local(CLAUDE / name / "SKILL.md")
        expected = claude_entry(name)
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf8", newline="\n")
        elif not path.is_file() or path.read_text(encoding="utf8").replace("\r\n", "\n") != expected:
            raise ValueError(f"Stale Claude Code entry: {name}. Run setup-skills.py --write-claude")


def check_gstack(pin):
    if not local(SOURCE / ".git").is_dir():
        raise ValueError("No local gstack source. Run python scripts/setup-skills.py --gstack")
    head = subprocess.check_output(["git", "-C", SOURCE, "rev-parse", "HEAD"], text=True)
    if head.strip() != pin["commit"]:
        raise ValueError("Unrecognized gstack revision")
    runtime = SKILLS / "gstack"
    if (local(runtime / "VERSION").read_text().strip() != pin["release"].removeprefix("v")
            or not local(runtime / "bin/gstack-skill-start").is_file()):
        raise ValueError("Missing or outdated project gstack runtime")
    for name in pin["reviews"]:
        skill = SKILLS / ("gstack-" + name)
        manifest = local(SOURCE / name / "sections/manifest.json")
        sections = json.loads(manifest.read_text(encoding="utf8"))["sections"]
        # The Codex renderer can inline design review and omit runner-only checklists.
        router = local(skill / "SKILL.md").read_text(encoding="utf8")
        required = ["sections/preamble.md"]
        for section in sections:
            if section.get("runner_only"):
                continue
            if (name == "plan-design-review" and section["id"] == "review-sections"
                    and "## Review Sections (7 passes, after scope is agreed)" in router):
                continue
            required.append("sections/" + section["file"])
        for entry in required:
            if not local(skill / entry).is_file():
                raise ValueError(f"Missing gstack review file: {name}/{entry}")
    print("Local gstack runtime and four product reviews verified.")


def install_gstack():
    bash = "bash"
    if os.name == "nt":
        # Avoid the Windows System32 WSL shim when called from PowerShell.
        git = shutil.which("git")
        candidate = Path(git).resolve().parents[1] / "bin/bash.exe" if git else None
        if not candidate or not candidate.is_file():
            raise ValueError("Install Git for Windows with Git Bash first")
        bash = str(candidate)
    local(SOURCE)
    local(SKILLS)
    home = local(ROOT / ".runs/gstack-home")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ("GSTACK_", "BB_", "EB_", "CLAUDE_", "CODEX_", "ANTHROPIC_", "OPENAI_", "GH_", "GITHUB_")
    )}
    env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(home / ".codex"),
               CLAUDE_CONFIG_DIR=str(home / ".claude"), GIT_TERMINAL_PROMPT="0")
    subprocess.run([bash, "scripts/install-gstack.sh"], cwd=ROOT, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--gstack", action="store_true", help="Install and verify the optional review runtime")
    flags.add_argument("--verify-gstack", action="store_true", help="Check the local review runtime offline")
    flags.add_argument("--write-claude", action="store_true", help="Regenerate the Claude Code skill entries")
    args = parser.parse_args()
    lock = json.loads((ROOT / "scripts/skills-lock.json").read_text(encoding="utf8"))
    if args.write_claude:
        check_claude(write=True)
    check_bundle(lock)
    if args.gstack:
        install_gstack()
    if args.gstack or args.verify_gstack:
        check_gstack(lock["gstack"])


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Project skill setup failed: {exc}")
