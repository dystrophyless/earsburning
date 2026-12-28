#!/usr/bin/env bash
set -euo pipefail
umask 077

if [ "$(id -u)" -ne 0 ]; then
    echo "Run bootstrap.sh as root." >&2
    exit 1
fi

REPO_DIR="/opt/earsburning"
RELEASER_DIR="/opt/earsburning-releaser"
SERVER_DIR="${REPO_DIR}/infra/server"
CONFIG_DIR="/etc/earsburning"
STATE_DIR="/var/lib/earsburning"
BACKUP_DIR="${STATE_DIR}/backups"
PUBLIC_DIR="${STATE_DIR}/public"
SWAP_FILE="/swapfile"
JOURNALD_DROPIN_DIR="/etc/systemd/journald.conf.d"
JOURNALD_DROPIN="${JOURNALD_DROPIN_DIR}/zz-earsburning.conf"
OLD_JOURNALD_DROPIN="${JOURNALD_DROPIN_DIR}/earsburning.conf"

if [ ! -d "${SERVER_DIR}" ]; then
    echo "Expected repository clone at ${REPO_DIR}." >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq docker.io docker-compose-v2 git
systemctl enable --now docker

if [ ! -e "${SWAP_FILE}" ] && [ -z "$(swapon --show --noheadings)" ]; then
    if ! fallocate -l 2G "${SWAP_FILE}" 2>/dev/null; then
        dd if=/dev/zero of="${SWAP_FILE}" bs=1M count=2048 status=none
    fi
    chmod 0600 "${SWAP_FILE}"
    mkswap "${SWAP_FILE}" >/dev/null
fi
if [ -f "${SWAP_FILE}" ]; then
    chmod 0600 "${SWAP_FILE}"
    if ! swapon --show=NAME --noheadings | grep -Fxq "${SWAP_FILE}"; then
        swapon "${SWAP_FILE}"
    fi
    if ! grep -qE "^${SWAP_FILE}[[:space:]]" /etc/fstab; then
        echo "${SWAP_FILE} none swap sw 0 0" >> /etc/fstab
    fi
fi

install -d -m 0755 "${JOURNALD_DROPIN_DIR}"
cat >"${JOURNALD_DROPIN}" <<'EOF'
[Journal]
SystemMaxUse=500M
MaxRetentionSec=14day
ForwardToSyslog=no
EOF
chmod 0644 "${JOURNALD_DROPIN}"
rm -f "${OLD_JOURNALD_DROPIN}"
systemctl restart systemd-journald

install -d -m 0700 "${CONFIG_DIR}" "${STATE_DIR}" "${BACKUP_DIR}"
install -d -m 0755 "${PUBLIC_DIR}"

if [ ! -d "${RELEASER_DIR}/.git" ]; then
    origin_url="$(git -C "${REPO_DIR}" config --get remote.origin.url)"
    if [ -z "${origin_url}" ]; then
        echo "Unable to read git remote 'origin' URL from ${REPO_DIR}." >&2
        exit 1
    fi
    git clone --branch main --single-branch "${origin_url}" "${RELEASER_DIR}"
fi

for name in app db backup server; do
    src="${SERVER_DIR}/${name}.env.example"
    dst="${CONFIG_DIR}/${name}.env"
    if [ ! -f "${dst}" ]; then
        install -m 0600 "${src}" "${dst}"
    else
        chmod 0600 "${dst}"
    fi
done

python3 - "${REPO_DIR}" "${CONFIG_DIR}" <<'PY'
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

repo_dir = Path(sys.argv[1])
config_dir = Path(sys.argv[2])

app_env = config_dir / "app.env"
db_env = config_dir / "db.env"
server_env = config_dir / "server.env"


def read_kv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def set_keys(path: Path, updates: dict[str, str]) -> None:
    if not updates:
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        key_part = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key_part in updates:
            out.append(f"{key_part}={updates[key_part]}")
            seen.add(key_part)
        else:
            out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")
    payload = ("\n".join(out) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(payload)
        os.replace(tmp_name, path)
    except Exception:
        if fd >= 0:
            os.close(fd)
        Path(tmp_name).unlink(missing_ok=True)
        raise


def image_repo_from_origin(repo: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), "config", "--get", "remote.origin.url"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit("Unable to read git remote 'origin' URL.")
    remote = result.stdout.strip()
    scp_match = re.fullmatch(r"[^@\s/]+@github\.com:([^/]+)/([^/]+?)(?:\.git)?/?", remote, flags=re.IGNORECASE)
    if scp_match:
        owner, name = scp_match.group(1), scp_match.group(2)
        return f"ghcr.io/{owner}/{name}".lower()
    parsed = urlsplit(remote)
    if parsed.scheme.lower() in {"http", "https", "ssh", "git"} and (parsed.hostname or "").lower() == "github.com":
        path_match = re.fullmatch(r"/([^/]+)/([^/]+?)(?:\.git)?/?", parsed.path)
        if path_match:
            owner, name = path_match.group(1), path_match.group(2)
            return f"ghcr.io/{owner}/{name}".lower()
    raise SystemExit("Git remote 'origin' is not a recognized GitHub repository URL.")


app_values = read_kv(app_env)
db_values = read_kv(db_env)
server_values = read_kv(server_env)

app_updates: dict[str, str] = {}
db_updates: dict[str, str] = {}
server_updates: dict[str, str] = {}

pg_password = app_values.get("PGPASSWORD", "")
postgres_password = db_values.get("POSTGRES_PASSWORD", "")
if not pg_password and not postgres_password:
    generated = secrets.token_hex(32)
    app_updates["PGPASSWORD"] = generated
    db_updates["POSTGRES_PASSWORD"] = generated
elif not pg_password:
    app_updates["PGPASSWORD"] = postgres_password
elif not postgres_password:
    db_updates["POSTGRES_PASSWORD"] = pg_password
elif pg_password != postgres_password:
    print("Warning: PGPASSWORD and POSTGRES_PASSWORD differ; leaving existing values unchanged.", file=sys.stderr)

if not app_values.get("EB_LOG_KEY", ""):
    app_updates["EB_LOG_KEY"] = secrets.token_hex(32)

if not server_values.get("EB_IMAGE_REPO", ""):
    server_updates["EB_IMAGE_REPO"] = image_repo_from_origin(repo_dir)

set_keys(app_env, app_updates)
set_keys(db_env, db_updates)
set_keys(server_env, server_updates)
PY

install -m 0644 "${SERVER_DIR}/eb-backup.service" /etc/systemd/system/eb-backup.service
install -m 0644 "${SERVER_DIR}/eb-backup.timer" /etc/systemd/system/eb-backup.timer
install -m 0644 "${SERVER_DIR}/eb-release.service" /etc/systemd/system/eb-release.service
install -m 0644 "${SERVER_DIR}/eb-release.timer" /etc/systemd/system/eb-release.timer
systemctl daemon-reload
systemctl enable --now eb-backup.timer
systemctl enable --now eb-release.timer

echo "Bootstrap complete. Fill any empty keys in ${CONFIG_DIR}/*.env before running release.py."
