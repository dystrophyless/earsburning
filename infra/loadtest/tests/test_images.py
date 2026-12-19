import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
IMAGES = ROOT / "infra/loadtest/images"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stand = load("stand_pgbouncer", IMAGES / "pgbouncer.py")
production = load("production_pgbouncer", ROOT / "infra/app/pgbouncer.py")
TEMPLATE = (IMAGES / "nginx.conf.tmpl").read_bytes().decode()
PRODUCTION_NGINX = (ROOT / "infra/app/nginx.conf").read_bytes().decode()
BEFORE = json.loads((ROOT / "infra/loadtest/tuning/before.json").read_text())
DEFAULT_POOL = {"max_client_conn": 100, "default_pool_size": 8, "reserve_pool_size": 0, "min_pool_size": 0}
DIGESTS = {key: "sha256:" + str(i) * 64 for i, key in enumerate(stand.DIGEST_KEYS)}


def run_start(module, env, tmp):
    """Run main/start with /run/pgbouncer redirected; return config text, users text, stdout."""
    real_path = Path
    out = io.StringIO()
    def fake_path(*parts):
        text = str(parts[0])
        if text.startswith("/run/pgbouncer"):
            return real_path(tmp, *text.split("/")[3:], *parts[1:])
        return real_path(*parts)
    entry = getattr(module, "start", None) or module.main
    with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(module, "Path", fake_path), \
            mock.patch.object(module.os, "execv") as execv, redirect_stdout(out):
        entry()
    execv.assert_called_once()
    return (Path(tmp) / "pgbouncer.ini").read_text(), (Path(tmp) / "users").read_text(), out.getvalue()


class NginxTests(unittest.TestCase):
    def test_unmarked_render_equals_production(self):
        values = {**BEFORE["nginx"], "marker": False}
        self.assertEqual(stand.render_nginx(TEMPLATE, values), PRODUCTION_NGINX)

    def test_marker_is_the_only_difference(self):
        marked = stand.render_nginx(TEMPLATE, BEFORE["nginx"]).splitlines()
        plain = PRODUCTION_NGINX.splitlines()
        extra = [line for line in marked if line not in plain]
        self.assertEqual(extra, ['        add_header X-Earsburning-Loadtest "fixtures" always;'])
        self.assertEqual([line for line in marked if line in plain], plain)

    def test_tuned_values_are_rendered(self):
        values = {**BEFORE["nginx"], "app_rate": "50r/s", "app_burst": 120, "worker_connections": 2048}
        text = stand.render_nginx(TEMPLATE, values)
        self.assertIn("rate=50r/s;", text)
        self.assertIn("burst=120 nodelay", text)
        self.assertIn("events { worker_connections 2048; }", text)
        self.assertNotIn("@", text)

    def test_hash_is_sha256_of_utf8(self):
        self.assertEqual(stand.nginx_sha256("a"), hashlib.sha256(b"a").hexdigest())

    def test_tuning_files_share_one_shape(self):
        after = json.loads((ROOT / "infra/loadtest/tuning/after.json").read_text())
        self.assertEqual(BEFORE["pool"], DEFAULT_POOL)
        self.assertTrue(BEFORE["nginx"]["marker"])
        self.assertEqual(set(after), {"nginx", "pool"})
        self.assertEqual(set(after["nginx"]), set(BEFORE["nginx"]))


class PoolerTests(unittest.TestCase):
    ENV = {"DB_HOST": "db.example.rds.amazonaws.com", "PGPASSWORD": "s3cret-pw", "EB_TUNING_CONFIG": "before"}

    def test_default_render_equals_production(self):
        with tempfile.TemporaryDirectory() as prod, tempfile.TemporaryDirectory() as ours:
            expected = run_start(production, {k: v for k, v in self.ENV.items() if k != "EB_TUNING_CONFIG"}, prod)
            actual = run_start(stand, self.ENV, ours)
        self.assertEqual(actual[0], expected[0])
        self.assertEqual(actual[1], expected[1])

    def test_pool_values_and_optional_lines(self):
        text = stand.render("h.example.com", {**DEFAULT_POOL, "reserve_pool_size": 3, "min_pool_size": 2, "max_client_conn": 500})
        self.assertIn("max_client_conn = 500\n", text)
        self.assertIn("reserve_pool_size = 3\n", text)
        self.assertIn("min_pool_size = 2\n", text)
        plain = stand.render("h.example.com", DEFAULT_POOL)
        self.assertNotIn("reserve_pool_size", plain)
        self.assertNotIn("min_pool_size", plain)

    def test_startup_line_has_no_password(self):
        env = {**self.ENV, "POOL_DEFAULT_SIZE": "12", "EB_TUNING_CONFIG": "after"}
        with tempfile.TemporaryDirectory() as tmp:
            _, _, out = run_start(stand, env, tmp)
        self.assertEqual(
            out.strip(),
            "eb-loadtest pool config=after max_client_conn=100 default_pool_size=12 reserve_pool_size=0 min_pool_size=0",
        )
        self.assertNotIn("s3cret-pw", out)

    def test_invalid_values_exit(self):
        for name, value in [("POOL_MAX_CLIENT_CONN", "0"), ("POOL_DEFAULT_SIZE", "abc"), ("POOL_RESERVE_SIZE", "-1"),
                            ("POOL_MIN_SIZE", "1001"), ("POOL_MAX_CLIENT_CONN", "10001"), ("POOL_DEFAULT_SIZE", "8; x")]:
            with self.subTest(name=name, value=value), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(SystemExit):
                    run_start(stand, {**self.ENV, name: value}, tmp)


class TfvarsTests(unittest.TestCase):
    def test_matches_pool_section(self):
        tuning = {"pool": {"max_client_conn": 300, "default_pool_size": 20, "reserve_pool_size": 5, "min_pool_size": 2}}
        self.assertEqual(stand.tfvars(tuning, "after"), {
            "tuning_config": "after", "pool_max_client_conn": 300, "pool_default_size": 20,
            "pool_reserve_size": 5, "pool_min_size": 2,
        })


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.images = self.dir / "stand" / "images.json"
        self.rendered = stand.render_nginx(TEMPLATE, BEFORE["nginx"])
        self.sha = stand.nginx_sha256(self.rendered)
        self.tuning = ROOT / "infra/loadtest/tuning/before.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_entry(self):
        stand.record_config(self.images, "before", "c0ffee", DIGESTS, self.tuning, self.rendered, self.sha)
        data = json.loads(self.images.read_text())
        entry = data["configs"]["before"]
        self.assertEqual(data["commit"], "c0ffee")
        self.assertEqual(entry["proxyDigest"], DIGESTS["proxy_stand_digest"])
        self.assertEqual(entry["digests"], DIGESTS)
        self.assertEqual(entry["nginx"], BEFORE["nginx"])
        self.assertEqual(entry["pool"], BEFORE["pool"])
        self.assertEqual(entry["nginxSha256"], self.sha)
        self.assertEqual(entry["tuningSha256"], hashlib.sha256(self.tuning.read_bytes()).hexdigest())

    def test_merges_configs(self):
        after = ROOT / "infra/loadtest/tuning/after.json"
        stand.record_config(self.images, "before", "c0ffee", DIGESTS, self.tuning, self.rendered, self.sha)
        stand.record_config(self.images, "after", "c0ffee", DIGESTS, after, self.rendered, self.sha)
        self.assertEqual(set(json.loads(self.images.read_text())["configs"]), {"before", "after"})

    def test_refuses_hash_mismatch(self):
        with self.assertRaises(SystemExit):
            stand.record_config(self.images, "before", "c0ffee", DIGESTS, self.tuning, self.rendered, "0" * 64)
        self.assertFalse(self.images.exists())

    def test_refuses_missing_proxy_digest(self):
        digests = {k: v for k, v in DIGESTS.items() if k != "proxy_stand_digest"}
        with self.assertRaises(SystemExit):
            stand.record_config(self.images, "before", "c0ffee", digests, self.tuning, self.rendered, self.sha)
        self.assertFalse(self.images.exists())


class BuildScriptTests(unittest.TestCase):
    def test_syntax(self):
        candidates = [shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"]
        for bash in candidates:
            if not bash or not Path(bash).exists():
                continue
            result = subprocess.run([bash, "-n", str(IMAGES / "build.sh")], capture_output=True, text=True)
            if "WSL" not in result.stderr:
                break
        else:
            self.skipTest("no usable bash")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
