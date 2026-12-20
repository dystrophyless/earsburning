"""CLI and module-hygiene tests for the standalone orchestrator tools."""
import ast
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORCH = ROOT / "orchestrator"
REMOVED_MODULES = frozenset({
    "backend", "bb", "delivery", "graph", "phone", "preflight",
    "project_map", "proof", "reasons", "recovery", "sdd", "tasks",
})


class CliToolsTests(unittest.TestCase):
    def invoke(self, *args: str):
        return subprocess.run(
            [sys.executable, "-B", "-m", "orchestrator", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_help_lists_only_roles_and_bb_check(self):
        proc = self.invoke("--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("{roles,bb-check}", proc.stdout)
        for removed in ("start", "resume", "trace", "retire", "recover", "proof", "phone", "alert"):
            self.assertNotIn(removed, proc.stdout)

    def test_roles_exits_zero(self):
        proc = self.invoke("roles")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(proc.stdout.strip().splitlines()), 6)

    def test_removed_start_command_exits_two(self):
        proc = self.invoke("start")
        self.assertEqual(proc.returncode, 2)

    def test_no_non_test_module_imports_removed_modules(self):
        for path in sorted(ORCH.glob("*.py")):
            if path.name.startswith("test_"):
                continue
            tree = ast.parse(path.read_text(encoding="utf8"))
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported.update(alias.name.split("."))
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        imported.update(node.module.split("."))
                    for alias in node.names:
                        imported.add(alias.name)
            overlap = imported & REMOVED_MODULES
            self.assertFalse(overlap, f"{path.name} imports removed modules: {overlap}")


if __name__ == "__main__":
    unittest.main()
