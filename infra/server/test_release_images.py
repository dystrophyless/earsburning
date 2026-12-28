"""Pin triggers and security guardrails in release-images.yml (stdlib only)."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release-images.yml"


def _top_level_block(text: str, key: str) -> str:
    pattern = re.compile(rf"(?m)^{re.escape(key)}:")
    match = pattern.search(text)
    if match is None:
        raise AssertionError(f"Missing top-level section {key!r}")
    lines: list[str] = []
    for raw in text[match.start() :].splitlines()[1:]:
        if raw and not raw.startswith(" ") and not raw.startswith("#"):
            break
        lines.append(raw)
    return "\n".join(lines)


class ReleaseImagesWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = WORKFLOW.read_bytes()
        cls.text = cls.raw.decode("utf-8")

    def test_lf_line_endings(self) -> None:
        self.assertNotIn(b"\r", self.raw)

    def test_triggers_push_to_main_and_keeps_workflow_dispatch(self) -> None:
        on_block = _top_level_block(self.text, "on")
        self.assertRegex(
            on_block,
            r"(?ms)^  push:\n    branches: \[main\]\s*$",
        )
        self.assertRegex(
            on_block,
            r"(?ms)^  workflow_dispatch:\n    inputs:\n      ref:\n",
        )
        self.assertIn("        required: true", on_block)
        self.assertIn("        type: string", on_block)

    def test_ref_falls_back_to_pushed_commit(self) -> None:
        self.assertIn("REF: ${{ inputs.ref || github.sha }}", self.text)
        self.assertNotIn("REF: ${{ inputs.ref }}\n", self.text)

    def test_references_no_secrets(self) -> None:
        self.assertNotIn("secrets.", self.text)

    def test_keeps_main_condition_verification_scan_and_permissions(self) -> None:
        self.assertRegex(self.text, r"(?m)^permissions: \{\}$")
        concurrency = _top_level_block(self.text, "concurrency")
        self.assertIn("  group: release-images", concurrency)
        self.assertIn("  cancel-in-progress: false", concurrency)

        self.assertIn("if: github.ref == 'refs/heads/main'", self.text)
        self.assertIn("      contents: read", self.text)
        self.assertIn("      packages: write", self.text)
        self.assertIn("GHCR_TOKEN: ${{ github.token }}", self.text)
        self.assertIn("persist-credentials: false", self.text)

        self.assertIn('[[ ! "$sha" =~ ^[0-9a-f]{40}$ ]]', self.text)
        self.assertIn('git merge-base --is-ancestor "$sha" origin/main', self.text)
        self.assertRegex(
            self.text,
            r"(?m)^  TRIVY_IMAGE: aquasec/trivy:[^@\s]+@sha256:[0-9a-f]{64}$",
        )
        self.assertIn("--severity CRITICAL --ignore-unfixed --exit-code 1", self.text)

        uses = re.findall(r"(?m)^\s*-\s+uses:\s+(\S+)", self.text)
        self.assertTrue(uses)
        for action in uses:
            self.assertRegex(action, r"^[^@\s]+@[0-9a-f]{40}$", action)

    def test_no_deploy_or_cloud_access(self) -> None:
        for forbidden in ("id-token:", "ssh ", "scp ", "rsync ", "aws ", "terraform", "release.py"):
            self.assertNotIn(forbidden, self.text.lower(), forbidden)


if __name__ == "__main__":
    unittest.main()
