"""Release a verified origin/main commit onto the single production server."""

from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

import backup
import common

SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _write_release_env(settings: common.Settings, tag: str) -> None:
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    target = settings.state_dir / "release.env"
    fd, tmp_name = tempfile.mkstemp(
        prefix=".release.",
        suffix=".tmp",
        dir=settings.state_dir,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(f"EB_IMAGE_TAG={tag}\n")
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _git(repo_dir: Path, run: Callable[..., Any], *args: str) -> Any:
    return run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _current_head(repo_dir: Path, run: Callable[..., Any]) -> str:
    branch = _git(repo_dir, run, "symbolic-ref", "--short", "-q", "HEAD")
    name = (branch.stdout or "").strip() if branch.returncode == 0 else ""
    if name:
        return name
    commit = _git(repo_dir, run, "rev-parse", "HEAD")
    return (commit.stdout or "").strip() if commit.returncode == 0 else ""


def _restore_checkout(repo_dir: Path, head: str, run: Callable[..., Any]) -> bool:
    """Check out head again; False means the tree still holds the failed target."""
    if not head:
        return True
    if SHA_RE.match(head):
        restored = _git(repo_dir, run, "checkout", "--detach", head)
    else:
        restored = _git(repo_dir, run, "checkout", head)
    if restored.returncode != 0:
        print(
            "release warning: git checkout of the previous commit failed "
            f"(exit {restored.returncode})",
            file=sys.stderr,
        )
        return False
    return True


def _compose_quiet(
    settings: common.Settings,
    tag: str,
    run: Callable[..., Any],
    *args: str,
) -> Any:
    return run(
        common.compose(settings, tag, *args),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def _ensure_certificate(
    settings: common.Settings,
    sha: str,
    server_env: dict[str, str],
    run: Callable[..., Any],
) -> bool:
    cert_path = f"/etc/letsencrypt/live/{settings.domain}/fullchain.pem"
    existing = _compose_quiet(
        settings,
        sha,
        run,
        "run",
        "--rm",
        "--no-deps",
        "--entrypoint",
        "test",
        "certbot",
        "-s",
        cert_path,
    )
    if existing.returncode == 0:
        return True

    acme_email = server_env.get("EB_ACME_EMAIL", "")
    acme_server = (
        os.environ.get("EB_ACME_SERVER")
        or server_env.get("EB_ACME_SERVER")
        or ""
    ).strip()
    args = [
        "run",
        "--rm",
        "--no-deps",
        "--entrypoint",
        "certbot",
        "certbot",
        "certonly",
        "--standalone",
        "--non-interactive",
        "--agree-tos",
        "--email",
        acme_email,
        "-d",
        settings.domain,
        "-d",
        f"www.{settings.domain}",
    ]
    if acme_server:
        args.extend(["--server", acme_server])
    issued = _compose_quiet(settings, sha, run, *args)
    return issued.returncode == 0


def _prune_old_images(
    settings: common.Settings,
    keep_tags: set[str],
    run: Callable[..., Any],
) -> None:
    if not settings.image_repo:
        return
    for repo in (f"{settings.image_repo}-app", f"{settings.image_repo}-proxy"):
        listed = run(
            ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}", repo],
            capture_output=True,
            text=True,
            check=False,
        )
        if listed.returncode != 0 or not listed.stdout:
            continue
        for line in listed.stdout.splitlines():
            ref = line.strip()
            if not ref or ":" not in ref:
                continue
            img_repo, img_tag = ref.rsplit(":", 1)
            if img_repo != repo or img_tag in keep_tags or img_tag == "<none>":
                continue
            run(
                ["docker", "rmi", ref],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )


def _rollback_or_stop(
    settings: common.Settings,
    sha: str,
    previous: str | None,
    prev_head: str,
    run: Callable[..., Any],
    check: Callable[..., bool],
) -> tuple[int, str, bool]:
    """Return the exit code, the message and whether the checkout was restored."""
    checkout_ok = _restore_checkout(settings.repo_dir, prev_head or (previous or ""), run)
    if previous:
        restored = _compose_quiet(
            settings,
            previous,
            run,
            "up",
            "-d",
            "app",
            "proxy",
            "certbot",
        )
        if checkout_ok and restored.returncode == 0 and check(settings, previous, run=run):
            return (
                1,
                f"release failed for {sha}; previous version {previous} restored and healthy",
                checkout_ok,
            )
        return (
            3,
            f"release failed for {sha}; restoring previous version {previous} also failed",
            checkout_ok,
        )

    stopped = _compose_quiet(settings, sha, run, "stop", "app")
    if stopped.returncode != 0:
        return (3, f"first release failed for {sha}; the app could not be stopped", checkout_ok)
    if not checkout_ok:
        return (3, f"first release failed for {sha}; the checkout was not restored", checkout_ok)
    return (1, f"first release failed for {sha}; app stopped", checkout_ok)


def _rerun_prepare(prepare: Callable[[], None]) -> bool:
    try:
        prepare()
    except Exception as exc:
        print(
            f"release warning: restore prepare step failed ({type(exc).__name__})",
            file=sys.stderr,
        )
        return False
    return True


def release(
    sha: str,
    settings: common.Settings,
    run: Callable[..., Any] = subprocess.run,
    check: Callable[..., bool] = common.healthy,
    take_backup: Callable[..., str] = backup.backup,
    prepare: Callable[[], None] | None = None,
) -> int:
    """Release commit sha under the operations lock.

    Exit codes:
      0 - released
      2 - busy or refused before switching services (running version unchanged)
      1 - new version failed, previous restored and healthy (or first release app stopped)
      3 - restoring the previous version or its host configuration failed
    """
    try:
        lock_ctx = common.operations_lock(settings, wait=0.0)
        lock_ctx.__enter__()
    except common.Busy as exc:
        print(f"release refused: {exc}", file=sys.stderr)
        return 2

    checked_out = False
    prepare_called = False
    prev_head = ""

    def _rerun_prepare_once() -> bool:
        nonlocal prepare_called
        if prepare_called and prepare is not None:
            prepare_called = False
            return _rerun_prepare(prepare)
        return True

    def _refuse(reason: str) -> int:
        """Undo a release refused before the services were switched."""
        if not _restore_checkout(settings.repo_dir, prev_head, run) and prepare_called:
            # The tree still holds the target, so prepare would apply it again.
            print(
                f"release failed for {sha}; host configuration was not restored: {reason}",
                file=sys.stderr,
            )
            return 3
        _rerun_prepare_once()
        print(f"release refused: {reason}", file=sys.stderr)
        return 2

    try:
        if not SHA_RE.match(sha):
            print("release refused: commit sha must be 40 lowercase hex characters", file=sys.stderr)
            return 2

        try:
            missing = common.missing_keys(settings.config_dir)
        except common.Refused as exc:
            print(f"release refused: {exc}", file=sys.stderr)
            return 2
        if missing:
            print(
                "release refused: missing configuration keys: " + ", ".join(missing),
                file=sys.stderr,
            )
            return 2

        server_env = common.read_env(settings.config_dir / "server.env")
        previous = common.current_release(settings)

        fetched = _git(settings.repo_dir, run, "fetch", "origin", "main")
        if fetched.returncode != 0:
            print(f"release refused: git fetch failed (exit {fetched.returncode})", file=sys.stderr)
            return 2

        ancestor = _git(
            settings.repo_dir,
            run,
            "merge-base",
            "--is-ancestor",
            sha,
            "origin/main",
        )
        if ancestor.returncode != 0:
            print(f"release refused: {sha} is not on origin/main", file=sys.stderr)
            return 2

        if previous:
            lock_file = settings.repo_dir / ".git" / "index.lock"
            try:
                lock_file.unlink(missing_ok=True)
            except OSError as exc:
                print(
                    f"release refused: could not remove git index.lock ({type(exc).__name__})",
                    file=sys.stderr,
                )
                return 2
            reset = _git(settings.repo_dir, run, "checkout", "--force", "--detach", previous)
            if reset.returncode != 0:
                print(
                    f"release refused: git checkout failed (exit {reset.returncode})",
                    file=sys.stderr,
                )
                return 2
            prev_head = previous
        else:
            prev_head = _current_head(settings.repo_dir, run)

        checkout = _git(settings.repo_dir, run, "checkout", "--detach", sha)
        if checkout.returncode != 0:
            print(
                f"release refused: git checkout failed (exit {checkout.returncode})",
                file=sys.stderr,
            )
            return 2
        checked_out = True

        pulled = _compose_quiet(settings, sha, run, "pull", "app", "proxy")
        if pulled.returncode != 0:
            return _refuse(f"image pull failed (exit {pulled.returncode})")

        if previous:
            try:
                take_backup(settings, run, backup.http_ping, backup.utc_now)
            except Exception as exc:
                return _refuse(f"pre-release backup failed: {exc}")

        if prepare is not None:
            prepare_called = True
            prepare()

        db_up = _compose_quiet(settings, sha, run, "up", "-d", "--wait", "postgres")
        if db_up.returncode != 0:
            return _refuse(f"postgres startup failed (exit {db_up.returncode})")

        migrated = _compose_quiet(settings, sha, run, "run", "--rm", "--no-deps", "migrate")
        if migrated.returncode != 0:
            return _refuse(f"migration failed (exit {migrated.returncode})")

        if not _ensure_certificate(settings, sha, server_env, run):
            return _refuse("TLS certificate check or issuance failed")

        started = _compose_quiet(
            settings,
            sha,
            run,
            "up",
            "-d",
            "app",
            "proxy",
            "certbot",
        )
        if started.returncode != 0 or not check(settings, sha, run=run):
            rc, message, checkout_ok = _rollback_or_stop(
                settings, sha, previous, prev_head, run, check
            )
            if not checkout_ok:
                # prepare would apply the failed target's host configuration again.
                prepare_called = False
            prepare_restored = _rerun_prepare_once()
            if not prepare_restored:
                if rc == 3:
                    print(message, file=sys.stderr)
                print(
                    f"release failed for {sha}; restoring host configuration also failed",
                    file=sys.stderr,
                )
                return 3
            print(message, file=sys.stderr)
            return rc

        _write_release_env(settings, sha)
        keep = {sha}
        if previous:
            keep.add(previous)
        _prune_old_images(settings, keep, run)
        print(f"released {sha}")
        return 0
    except common.Refused as exc:
        if checked_out:
            return _refuse(str(exc))
        print(f"release refused: {exc}", file=sys.stderr)
        return 2
    finally:
        lock_ctx.__exit__(None, None, None)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: release.py <40-hex-commit-sha>", file=sys.stderr)
        return 2
    try:
        settings = common.load_settings()
    except common.Refused as exc:
        print(f"release refused: {exc}", file=sys.stderr)
        return 2
    return release(args[0], settings)


if __name__ == "__main__":
    raise SystemExit(main())
