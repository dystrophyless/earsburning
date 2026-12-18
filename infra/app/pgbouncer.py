"""Render the task-local pooler configuration and start PgBouncer."""
import os
import re
from pathlib import Path


def main():
    host = os.environ["DB_HOST"]
    password = os.environ.pop("PGPASSWORD")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise SystemExit("Invalid RDS hostname")
    if not password or any(char in password for char in "\r\n\x00"):
        raise SystemExit("Invalid database password")

    os.umask(0o077)
    directory = Path("/run/pgbouncer")
    escaped = password.replace('"', '""')
    (directory / "users").write_text(f'"discover" "{escaped}"\n', encoding="utf-8")
    config = directory / "pgbouncer.ini"
    config.write_text(f"""[databases]
discover = host={host} port=5432 dbname=discover

[pgbouncer]
listen_addr = 127.0.0.1
listen_port = 6432
unix_socket_dir =
auth_type = scram-sha-256
auth_file = /run/pgbouncer/users
pool_mode = transaction
max_client_conn = 100
default_pool_size = 8
server_tls_sslmode = verify-full
server_tls_ca_file = /etc/ssl/rds-ca.pem
""", encoding="utf-8")
    os.execv("/usr/sbin/pgbouncer", ["pgbouncer", str(config)])


if __name__ == "__main__":
    main()
