"""Daily PostgreSQL dump, verification, S3 upload, and heartbeat ping."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import math
import os
import subprocess
import sys
from typing import Any
import urllib.error
import urllib.request

import common

DEFAULT_LOCK_WAIT_SECONDS = 3600.0


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def http_ping(url: str) -> None:
    """Send a heartbeat GET request without exposing the URL in errors."""
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"backup ping failed with HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError):
        raise RuntimeError("backup ping failed") from None
    if not (200 <= status < 300):
        raise RuntimeError(f"backup ping failed with HTTP {status}")


def _require_backup_env(settings: common.Settings) -> tuple[str, str]:
    backup_env_path = settings.config_dir / "backup.env"
    if not backup_env_path.is_file():
        raise common.Refused("missing backup.env: EB_BACKUP_BUCKET, EB_BACKUP_PING_URL")
    env = common.read_env(backup_env_path)
    missing = [
        f"backup.env: {key}"
        for key in ("EB_BACKUP_BUCKET", "EB_BACKUP_PING_URL")
        if not env.get(key)
    ]
    if missing:
        raise common.Refused("missing configuration keys: " + ", ".join(missing))
    return env["EB_BACKUP_BUCKET"], env["EB_BACKUP_PING_URL"]


def backup(
    settings: common.Settings,
    run: Callable[..., Any] = subprocess.run,
    ping: Callable[[str], Any] = http_ping,
    now: Callable[[], datetime] = utc_now,
) -> str:
    """Create, verify, upload, and ping a database backup.

    The caller must already hold common.operations_lock(settings).
    Returns the uploaded S3 object key.
    """
    bucket, ping_url = _require_backup_env(settings)
    timestamp = now()
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    else:
        timestamp = timestamp.astimezone(timezone.utc)
    name = f"earsburning-{timestamp.strftime('%Y%m%dT%H%M%SZ')}.dump"
    object_key = f"db/{name}"
    backups_dir = settings.state_dir / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    local_path = backups_dir / name
    tag = common.current_release(settings) or "backup"

    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_TRUNC
        | getattr(os, "O_BINARY", 0)
    )
    try:
        fd = os.open(local_path, flags, 0o600)
        with os.fdopen(fd, "wb") as dump_fh:
            dump_res = run(
                common.compose(
                    settings,
                    tag,
                    "exec",
                    "-T",
                    "postgres",
                    "pg_dump",
                    "-U",
                    "discover",
                    "-Fc",
                    "discover",
                ),
                stdout=dump_fh,
                stderr=subprocess.PIPE,
                check=False,
            )
        if dump_res.returncode != 0:
            raise RuntimeError(f"pg_dump failed (exit {dump_res.returncode})")
        if not local_path.is_file() or local_path.stat().st_size == 0:
            raise RuntimeError("pg_dump produced an empty backup")

        with local_path.open("rb") as verify_fh:
            check_res = run(
                common.compose(
                    settings,
                    tag,
                    "exec",
                    "-T",
                    "postgres",
                    "pg_restore",
                    "--list",
                ),
                stdin=verify_fh,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=False,
            )
        if check_res.returncode != 0:
            raise RuntimeError(f"pg_restore --list failed (exit {check_res.returncode})")

        upload_res = run(
            common.compose(
                settings,
                tag,
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "awscli",
                "s3",
                "cp",
                f"/backups/{name}",
                f"s3://{bucket}/{object_key}",
            ),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
        )
        if upload_res.returncode != 0:
            raise RuntimeError(f"backup upload failed (exit {upload_res.returncode})")

        ping(ping_url)
        return object_key
    finally:
        local_path.unlink(missing_ok=True)


def _lock_wait_seconds() -> float:
    raw = os.environ.get("EB_BACKUP_LOCK_WAIT", "").strip()
    if not raw:
        return DEFAULT_LOCK_WAIT_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise common.Refused("EB_BACKUP_LOCK_WAIT must be a non-negative number") from exc
    if not math.isfinite(value) or value < 0:
        raise common.Refused("EB_BACKUP_LOCK_WAIT must be a non-negative number")
    return value


def main() -> int:
    try:
        wait = _lock_wait_seconds()
        settings = common.load_settings()
        with common.operations_lock(settings, wait=wait):
            key = backup(settings)
    except common.Refused as exc:
        print(f"backup refused: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"backup failed: {exc}", file=sys.stderr)
        return 1
    print(f"backup uploaded: {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
