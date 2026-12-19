import os
from pathlib import Path
import stat
import subprocess
import unittest
from unittest.mock import patch

from infra.standing import deploy as d, smoke


class Staging(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "POSIX file modes are unavailable on Windows")
    def test_modes_under_private_umask(self):
        git_run = d.run
        sha = git_run("git", "rev-parse", "HEAD")

        def inspect_staging(*args):
            if args[0] == "git":
                return git_run(*args)
            self.assertEqual(args[:2], ("docker", "build"))
            root = Path(args[-1])
            tree = root / "discover"
            self.assertEqual({path.name for path in root.iterdir()}, {"discover", "app", "design-system", "nginx.conf"})
            self.assertTrue((root / "app" / "package-lock.json").is_file())
            self.assertIn(("--network=default" if "Dockerfile" in args[-4] else "--network=none"), args)
            self.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)
            self.assertTrue((tree / "__main__.py").is_file())
            for path in [*(root / name for name in d.SOURCES), *root.rglob("*")]:
                with self.subTest(path=path.relative_to(root)):
                    mode = stat.S_IMODE(path.stat().st_mode)
                    self.assertEqual(mode, 0o755 if path.is_dir() else 0o644)
                    self.assertEqual(mode & 0o022, 0)

        previous_umask = os.umask(0o077)
        try:
            with patch.object(d, "run", side_effect=inspect_staging) as run:
                d.build(sha, "x")
            tags = [call.args[-2] for call in run.call_args_list if call.args[0] == "docker"]
            self.assertEqual(tags, ["x:web", "x:proxy"])
        finally:
            os.umask(previous_umask)

    def test_rejects_invalid_source_entries(self):
        sha = "1" * 40
        for mode, kind, path in [
            ("100644", "tree", "discover/file"),
            ("120000", "blob", "discover/link"),
            ("100644", "blob", "other/file"),
            ("100644", "blob", "discover/.private/file"),
            ("100644", "blob", "app/.env"),
            ("100644", "blob", "design-system/node_modules/.bin/x"),
        ]:
            with self.subTest(mode=mode, kind=kind, path=path):
                listing = f"{mode} {kind} {'2' * 40}\t{path}\0"
                with (patch.object(d, "run", return_value=listing) as run,
                      patch.object(subprocess, "check_output") as cat_file,
                      self.assertRaisesRegex(ValueError, "^Invalid source entry$")):
                    d.build(sha, "x")
                run.assert_called_once_with("git", "ls-tree", "-rz", sha, "--", "discover/", "app/", "design-system/")
                cat_file.assert_not_called()


class SmokeInput(unittest.TestCase):
    def test_rejects_bad_and_missing_shas_before_docker(self):
        for sha, error in [("abc123", "40-hex"), ("0" * 40, "not present locally")]:
            with self.subTest(sha=sha):
                with (patch.object(smoke, "docker") as docker,
                      patch.object(d, "build") as build,
                      self.assertRaisesRegex(SystemExit, error)):
                    smoke.main([sha])
                docker.assert_not_called()
                build.assert_not_called()


class HealthzRouting(unittest.TestCase):
    root = Path(__file__).resolve().parent

    def conf(self):
        return (self.root / "nginx.conf").read_text()

    def test_healthz_location_is_plain_proxy_pass(self):
        import re
        block = re.search(r"location = /healthz \{(.*?)\}", self.conf(), re.S).group(1)
        self.assertEqual(block.strip(), "proxy_pass http://127.0.0.1:8767;")
        for word in ("rewrite", "return", "try_files", "alias"):
            self.assertNotIn(word, block)

    def test_real_ip_uses_last_forwarded_entry_from_private_range(self):
        conf = self.conf()
        self.assertIn("real_ip_header X-Forwarded-For;", conf)
        self.assertIn("real_ip_recursive off;", conf)
        self.assertIn("set_real_ip_from 172.16.0.0/12;", conf)
        self.assertNotIn("0.0.0.0/0", conf)

    def test_x_real_ip_only_at_server_level(self):
        import re
        conf = self.conf()
        self.assertIn("proxy_set_header X-Real-IP $remote_addr;", conf)
        for block in re.findall(r"location [^{]*\{(.*?)\}", conf, re.S):
            self.assertNotIn("proxy_set_header", block)

    def test_dockerfile_trusts_proxy_client_ip(self):
        entry = [x for x in (self.root / "Dockerfile").read_text().splitlines() if x.startswith("ENTRYPOINT")]
        self.assertIn("--trust-proxy-client-ip", entry[-1])

    def test_probe_checks_content_type_and_body(self):
        self.assertIn("text/plain", smoke.PROBE)
        self.assertIn('"ok"', smoke.PROBE)


class SmokeHealthz(unittest.TestCase):
    sha = "a" * 40

    def response(self, path, ctype, body, sha=None):
        import io
        r = io.BytesIO(body)
        r.url = d.HOST + path
        r.status = 200
        r.headers = {"X-Preview-SHA": sha or self.sha, "Content-Type": ctype}
        return r

    def run_smoke(self, ctype, body, sha=None):
        def fake(url, timeout):
            path = url[len(d.HOST):]
            if path == "/healthz":
                return self.response(path, ctype, body, sha)
            return self.response(path, "text/html", b"<html>", sha)
        with patch.object(d.urllib.request, "urlopen", side_effect=fake):
            d.smoke(self.sha)

    def test_html_healthz_raises(self):
        with self.assertRaisesRegex(RuntimeError, "Wrong live revision"):
            self.run_smoke("text/html", b"<html>ok</html>")

    def test_plain_healthz_with_wrong_body_raises(self):
        with self.assertRaisesRegex(RuntimeError, "Wrong live revision"):
            self.run_smoke("text/plain", b"nope")

    def test_wrong_sha_raises(self):
        with self.assertRaisesRegex(RuntimeError, "Wrong live revision"):
            self.run_smoke("text/plain", b"ok", sha="b" * 40)

    def test_plain_ok_passes(self):
        self.run_smoke("text/plain; charset=utf-8", b"ok\n")


class MediaTypeExact(SmokeHealthz):
    def test_text_plainjunk_fails(self):
        with self.assertRaisesRegex(RuntimeError, "Wrong live revision"):
            self.run_smoke("text/plainjunk", b"ok")

    def test_text_plain_with_charset_passes(self):
        self.run_smoke("text/plain; charset=utf-8", b"ok")

    def test_probe_compares_media_type_exactly(self):
        self.assertNotIn("startswith", smoke.PROBE)
        self.assertIn('!= "text/plain"', smoke.PROBE)
