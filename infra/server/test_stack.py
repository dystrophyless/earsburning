"""End-to-end integration test for the single-server Docker Compose stack.

Skipped unless EB_STACK_TEST=1; fails instead of skipping when EB_REQUIRE_INTEGRATION=1.
Requires Linux Docker with host networking, earsburning.test and www.earsburning.test
mapped to 127.0.0.1, and pre-built images eb-app:<sha> and eb-proxy:<sha>.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import common
import release
import restore

SERVER_DIR = Path(__file__).resolve().parent
REPO_DIR = SERVER_DIR.parents[1]
DOMAIN = "earsburning.test"
WWW_DOMAIN = f"www.{DOMAIN}"
TEST_BUCKET = "eb-stack-test-bucket"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PRODUCT_NAME = "StackTestWidget"
PRODUCT_PHRASES = ["stack test phrase"]


def _is_loopback_hex_addr(addr_hex: str, is_v6: bool) -> bool:
    if is_v6:
        # /proc/net/tcp6 encodes ::1 as 00000000000000000000000001000000
        # and ::ffff:127.0.0.1 as 0000000000000000FFFF00000100007F.
        return addr_hex.upper() in (
            "00000000000000000000000001000000",
            "0000000000000000FFFF00000100007F",
        )
    # /proc/net/tcp encodes IPv4 little-endian: 127.x.y.z ends in 7F.
    return len(addr_hex) == 8 and addr_hex[6:8].upper() == "7F"


def _listening_addrs(port: int) -> list[tuple[str, bool]]:
    found: list[tuple[str, bool]] = []
    for path, is_v6 in ((Path("/proc/net/tcp"), False), (Path("/proc/net/tcp6"), True)):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4 or parts[3] != "0A":  # TCP_LISTEN
                continue
            addr_hex, port_hex = parts[1].split(":", 1)
            if int(port_hex, 16) == port:
                found.append((addr_hex, is_v6))
    return found


def _http_request(
    host_header: str,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", 80, timeout=10)
    req_headers = {"Host": host_header}
    if headers:
        req_headers.update(headers)
    try:
        conn.request(method, path, body=body, headers=req_headers)
        res = conn.getresponse()
        data = res.read()
        resp_headers = {k.lower(): v for k, v in res.getheaders()}
        return res.status, resp_headers, data
    finally:
        conn.close()


def _https_request(
    server_name: str,
    ca_file: Path,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, str], bytes]:
    context = ssl.create_default_context(cafile=str(ca_file))
    raw_sock = socket.create_connection(("127.0.0.1", 443), timeout=timeout)
    try:
        tls_sock = context.wrap_socket(raw_sock, server_hostname=server_name)
    except Exception:
        raw_sock.close()
        raise
    conn = http.client.HTTPSConnection(server_name, port=443, context=context, timeout=timeout)
    conn.sock = tls_sock
    req_headers = {"Host": server_name}
    if headers:
        req_headers.update(headers)
    try:
        conn.request(method, path, body=body, headers=req_headers)
        res = conn.getresponse()
        data = res.read()
        resp_headers = {k.lower(): v for k, v in res.getheaders()}
        return res.status, resp_headers, data
    finally:
        conn.close()


def _cert_serial(server_name: str, ca_file: Path) -> bytes:
    context = ssl.create_default_context(cafile=str(ca_file))
    with socket.create_connection(("127.0.0.1", 443), timeout=10) as raw:
        with context.wrap_socket(raw, server_hostname=server_name) as tls:
            der = tls.getpeercert(binary_form=True)
            if not der:
                raise AssertionError("missing peer certificate")
            return der


def _generate_pebble_files(pebble_dir: Path) -> tuple[Path, Path]:
    pebble_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    wfe_ca_key = pebble_dir / "wfe-ca.key"
    wfe_ca_cert = pebble_dir / "wfe-ca.pem"
    wfe_ca_cnf = pebble_dir / "wfe-ca.cnf"
    wfe_key = pebble_dir / "wfe-key.pem"
    wfe_csr = pebble_dir / "wfe.csr"
    wfe_cert = pebble_dir / "wfe-cert.pem"
    wfe_ext = pebble_dir / "wfe-ext.cnf"
    config_path = pebble_dir / "pebble-config.json"

    wfe_ca_cnf.write_text(
        "[req]\n"
        "distinguished_name=dn\n"
        "x509_extensions=v3_ca\n"
        "prompt=no\n"
        "[dn]\n"
        "CN=earsburning-test-wfe-ca\n"
        "[v3_ca]\n"
        "basicConstraints=critical,CA:TRUE\n"
        "keyUsage=critical,keyCertSign,cRLSign\n"
        "subjectKeyIdentifier=hash\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(wfe_ca_key),
            "-out",
            str(wfe_ca_cert),
            "-days",
            "2",
            "-config",
            str(wfe_ca_cnf),
            "-extensions",
            "v3_ca",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    subprocess.run(
        [
            "openssl",
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(wfe_key),
            "-out",
            str(wfe_csr),
            "-subj",
            "/CN=127.0.0.1",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    wfe_ext.write_text(
        "subjectAltName=IP:127.0.0.1,DNS:localhost\n"
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectKeyIdentifier=hash\n"
        "authorityKeyIdentifier=keyid,issuer\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            "openssl",
            "x509",
            "-req",
            "-in",
            str(wfe_csr),
            "-CA",
            str(wfe_ca_cert),
            "-CAkey",
            str(wfe_ca_key),
            "-CAcreateserial",
            "-out",
            str(wfe_cert),
            "-days",
            "2",
            "-extfile",
            str(wfe_ext),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    config = {
        "pebble": {
            "listenAddress": "127.0.0.1:14000",
            "managementListenAddress": "127.0.0.1:15000",
            "certificate": "/pebble/wfe-cert.pem",
            "privateKey": "/pebble/wfe-key.pem",
            "httpPort": 80,
            "tlsPort": 443,
            "ocspResponderURL": "",
            "externalAccountBindingRequired": False,
            "domainBlocklist": [],
            "retryAfter": {"authz": 1, "order": 1},
            "keyAlgorithm": "ecdsa",
            "profiles": {
                "default": {
                    "description": "Default stack test profile",
                    "validityPeriod": 7776000,
                }
            },
        }
    }
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    for path in (wfe_ca_cert, wfe_cert, wfe_key, config_path):
        os.chmod(path, 0o600)
    return wfe_ca_cert, config_path


def _extract_session_cookie(headers: dict[str, str]) -> str:
    raw = headers.get("set-cookie", "")
    match = re.search(r"(?:^|;\s*|,?\s*)eb_session=([^;]+)", raw)
    if not match or not match.group(1):
        raise AssertionError(f"missing eb_session cookie in {raw!r}")
    return match.group(1)


def _start_ping_server(ping_path: str) -> tuple[ThreadingHTTPServer, threading.Thread, list[str]]:
    pings: list[str] = []
    lock = threading.Lock()

    class PingHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == ping_path:
                with lock:
                    pings.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok\n")
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), PingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, pings


def _start_echo_server() -> tuple[ThreadingHTTPServer, threading.Thread]:
    class EchoHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            payload = json.dumps(
                {
                    "host": self.headers.get("Host"),
                    "x_real_ip": self.headers.get("X-Real-IP"),
                    "x_forwarded_for": self.headers.get("X-Forwarded-For"),
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 8767), EchoHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _resolve_sha() -> str:
    env_sha = os.environ.get("EB_STACK_SHA", "").strip()
    if env_sha:
        if not SHA_RE.match(env_sha):
            raise AssertionError("EB_STACK_SHA must be a 40-character lowercase hex SHA")
        return env_sha
    res = subprocess.run(
        ["git", "-C", str(REPO_DIR), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    sha = res.stdout.strip()
    if not SHA_RE.match(sha):
        raise AssertionError(f"unexpected HEAD sha: {sha!r}")
    return sha


class StackIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if os.environ.get("EB_STACK_TEST") != "1":
            if os.environ.get("EB_REQUIRE_INTEGRATION") == "1":
                raise AssertionError(
                    "EB_STACK_TEST=1 is required when EB_REQUIRE_INTEGRATION=1"
                )
            raise unittest.SkipTest("set EB_STACK_TEST=1 to run the Docker stack test")

        if sys.platform != "linux":
            raise AssertionError("stack test requires Linux Docker with host networking")

        for host in (DOMAIN, WWW_DOMAIN):
            try:
                infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            except OSError as exc:
                raise AssertionError(f"{host} does not resolve: {exc}") from exc
            addrs = {info[4][0] for info in infos}
            if addrs != {"127.0.0.1"}:
                raise AssertionError(f"{host} must resolve only to 127.0.0.1, got {sorted(addrs)}")

        cls.sha1 = _resolve_sha()
        cls.sha2 = "b" * 40 if cls.sha1 != "b" * 40 else "c" * 40
        cls.extra_tags: list[str] = []

        for img in (f"eb-app:{cls.sha1}", f"eb-proxy:{cls.sha1}"):
            check = subprocess.run(
                ["docker", "image", "inspect", img],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            if check.returncode != 0:
                raise AssertionError(f"required test image missing: {img}")

        cls._tmp = tempfile.TemporaryDirectory(prefix="eb-stack-test-")
        cls.root = Path(cls._tmp.name)
        cls.config_dir = cls.root / "config"
        cls.state_dir = cls.root / "state"
        cls.pebble_dir = cls.root / "pebble"
        cls.uploads_dir = cls.root / "uploads"
        cls.config_dir.mkdir(mode=0o700)
        cls.state_dir.mkdir(mode=0o700)
        (cls.state_dir / "backups").mkdir(mode=0o700)
        cls.uploads_dir.mkdir(mode=0o700)

        cls.wfe_ca_cert, _ = _generate_pebble_files(cls.pebble_dir)
        cls.pebble_root_ca = cls.pebble_dir / "pebble-root.pem"

        cls.ping_token = f"ping-{secrets.token_hex(12)}"
        cls.ping_path = f"/{cls.ping_token}"
        cls.ping_server, cls.ping_thread, cls.pings = _start_ping_server(cls.ping_path)
        ping_port = cls.ping_server.server_address[1]
        cls.ping_url = f"http://127.0.0.1:{ping_port}{cls.ping_path}"

        cls.pg_password = f"pg-{secrets.token_hex(16)}"
        cls.resend_key = f"re_{secrets.token_hex(16)}"
        cls.openrouter_key = f"or-{secrets.token_hex(16)}"
        cls.log_key = secrets.token_hex(32)
        cls.aws_id = f"AKIA{secrets.token_hex(8).upper()}"
        cls.aws_secret = f"aws-{secrets.token_hex(16)}"
        cls.secrets: list[str] = [
            cls.pg_password,
            cls.resend_key,
            cls.openrouter_key,
            cls.log_key,
            cls.aws_id,
            cls.aws_secret,
            cls.ping_token,
        ]
        cls.captured_output: list[str] = []
        cls.collected_logs: list[str] = []

        (cls.config_dir / "app.env").write_text(
            f"RESEND_API_KEY={cls.resend_key}\n"
            f"EB_MAIL_FROM=earsburning <noreply@{DOMAIN}>\n"
            f"OPENROUTER_API_KEY={cls.openrouter_key}\n"
            f"PGPASSWORD={cls.pg_password}\n"
            f"EB_LOG_KEY={cls.log_key}\n",
            encoding="utf-8",
        )
        (cls.config_dir / "db.env").write_text(
            f"POSTGRES_PASSWORD={cls.pg_password}\n",
            encoding="utf-8",
        )
        (cls.config_dir / "backup.env").write_text(
            f"AWS_ACCESS_KEY_ID={cls.aws_id}\n"
            f"AWS_SECRET_ACCESS_KEY={cls.aws_secret}\n"
            "AWS_DEFAULT_REGION=eu-central-1\n"
            f"EB_BACKUP_BUCKET={TEST_BUCKET}\n"
            f"EB_BACKUP_PING_URL={cls.ping_url}\n",
            encoding="utf-8",
        )
        (cls.config_dir / "server.env").write_text(
            f"EB_DOMAIN={DOMAIN}\n"
            f"EB_ACME_EMAIL=ops@{DOMAIN}\n"
            "EB_IMAGE_REPO=eb\n"
            "EB_ACME_SERVER=https://127.0.0.1:14000/dir\n",
            encoding="utf-8",
        )
        for env_file in cls.config_dir.glob("*.env"):
            os.chmod(env_file, 0o600)

        cls.settings = common.Settings(
            repo_dir=REPO_DIR,
            config_dir=cls.config_dir,
            state_dir=cls.state_dir,
            domain=DOMAIN,
            image_repo="eb",
        )

        cls._env_keys = (
            "EB_CONFIG_DIR",
            "EB_STATE_DIR",
            "EB_COMPOSE_EXTRA",
            "EB_ACME_SERVER",
            "EB_CA_FILE",
            "EB_TEST_PEBBLE_DIR",
            "EB_TEST_UPLOADS_DIR",
            "EB_BACKUP_LOCK_WAIT",
        )
        cls._prev_env = {k: os.environ.get(k) for k in cls._env_keys}
        os.environ.update(
            {
                "EB_CONFIG_DIR": str(cls.config_dir),
                "EB_STATE_DIR": str(cls.state_dir),
                "EB_COMPOSE_EXTRA": str(SERVER_DIR / "compose.test.yaml"),
                "EB_ACME_SERVER": "https://127.0.0.1:14000/dir",
                "EB_CA_FILE": str(cls.pebble_root_ca),
                "EB_TEST_PEBBLE_DIR": str(cls.pebble_dir),
                "EB_TEST_UPLOADS_DIR": str(cls.uploads_dir),
                "EB_BACKUP_LOCK_WAIT": "5",
            }
        )

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "settings"):
            subprocess.run(
                common.compose(cls.settings, cls.sha1, "down", "-v", "--remove-orphans"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        for tag in getattr(cls, "extra_tags", ()):
            subprocess.run(
                ["docker", "rmi", tag],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        if hasattr(cls, "ping_server"):
            cls.ping_server.shutdown()
            cls.ping_server.server_close()
        if hasattr(cls, "_prev_env"):
            for key, value in cls._prev_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        if hasattr(cls, "_tmp"):
            cls._tmp.cleanup()

    def _compose(self, tag: str, *args: str, check: bool = True, input_text: str | None = None):
        return subprocess.run(
            common.compose(self.settings, tag, *args),
            input=input_text,
            capture_output=True,
            text=True,
            check=check,
        )

    def _start_pebble(self) -> None:
        res = self._compose(self.sha1, "up", "-d", "pebble", check=False)
        self.assertEqual(res.returncode, 0, f"failed to start pebble:\n{res.stderr}")
        context = ssl.create_default_context(cafile=str(self.wfe_ca_cert))
        deadline = time.monotonic() + 30.0
        last_err: Exception | None = None
        while time.monotonic() < deadline:
            try:
                conn = http.client.HTTPSConnection("127.0.0.1", 15000, context=context, timeout=3)
                try:
                    conn.request("GET", "/roots/0")
                    resp = conn.getresponse()
                    root_pem = resp.read()
                    if resp.status == 200 and b"BEGIN CERTIFICATE" in root_pem:
                        self.pebble_root_ca.write_bytes(root_pem)
                        os.chmod(self.pebble_root_ca, 0o600)
                        return
                finally:
                    conn.close()
            except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
                last_err = exc
            time.sleep(0.5)
        self.fail(f"pebble did not become ready: {last_err}")

    def _create_account(self, tag: str, email: str, password: str) -> None:
        script = (
            "import os, sys; "
            "from discover.auth import Auth; "
            "auth = Auth(os.environ['EB_DATABASE_URL']); "
            "auth.signup(sys.argv[1], sys.argv[2])"
        )
        res = self._compose(tag, "exec", "-T", "app", "python", "-B", "-c", script, email, password)
        self.assertEqual(res.returncode, 0, res.stderr)

    def _login(self, email: str, password: str) -> tuple[int, str | None]:
        payload = json.dumps({"email": email, "password": password}).encode("utf-8")
        status, headers, _ = _https_request(
            DOMAIN,
            self.pebble_root_ca,
            "POST",
            "/api/auth/login",
            headers={"Content-Type": "application/json"},
            body=payload,
        )
        if status == 200:
            token = _extract_session_cookie(headers)
            self.secrets.append(token)
            return status, token
        return status, None

    def _save_product(self, token: str, product: str, phrases: list[str]) -> None:
        payload = json.dumps({"product": product, "phrases": phrases}).encode("utf-8")
        status, _, body = _https_request(
            DOMAIN,
            self.pebble_root_ca,
            "PUT",
            "/api/discover/product",
            headers={"Content-Type": "application/json", "Cookie": f"eb_session={token}"},
            body=payload,
        )
        self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))

    def _get_product(self, token: str) -> str:
        status, _, body = _https_request(
            DOMAIN,
            self.pebble_root_ca,
            "GET",
            "/api/discover/product",
            headers={"Cookie": f"eb_session={token}"},
        )
        self.assertEqual(status, 200, body.decode("utf-8", errors="replace"))
        return json.loads(body.decode("utf-8"))["product"]

    def _list_databases(self, tag: str) -> set[str]:
        res = self._compose(
            tag,
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "discover",
            "-d",
            "postgres",
            "-t",
            "-A",
            "-v",
            "ON_ERROR_STOP=1",
            input_text="SELECT datname FROM pg_database WHERE NOT datistemplate;\n",
        )
        return {line.strip() for line in res.stdout.splitlines() if line.strip()}

    def _uploads(self) -> set[Path]:
        bucket_dir = self.uploads_dir / TEST_BUCKET / "db"
        if not bucket_dir.is_dir():
            return set()
        return {p for p in bucket_dir.iterdir() if p.is_file()}

    def _run_backup_cli(self) -> subprocess.CompletedProcess[str]:
        proc = subprocess.run(
            [sys.executable, "-B", str(SERVER_DIR / "backup.py")],
            capture_output=True,
            text=True,
            check=False,
            env=dict(os.environ),
        )
        self.captured_output.append(proc.stdout)
        self.captured_output.append(proc.stderr)
        return proc

    def _make_truncated_dump(self, good_dump: Path) -> Path:
        data = good_dump.read_bytes()
        bad_dump = self.root / "truncated.dump"
        # Cut off trailing data blocks while keeping the TOC readable by pg_restore --list.
        for fraction in (0.9, 0.75, 0.6):
            candidate = data[: int(len(data) * fraction)]
            bad_dump.write_bytes(candidate)
            with bad_dump.open("rb") as fh:
                check = subprocess.run(
                    common.compose(
                        self.settings,
                        self.sha2,
                        "exec",
                        "-T",
                        "postgres",
                        "pg_restore",
                        "--list",
                    ),
                    stdin=fh,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            if check.returncode == 0 and len(candidate) < len(data):
                return bad_dump
        bad_dump.write_bytes(data[:-16])
        with bad_dump.open("rb") as fh:
            check = subprocess.run(
                common.compose(
                    self.settings,
                    self.sha2,
                    "exec",
                    "-T",
                    "postgres",
                    "pg_restore",
                    "--list",
                ),
                stdin=fh,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        self.assertEqual(check.returncode, 0, "could not construct a truncated dump passing --list")
        return bad_dump

    def _collect_compose_logs(self, tag: str) -> str:
        logs = self._compose(tag, "logs", "--no-color", check=False)
        self.assertEqual(logs.returncode, 0, f"docker compose logs failed:\n{logs.stderr}")
        output = "\n".join(part for part in (logs.stdout, logs.stderr) if part)
        self.assertTrue(output.strip(), "expected non-empty docker compose logs output")
        self.collected_logs.append(output)
        return output

    def _assert_no_secrets_in_logs(self) -> None:
        self._collect_compose_logs(self.sha2)
        combined = "\n".join([*self.collected_logs, *self.captured_output])
        self.assertTrue(combined.strip(), "expected non-empty logs to scan for secrets")
        for secret in self.secrets:
            self.assertNotIn(secret, combined, "found a secret value in container or script logs")

    def _redact(self, text: str) -> str:
        redacted = text
        for secret in sorted((s for s in self.secrets if s), key=len, reverse=True):
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted

    def _failure_context(
        self,
        label: str,
        *,
        out: str = "",
        err: str = "",
        tag: str | None = None,
        cmd_failures: list[str] | None = None,
    ) -> str:
        parts = [label]
        if out.strip():
            parts.append(f"stdout:\n{out.strip()}")
        if err.strip():
            parts.append(f"stderr:\n{err.strip()}")
        if cmd_failures:
            parts.append("failing commands:\n" + "\n---\n".join(cmd_failures))
        if tag:
            logs = self._compose(tag, "logs", "--no-color", check=False)
            log_text = "\n".join(p for p in (logs.stdout, logs.stderr) if p and p.strip())
            if log_text:
                parts.append(f"compose logs (rc={logs.returncode}):\n{log_text}")
            else:
                parts.append(f"compose logs (rc={logs.returncode}): <empty>")
        return self._redact("\n\n".join(parts))

    def _run_release(self, sha: str) -> tuple[int, str, str, list[str]]:
        cmd_failures: list[str] = []

        def capturing_runner(cmd, **kwargs):
            if cmd and cmd[0] == "git":
                head = "main\n" if "symbolic-ref" in cmd else ""
                return subprocess.CompletedProcess(cmd, 0, stdout=head, stderr="")
            if (
                len(cmd) >= 3
                and cmd[0] == "env"
                and cmd[2:4] == ["docker", "compose"]
                and cmd[-3:] == ["pull", "app", "proxy"]
            ):
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if (
                kwargs.get("stdout") is subprocess.DEVNULL
                and kwargs.get("stderr") is subprocess.DEVNULL
            ):
                call_kwargs = dict(kwargs)
                call_kwargs.pop("stdout", None)
                call_kwargs.pop("stderr", None)
                call_kwargs["capture_output"] = True
                call_kwargs["text"] = True
                res = subprocess.run(cmd, **call_kwargs)
                if res.returncode != 0:
                    detail = [f"cmd={cmd!r} rc={res.returncode}"]
                    if (res.stdout or "").strip():
                        detail.append(f"stdout: {res.stdout.strip()}")
                    if (res.stderr or "").strip():
                        detail.append(f"stderr: {res.stderr.strip()}")
                    cmd_failures.append("\n".join(detail))
                return res
            return subprocess.run(cmd, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = release.release(sha, self.settings, run=capturing_runner)
        out_s, err_s = out.getvalue(), err.getvalue()
        self.captured_output.extend([out_s, err_s])
        return code, out_s, err_s, cmd_failures

    def _run_restore(self, dump: Path) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = restore.restore(dump, self.settings)
        out_s, err_s = out.getvalue(), err.getvalue()
        self.captured_output.extend([out_s, err_s])
        return code, out_s, err_s

    def test_end_to_end_stack(self) -> None:
        # 1. Start Pebble and execute first release (issues certificate and starts stack).
        self._start_pebble()
        rel1_code, rel1_out, rel1_err, rel1_cmds = self._run_release(self.sha1)
        self.assertEqual(
            rel1_code,
            0,
            self._failure_context(
                f"first release failed with exit {rel1_code}",
                out=rel1_out,
                err=rel1_err,
                tag=self.sha1,
                cmd_failures=rel1_cmds,
            ),
        )
        self.assertEqual(common.current_release(self.settings), self.sha1)

        # 2. Forced webroot renewal produces a new certificate.
        cert_before = _cert_serial(DOMAIN, self.pebble_root_ca)
        renew = None
        for _ in range(5):
            renew = self._compose(
                self.sha1,
                "run",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "certbot",
                "certbot",
                "renew",
                "--force-renewal",
                "--no-random-sleep-on-renew",
                "--webroot",
                "-w",
                "/var/www/acme",
                check=False,
            )
            if renew.returncode == 0 or "Another instance of Certbot" not in renew.stderr:
                break
            time.sleep(2)
        self.assertIsNotNone(renew)
        self.assertEqual(renew.returncode, 0, renew.stderr)
        reload_res = self._compose(self.sha1, "exec", "-T", "proxy", "nginx", "-s", "reload", check=False)
        self.assertEqual(reload_res.returncode, 0, reload_res.stderr)
        deadline = time.monotonic() + 10.0
        cert_after = cert_before
        while time.monotonic() < deadline:
            cert_after = _cert_serial(DOMAIN, self.pebble_root_ca)
            if cert_after != cert_before:
                break
            time.sleep(0.5)
        self.assertNotEqual(cert_after, cert_before, "certificate did not change after forced renewal")

        # 3. Redirects, TLS 1.1 refusal, HSTS, landing page with ?p=..., and /events/ 404.
        status, headers, _ = _http_request(DOMAIN, "GET", "/path?x=1")
        self.assertEqual(status, 301)
        self.assertEqual(headers.get("location"), f"https://{DOMAIN}/path?x=1")

        status, headers, _ = _http_request(WWW_DOMAIN, "GET", "/path")
        self.assertEqual(status, 301)
        self.assertEqual(headers.get("location"), f"https://{DOMAIN}/path")

        status, headers, _ = _https_request(WWW_DOMAIN, self.pebble_root_ca, "GET", "/foo?bar=1")
        self.assertEqual(status, 301)
        self.assertEqual(headers.get("location"), f"https://{DOMAIN}/foo?bar=1")
        self.assertIn("max-age=31536000", headers.get("strict-transport-security", ""))

        tls11_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls11_ctx.check_hostname = False
        tls11_ctx.verify_mode = ssl.CERT_NONE
        tls11_ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        tls11_ctx.minimum_version = ssl.TLSVersion.TLSv1_1
        tls11_ctx.maximum_version = ssl.TLSVersion.TLSv1_1
        with socket.create_connection(("127.0.0.1", 443), timeout=5) as raw:
            with self.assertRaises(ssl.SSLError) as tls_err:
                tls11_ctx.wrap_socket(raw, server_hostname=DOMAIN)
        self.assertNotIn("no ciphers available", str(tls_err.exception).lower())

        status, headers, body = _https_request(DOMAIN, self.pebble_root_ca, "GET", "/?p=legacy-invite")
        self.assertEqual(status, 200)
        self.assertIn("max-age=31536000", headers.get("strict-transport-security", ""))
        landing_html = body.decode("utf-8")
        self.assertIn("Your plan summary.", landing_html)
        self.assertNotIn("pilot-event", landing_html)
        self.assertNotIn('id="invitation"', landing_html)

        status, headers, _ = _https_request(
            DOMAIN,
            self.pebble_root_ca,
            "POST",
            "/events/suite-v2",
            headers={"Content-Type": "application/json"},
            body=b"{}",
        )
        self.assertEqual(status, 404)
        self.assertIn("max-age=31536000", headers.get("strict-transport-security", ""))

        # 4. Loopback-only listeners for PostgreSQL (5432) and app (8767), and /healthz behavior.
        for port in (5432, 8767):
            addrs = _listening_addrs(port)
            self.assertTrue(addrs, f"nothing listening on port {port}")
            for addr_hex, is_v6 in addrs:
                self.assertTrue(
                    _is_loopback_hex_addr(addr_hex, is_v6),
                    f"port {port} bound to non-loopback address {addr_hex}",
                )

        status, headers, _ = _https_request(DOMAIN, self.pebble_root_ca, "GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertIn("max-age=31536000", headers.get("strict-transport-security", ""))

        self._compose(self.sha1, "stop", "postgres")
        status, _, _ = _https_request(DOMAIN, self.pebble_root_ca, "GET", "/healthz")
        self.assertEqual(status, 503)
        self._compose(self.sha1, "up", "-d", "--wait", "postgres")
        self.assertTrue(common.healthy(self.settings, self.sha1))

        # 5. Forged forwarding headers are overwritten with the connecting address.
        self._compose(self.sha1, "stop", "app")
        echo_server, _ = _start_echo_server()
        try:
            status, _, body = _https_request(
                DOMAIN,
                self.pebble_root_ca,
                "GET",
                "/api/echo",
                headers={
                    "X-Real-IP": "203.0.113.99",
                    "X-Forwarded-For": "198.51.100.1, 203.0.113.77",
                },
            )
            self.assertEqual(status, 200)
            echoed = json.loads(body.decode("utf-8"))
            self.assertEqual(echoed["host"], "127.0.0.1:8767")
            self.assertEqual(echoed["x_real_ip"], "127.0.0.1")
            self.assertEqual(echoed["x_forwarded_for"], "127.0.0.1")
        finally:
            echo_server.shutdown()
            echo_server.server_close()
        self._compose(self.sha1, "up", "-d", "app")
        self.assertTrue(common.healthy(self.settings, self.sha1))

        # 6. Account and product survive a second release and (optionally) a Docker restart.
        email_a = f"alice@{DOMAIN}"
        pass_a = f"pwA-{secrets.token_hex(12)}"
        self.secrets.append(pass_a)
        self._create_account(self.sha1, email_a, pass_a)
        status, token_a = self._login(email_a, pass_a)
        self.assertEqual(status, 200)
        self.assertIsNotNone(token_a)
        self._save_product(token_a, PRODUCT_NAME, PRODUCT_PHRASES)
        self.assertEqual(self._get_product(token_a), PRODUCT_NAME)

        for src, dst in (
            (f"eb-app:{self.sha1}", f"eb-app:{self.sha2}"),
            (f"eb-proxy:{self.sha1}", f"eb-proxy:{self.sha2}"),
        ):
            subprocess.run(["docker", "tag", src, dst], check=True)
            self.extra_tags.append(dst)

        # Collect logs from the first-release containers before sha2 replaces app/proxy.
        self._collect_compose_logs(self.sha1)

        rel2_code, rel2_out, rel2_err, rel2_cmds = self._run_release(self.sha2)
        self.assertEqual(
            rel2_code,
            0,
            self._failure_context(
                f"second release failed with exit {rel2_code}",
                out=rel2_out,
                err=rel2_err,
                tag=self.sha2,
                cmd_failures=rel2_cmds,
            ),
        )
        self.assertEqual(common.current_release(self.settings), self.sha2)
        status, token_a2 = self._login(email_a, pass_a)
        self.assertEqual(status, 200)
        self.assertIsNotNone(token_a2)
        self.assertEqual(self._get_product(token_a2), PRODUCT_NAME)

        if os.environ.get("EB_ALLOW_DOCKER_RESTART") == "1":
            restart_cmd = ["systemctl", "restart", "docker"]
            if os.geteuid() != 0:
                restart_cmd = ["sudo", *restart_cmd]
            subprocess.run(restart_cmd, check=True)
            deadline = time.monotonic() + 60.0
            while time.monotonic() < deadline:
                info = subprocess.run(
                    ["docker", "info"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                if info.returncode == 0:
                    break
                time.sleep(1)
            self.assertTrue(common.healthy(self.settings, self.sha2))
            status, token_a3 = self._login(email_a, pass_a)
            self.assertEqual(status, 200)
            self.assertIsNotNone(token_a3)
            self.assertEqual(self._get_product(token_a3), PRODUCT_NAME)

        # 7. Backup uploads exact dump, leaves no local dump, and pings; restore recovers A and drops B.
        before_uploads = self._uploads()
        before_pings = len(self.pings)
        backup_proc = self._run_backup_cli()
        self.assertEqual(
            backup_proc.returncode,
            0,
            self._failure_context(
                f"backup failed with exit {backup_proc.returncode}",
                out=backup_proc.stdout,
                err=backup_proc.stderr,
                tag=self.sha2,
            ),
        )
        new_uploads = self._uploads() - before_uploads
        self.assertEqual(len(new_uploads), 1, f"expected 1 new upload, got {sorted(new_uploads)}")
        good_dump = next(iter(new_uploads))
        self.assertEqual(list((self.state_dir / "backups").iterdir()), [])
        self.assertEqual(len(self.pings), before_pings + 1)

        email_b = f"bob@{DOMAIN}"
        pass_b = f"pwB-{secrets.token_hex(12)}"
        self.secrets.append(pass_b)
        self._create_account(self.sha2, email_b, pass_b)
        status, _ = self._login(email_b, pass_b)
        self.assertEqual(status, 200)

        # Empty the database before restoring the uploaded backup.
        self._compose(
            self.sha2,
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "discover",
            "-d",
            "discover",
            "-v",
            "ON_ERROR_STOP=1",
            input_text="DROP SCHEMA public CASCADE; CREATE SCHEMA public;\n",
        )
        restore_code, restore_out, restore_err = self._run_restore(good_dump)
        self.assertEqual(
            restore_code,
            0,
            self._failure_context(
                f"restore failed with exit {restore_code}",
                out=restore_out,
                err=restore_err,
                tag=self.sha2,
            ),
        )
        status, _ = self._login(email_a, pass_a)
        self.assertEqual(status, 200)
        status, _ = self._login(email_b, pass_b)
        self.assertEqual(status, 401)

        # 8. Truncated dump passing pg_restore --list fails after rename: app stopped, no discover, backup fails.
        # Ensure a distinct UTC second for restore database names.
        time.sleep(1.1)
        bad_dump = self._make_truncated_dump(good_dump)
        dbs_before = self._list_databases(self.sha2)
        uploads_before_bad = self._uploads()
        pings_before_bad = len(self.pings)

        bad_code, bad_out, bad_err = self._run_restore(bad_dump)
        self.assertEqual(
            bad_code,
            1,
            self._failure_context(
                f"truncated restore exited {bad_code}, expected 1",
                out=bad_out,
                err=bad_err,
                tag=self.sha2,
            ),
        )
        self.assertIn(
            "discover is absent",
            bad_err,
            self._failure_context(
                "truncated restore stderr missing 'discover is absent'",
                out=bad_out,
                err=bad_err,
                tag=self.sha2,
            ),
        )

        ps = self._compose(self.sha2, "ps", "-q", "app")
        if ps.stdout.strip():
            inspected = subprocess.run(
                ["docker", "inspect", "--format", "{{.State.Running}}", ps.stdout.strip()],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(inspected.stdout.strip(), "false")

        signup_status, _, _ = _https_request(
            DOMAIN,
            self.pebble_root_ca,
            "POST",
            "/api/auth/signup/start",
            headers={"Content-Type": "application/json"},
            body=json.dumps({"email": f"new@{DOMAIN}"}).encode("utf-8"),
        )
        self.assertGreaterEqual(signup_status, 500)

        dbs_after = self._list_databases(self.sha2)
        self.assertNotIn("discover", dbs_after)
        new_before_dbs = [db for db in dbs_after - dbs_before if db.startswith("discover_before_")]
        self.assertTrue(new_before_dbs, f"expected a new discover_before_* db, got {sorted(dbs_after)}")

        failed_backup = self._run_backup_cli()
        self.assertNotEqual(
            failed_backup.returncode,
            0,
            self._failure_context(
                "expected backup to fail while discover is absent",
                out=failed_backup.stdout,
                err=failed_backup.stderr,
                tag=self.sha2,
            ),
        )
        self.assertEqual(self._uploads(), uploads_before_bad)
        self.assertEqual(len(self.pings), pings_before_bad)

        # 9. Restoring the good uploaded file again succeeds.
        time.sleep(1.1)
        again_code, again_out, again_err = self._run_restore(good_dump)
        self.assertEqual(
            again_code,
            0,
            self._failure_context(
                f"second good restore failed with exit {again_code}",
                out=again_out,
                err=again_err,
                tag=self.sha2,
            ),
        )
        status, _ = self._login(email_a, pass_a)
        self.assertEqual(status, 200)
        status, _ = self._login(email_b, pass_b)
        self.assertEqual(status, 401)
        status, _, _ = _https_request(DOMAIN, self.pebble_root_ca, "GET", "/healthz")
        self.assertEqual(status, 200)

        # 10. Logs contain no test password, session token, or key.
        self._assert_no_secrets_in_logs()


if __name__ == "__main__":
    unittest.main()
