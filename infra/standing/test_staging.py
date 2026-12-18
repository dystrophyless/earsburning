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
