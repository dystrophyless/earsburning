"""Run npm run build before python -B -m unittest test_prototype_build."""

from pathlib import Path
from unittest import TestCase

DIST = Path(__file__).resolve().with_name("dist")


class ProductionBuildTests(TestCase):
    def test_production_bundle_excludes_prototype(self):
        self.assertTrue((DIST / "index.html").is_file(), "Build the app first: npm run build")
        for asset in DIST.rglob("*"):
            if not asset.is_file():
                continue
            with self.subTest(asset=asset.relative_to(DIST)):
                self.assertNotEqual(asset.name, "prototype.html")
                data = asset.read_bytes()
                for marker in (b"data-prototype", b"__EB_PROTOTYPES__"):
                    self.assertFalse(marker in data, f"Found {marker!r} in {asset.relative_to(DIST)}")
