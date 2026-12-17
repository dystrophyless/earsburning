"""Run a fixed verification suite without giving candidate code host credentials."""
import re
import subprocess
from pathlib import Path

SUITE = (
    ("ruff", "check", "--isolated", "orchestrator",
     ".agents/skills/eb-groom-issue", ".agents/skills/eb-qa-evidence",
     "discover", "landing"),
    ("python", "-B", "-m", "unittest", "discover", "-s", "orchestrator", "-t", "."),
    # Product code: the Discover backend and the landing Python server.
    # Adding a product directory here is a reviewed change to this suite.
    ("python", "-B", "-m", "unittest", "discover", "-s", "discover", "-p", "test_*.py"),
    ("python", "-B", "-m", "unittest", "landing.test_server"),
    ("node", "--test", ".github/scripts/issue-workflow.test.mjs"),
)


def verify(tree: Path, image: str, timeout: int):
    if not re.fullmatch(r"(?:[a-z0-9][a-z0-9./:_-]*@)?sha256:[a-f0-9]{64}", image):
        raise ValueError("Expected a preloaded digest-pinned verification image")
    results = []
    for args in SUITE:
        proc = subprocess.run([
            "docker", "run", "--rm", "--pull=never", "--network=none",
            "--read-only", "--user=65534:65534", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--pids-limit=128",
            "--memory=1g", "--cpus=2", "--tmpfs=/tmp:rw,size=128m",
            "--env=RUFF_NO_CACHE=true", "--env=HOME=/tmp",
            "--mount", f"type=bind,src={tree},dst=/src,readonly", "-w", "/src",
            "--entrypoint", "timeout", image, str(timeout), *args
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout + 30)
        if proc.returncode in (125, 126, 127):
            raise RuntimeError("Verification infrastructure failed")
        results.append({"command": " ".join(args), "exit_code": proc.returncode})
    return results
