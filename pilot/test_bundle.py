"""Check the release archive without touching the operator's bundle."""

from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile


class BundleTest(TestCase):
    def test_portable_archive(self):
        files = (
            "index.html",
            "pilot.py",
            "public_app.py",
            "cloud.py",
            "Dockerfile",
            "requirements-pilot.txt",
            ".dockerignore",
            "buildspec.yml",
        )
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "pilot"
            source.mkdir()
            script = source / "bundle.py"
            script.write_bytes(Path(__file__).with_name("bundle.py").read_bytes())
            for name in files:
                (source / name).write_bytes(name.encode() + b"\r\n")
            (source / "unlisted").touch()
            target = Path(tmp) / "infra/pilot/bundle.zip"
            target.parent.mkdir(parents=True)

            run_path(str(script))
            first = target.read_bytes()
            run_path(str(script))
            self.assertEqual(target.read_bytes(), first)
            with ZipFile(target) as archive:
                self.assertCountEqual(archive.namelist(), files)
                for info in archive.infolist():
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr >> 16, 0o100644)
                    self.assertEqual(archive.read(info), info.filename.encode() + b"\n")
