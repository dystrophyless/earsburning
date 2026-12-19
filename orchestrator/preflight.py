"""Check phone runner prerequisites before polling or publishing an Issue."""

from contextlib import contextmanager
import os
import shutil

from orchestrator import bb, checks, delivery, diagnostics


CHECKS = (
    "check_image", "tools", "roles", "agent_identity", "github_account",
    "ssh_account", "clean_checkout", "baseline",
)


class PreflightError(RuntimeError):
    def __init__(self, check: str):
        super().__init__(f"Preflight failed: {check}")
        self.check = check


@contextmanager
def _check(name):
    try:
        yield
    except Exception as inner:
        err = diagnostics.carry(inner, PreflightError(name))
        diagnostics.record_once(err, f"preflight:{name}", name)
        raise err from None


def run(root, mode, *, baseline, seconds, call=delivery.command, which=shutil.which):
    """Require a ready runner and verify the current main checkout at startup."""
    with _check("check_image"):
        image = os.environ.get("EB_CHECK_IMAGE", "")
        delivery.require(image and not image.startswith("-"), "Invalid check image")
        call(root, "docker", "image", "inspect", image)

    with _check("tools"):
        for tool in ("docker", "gitleaks"):
            delivery.require(which(tool), f"Missing {tool}")

    with _check("roles"):
        if mode == "bb":
            bb.check_catalog(bb.routes())
        elif bb.live_routes():
            delivery.require(which("claude"), "Missing Claude CLI")

    with _check("agent_identity"):
        agent_login, _ = delivery.trusted_identity()
        gate_login = delivery.gate_login(root)
        delivery.require(gate_login is not None and gate_login == agent_login, "Wrong agent login")

    with _check("github_account"):
        login = call(root, "gh", "api", "user", "--jq", ".login")
        delivery.require(login == gate_login, "Wrong GitHub login")

    with _check("ssh_account"):
        delivery.require(not delivery.product_transport(), "Expected SSH transport")
        delivery.verify_identity(root, delivery.repository())

    with _check("clean_checkout"):
        delivery.require(not call(root, "git", "status", "--porcelain"), "Dirty checkout")

    if baseline:
        with _check("baseline"):
            call(root, "git", "fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
            head = call(root, "git", "rev-parse", "HEAD")
            main = call(root, "git", "rev-parse", "refs/remotes/origin/main")
            delivery.require(head == main, "Checkout is not at current main")
            delivery.require(all(item["exit_code"] == 0 for item in checks.verify(root, image, seconds)),
                             "Baseline verification failed")
