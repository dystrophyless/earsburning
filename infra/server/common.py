"""Shared helpers for single-server production operations."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
import errno
import http.client
import os
from pathlib import Path
import socket
import ssl
import subprocess
import time
from typing import Any

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parents[1]
DEFAULT_CONFIG_DIR = Path("/etc/earsburning")
DEFAULT_STATE_DIR = Path("/var/lib/earsburning")
OPTIONAL_KEYS = frozenset({"EB_ACME_SERVER"})
LOCK_POLL_SECONDS = 0.25

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None  # type: ignore[assignment]


class Refused(Exception):
    """Raised when an operation is refused before modifying running services."""


class Busy(Refused):
    """Raised when another operation holds the server operations lock."""


@dataclass(frozen=True)
class Settings:
    repo_dir: Path
    config_dir: Path
    state_dir: Path
    domain: str
    image_repo: str


def read_env(path: Path) -> dict[str, str]:
    """Read a plain KEY=VALUE env file without ever including values in errors."""
    values: dict[str, str] = {}
    with path.open("r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise Refused(f"{path.name}:{lineno}: expected KEY=VALUE")
            key, value = line.split("=", 1)
            key = key.strip()
            if not key:
                raise Refused(f"{path.name}:{lineno}: empty key name")
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            values[key] = value
    return values


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Load Settings from the environment and server.env."""
    env = os.environ if environ is None else environ
    config_dir = Path(env.get("EB_CONFIG_DIR") or DEFAULT_CONFIG_DIR)
    state_dir = Path(env.get("EB_STATE_DIR") or DEFAULT_STATE_DIR)
    server_env_path = config_dir / "server.env"
    server_env = read_env(server_env_path) if server_env_path.is_file() else {}
    return Settings(
        repo_dir=REPO_DIR,
        config_dir=config_dir,
        state_dir=state_dir,
        domain=server_env.get("EB_DOMAIN", ""),
        image_repo=server_env.get("EB_IMAGE_REPO", ""),
    )


def missing_keys(config_dir: Path) -> list[str]:
    """Return missing required keys formatted as '<file>: <KEY>', never values."""
    examples = sorted(SERVER_DIR.glob("*.env.example"))
    if not examples:
        raise Refused(f"no *.env.example files found in {SERVER_DIR}")

    missing: list[str] = []
    config_path = Path(config_dir)
    for example in examples:
        env_name = example.name.removesuffix(".example")
        required = [key for key in read_env(example) if key not in OPTIONAL_KEYS]
        target = config_path / env_name
        values = read_env(target) if target.is_file() else {}
        for key in required:
            if not values.get(key):
                missing.append(f"{env_name}: {key}")
    return missing


def _try_lock_fd(fd: int) -> bool:
    if fcntl is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                return False
            raise
    if msvcrt is not None:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLOCK):
                return False
            raise
    raise RuntimeError("no supported OS file-locking module available")


def _unlock_fd(fd: int) -> None:
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
    elif msvcrt is not None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


@contextmanager
def operations_lock(settings: Settings, wait: float = 0.0) -> Iterator[None]:
    """Acquire an exclusive OS lock on <state>/operations.lock."""
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = settings.state_dir / "operations.lock"
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0)
    fd = os.open(lock_path, flags, 0o600)
    deadline = time.monotonic() + max(0.0, wait)
    locked = False
    try:
        while True:
            if _try_lock_fd(fd):
                locked = True
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Busy(f"another operation holds {lock_path}")
            time.sleep(min(LOCK_POLL_SECONDS, remaining))
        yield
    finally:
        try:
            if locked:
                _unlock_fd(fd)
        finally:
            os.close(fd)


def compose(settings: Settings, tag: str, *args: str) -> list[str]:
    """Build a docker compose command targeting the server stack."""
    cmd = [
        "env",
        f"EB_IMAGE_TAG={tag}",
        "docker",
        "compose",
        "--env-file",
        str(settings.config_dir / "server.env"),
        "-f",
        str(settings.repo_dir / "infra" / "server" / "compose.yaml"),
    ]
    extra = os.environ.get("EB_COMPOSE_EXTRA", "")
    if extra:
        for part in extra.split(os.pathsep):
            item = part.strip()
            if item:
                cmd.extend(["-f", item])
    cmd.extend(args)
    return cmd


def current_release(settings: Settings) -> str | None:
    """Return EB_IMAGE_TAG from <state>/release.env, or None if absent."""
    release_file = settings.state_dir / "release.env"
    if not release_file.is_file():
        return None
    env = read_env(release_file)
    return env.get("EB_IMAGE_TAG") or None


def _app_runs_tag(
    settings: Settings,
    tag: str,
    run: Callable[..., Any],
) -> bool:
    ps = run(
        compose(settings, tag, "ps", "-q", "app"),
        capture_output=True,
        text=True,
        check=False,
    )
    if ps.returncode != 0:
        return False
    container_id = (ps.stdout or "").strip().splitlines()
    if not container_id or not container_id[0].strip():
        return False

    inspected = run(
        [
            "docker",
            "inspect",
            "--format",
            "{{.State.Running}} {{.Config.Image}}",
            container_id[0].strip(),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if inspected.returncode != 0:
        return False
    parts = (inspected.stdout or "").strip().split(None, 1)
    if len(parts) != 2 or parts[0] != "true":
        return False
    image = parts[1]
    if settings.image_repo:
        return image == f"{settings.image_repo}-app:{tag}"
    return image.endswith(f":{tag}")


def _healthz_ok(settings: Settings) -> bool:
    if not settings.domain:
        return False
    cafile = os.environ.get("EB_CA_FILE") or None
    context = ssl.create_default_context(cafile=cafile)
    raw_sock = socket.create_connection(("127.0.0.1", 443), timeout=5.0)
    try:
        tls_sock = context.wrap_socket(raw_sock, server_hostname=settings.domain)
    except Exception:
        raw_sock.close()
        raise

    conn = http.client.HTTPSConnection(
        settings.domain,
        port=443,
        context=context,
        timeout=5.0,
    )
    conn.sock = tls_sock
    try:
        conn.request("GET", "/healthz", headers={"Host": settings.domain})
        response = conn.getresponse()
        response.read()
        return response.status == 200
    finally:
        conn.close()


def healthy(
    settings: Settings,
    tag: str,
    run: Callable[..., Any] = subprocess.run,
    attempts: int = 24,
    delay: float = 5.0,
) -> bool:
    """Return True when app runs tag and https://<domain>/healthz returns 200."""
    total = max(1, attempts)
    for attempt in range(total):
        try:
            if _app_runs_tag(settings, tag, run) and _healthz_ok(settings):
                return True
        except (OSError, ssl.SSLError, http.client.HTTPException):
            pass
        if attempt < total - 1 and delay > 0:
            time.sleep(delay)
    return False
