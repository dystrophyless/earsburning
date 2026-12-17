"""The managed suite verifies product code, not only the orchestrator (#73)."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

from .checks import SUITE, verify

ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get("EB_CHECK_IMAGE", "")


def _index(*needle):
    return next(i for i, args in enumerate(SUITE) if all(n in args for n in needle))


class ProductSuite(unittest.TestCase):
    def test_suite_covers_discover_and_landing(self):
        self.assertIn("discover", SUITE[_index("ruff")])
        self.assertIn("landing", SUITE[_index("ruff")])
        self.assertIn("discover", SUITE[_index("unittest", "-p")])
        self.assertIn("landing.test_server", SUITE[_index("landing.test_server")])

    def test_product_failure_is_reported_per_command(self):
        discover = " ".join(SUITE[_index("unittest", "-p")])

        def fake(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 1 if " ".join(argv).endswith(discover) else 0)

        with patch("orchestrator.checks.subprocess.run", side_effect=fake):
            results = verify(Path("."), "sha256:" + "a" * 64, 60)
        self.assertEqual({r["command"]: r["exit_code"] for r in results},
                         {" ".join(a): int(" ".join(a) == discover) for a in SUITE})


@unittest.skipUnless(IMAGE, "set EB_CHECK_IMAGE to run the suite in the verifier image")
class ProductSuiteInContainer(unittest.TestCase):
    def test_failing_discover_test_fails_the_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            ignore = shutil.ignore_patterns("node_modules", "__pycache__", ".git")
            for name in ("discover", "landing"):
                shutil.copytree(ROOT / name, tree / name, ignore=ignore)
            (tree / "discover" / "test_candidate_regression.py").write_text(
                "import unittest\n\n\nclass T(unittest.TestCase):\n"
                "    def test_fails(self):\n        self.fail('candidate regression')\n")
            for path in [tree, *tree.rglob("*")]:
                path.chmod(0o755 if path.is_dir() else 0o644)
            results = {r["command"]: r["exit_code"] for r in verify(tree, IMAGE, 120)}
        self.assertNotEqual(results[" ".join(SUITE[_index("unittest", "-p")])], 0)
        self.assertEqual(results[" ".join(SUITE[_index("landing.test_server")])], 0)
