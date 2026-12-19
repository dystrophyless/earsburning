"""Stand pooler: render the production PgBouncer config with tunable pool sizes.

Also hosts the build-time helpers that render nginx.conf, hash it and record
which digests and tuning each configuration was published with.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

POOL_ENV = {
    "max_client_conn": ("POOL_MAX_CLIENT_CONN", 1, 10000, 100),
    "default_pool_size": ("POOL_DEFAULT_SIZE", 1, 1000, 8),
    "reserve_pool_size": ("POOL_RESERVE_SIZE", 0, 1000, 0),
    "min_pool_size": ("POOL_MIN_SIZE", 0, 1000, 0),
}
TFVARS_POOL = {
    "max_client_conn": "pool_max_client_conn",
    "default_pool_size": "pool_default_size",
    "reserve_pool_size": "pool_reserve_size",
    "min_pool_size": "pool_min_size",
}
NGINX_DEFAULT_WORKER_CONNECTIONS = 512
MARKER_LINE = '        add_header X-Earsburning-Loadtest "fixtures" always;\n'
DIGEST_KEYS = (
    "app_digest", "proxy_stand_digest", "pgbouncer_stand_digest", "seed_digest",
    "k6_digest", "awscli_digest", "adot_digest",
)


def pool_from_env(environ):
    pool = {}
    for key, (name, low, high, default) in POOL_ENV.items():
        raw = environ.get(name, str(default))
        if not re.fullmatch(r"[0-9]{1,5}", raw) or not low <= int(raw) <= high:
            raise SystemExit(f"Invalid {name}: expected an integer from {low} to {high}")
        pool[key] = int(raw)
    return pool


def render(host, pool):
    optional = ""
    if pool["reserve_pool_size"]:
        optional += f"reserve_pool_size = {pool['reserve_pool_size']}\n"
    if pool["min_pool_size"]:
        optional += f"min_pool_size = {pool['min_pool_size']}\n"
    return f"""[databases]
discover = host={host} port=5432 dbname=discover

[pgbouncer]
listen_addr = 127.0.0.1
listen_port = 6432
unix_socket_dir =
auth_type = scram-sha-256
auth_file = /run/pgbouncer/users
pool_mode = transaction
max_client_conn = {pool['max_client_conn']}
default_pool_size = {pool['default_pool_size']}
{optional}server_tls_sslmode = verify-full
server_tls_ca_file = /etc/ssl/rds-ca.pem
"""


def render_nginx(template, values):
    workers = values["worker_connections"]
    replacements = {
        "worker_connections": ""
        if workers == NGINX_DEFAULT_WORKER_CONNECTIONS
        else f" worker_connections {workers}; ",
        "app_rate": values["app_rate"],
        "app_burst": values["app_burst"],
        "auth_rate": values["auth_rate"],
        "auth_burst": values["auth_burst"],
        "marker": MARKER_LINE if values.get("marker") else "",
    }
    return re.sub(r"@(\w+)@", lambda match: str(replacements[match.group(1)]), template)


def nginx_sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tfvars(tuning, config):
    result = {"tuning_config": config}
    for key, name in TFVARS_POOL.items():
        result[name] = tuning["pool"][key]
    return result


def record_config(images_json_path, config, commit, digests, tuning_path, rendered_nginx, label_sha256=None):
    """Merge one configuration's entry into images.json.

    label_sha256 is the hash read from the built image's label. The record is
    refused unless it equals the hash of the rendered nginx.conf.
    """
    if not digests.get("proxy_stand_digest"):
        raise SystemExit("Refusing to record: proxy_stand_digest is missing")
    rendered_sha = nginx_sha256(rendered_nginx)
    if label_sha256 is not None and label_sha256 != rendered_sha:
        raise SystemExit("Refusing to record: nginx hash in the image label does not match the render")
    tuning_bytes = Path(tuning_path).read_bytes()
    tuning = json.loads(tuning_bytes)
    path = Path(images_json_path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if data.get("commit") not in (None, commit):
        data = {}
    data["commit"] = commit
    data.setdefault("configs", {})[config] = {
        "digests": {key: digests[key] for key in DIGEST_KEYS if key in digests},
        "proxyDigest": digests["proxy_stand_digest"],
        "nginx": tuning["nginx"],
        "nginxSha256": rendered_sha,
        "pool": tuning["pool"],
        "tuningSha256": hashlib.sha256(tuning_bytes).hexdigest(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return data


def start():
    host = os.environ["DB_HOST"]
    password = os.environ.pop("PGPASSWORD")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise SystemExit("Invalid RDS hostname")
    if not password or any(char in password for char in "\r\n\x00"):
        raise SystemExit("Invalid database password")
    pool = pool_from_env(os.environ)
    config_name = os.environ.get("EB_TUNING_CONFIG", "")
    if not re.fullmatch(r"[a-z]{1,16}", config_name):
        raise SystemExit("Invalid EB_TUNING_CONFIG")

    os.umask(0o077)
    directory = Path("/run/pgbouncer")
    escaped = password.replace('"', '""')
    (directory / "users").write_text(f'"discover" "{escaped}"\n', encoding="utf-8")
    config = directory / "pgbouncer.ini"
    config.write_text(render(host, pool), encoding="utf-8")
    print(
        f"eb-loadtest pool config={config_name} max_client_conn={pool['max_client_conn']} "
        f"default_pool_size={pool['default_pool_size']} reserve_pool_size={pool['reserve_pool_size']} "
        f"min_pool_size={pool['min_pool_size']}",
        flush=True,
    )
    os.execv("/usr/sbin/pgbouncer", ["pgbouncer", str(config)])


def cli(argv):
    """Build-time commands used by build.sh."""
    command = argv[0] if argv else ""
    if command == "render_nginx":
        template, tuning, out = argv[1:4]
        text = render_nginx(Path(template).read_bytes().decode("utf-8"), json.loads(Path(tuning).read_text())["nginx"])
        Path(out).write_bytes(text.encode("utf-8"))
        print(nginx_sha256(text))
    elif command == "tfvars":
        tuning, config, out = argv[1:4]
        Path(out).write_text(json.dumps(tfvars(json.loads(Path(tuning).read_text()), config), indent=2) + "\n")
    elif command == "record_config":
        images_json, config, commit, tuning, nginx_path, label_sha, digests_json = argv[1:8]
        record_config(
            images_json, config, commit, json.loads(Path(digests_json).read_text()), tuning,
            Path(nginx_path).read_bytes().decode("utf-8"), label_sha,
        )
    else:
        raise SystemExit("Usage: pgbouncer.py render_nginx|tfvars|record_config ...")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cli(sys.argv[1:])
    else:
        start()
