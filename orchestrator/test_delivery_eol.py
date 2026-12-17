"""Managed commits use Git's end-of-line conversion. Only temporary repositories use real Git."""

import json
import subprocess
import unittest

from orchestrator import test_delivery


class LineEndingTests(unittest.TestCase):
    # Reuse the offline delivery fixture without rerunning its tests.
    setUp = test_delivery.LocalGitTests.setUp
    api = test_delivery.LocalGitTests.api

    def blob(self, name):
        return subprocess.run(["git", "-C", str(self.tree), "cat-file", "blob", f"HEAD:{name}"],
                              capture_output=True, check=True).stdout

    def publish(self, autocrlf):
        # Set explicitly. A host may default core.autocrlf in its system config.
        self.git("config", "core.autocrlf", autocrlf)
        (self.tree / "new.txt").write_bytes(b"created\r\n")
        files = self.item.changes()
        self.item.publish("Verified tests", self.item.snapshot())
        self.assertEqual(len(self.posts), 1)
        changed = self.git("-C", str(self.tree), "diff-tree", "-r", "--name-only", "HEAD^", "HEAD")
        self.assertEqual(changed.splitlines(), sorted(files))
        return files

    def test_autocrlf_commits_lf_and_only_changed_lines(self):
        (self.tree / "example.txt").write_bytes(b"before\r\nafter\r\n")
        self.publish("true")
        self.assertEqual(self.blob("example.txt"), b"before\nafter\n")
        self.assertEqual(self.blob("new.txt"), b"created\n")
        stat = self.git("-C", str(self.tree), "diff", "--numstat", "HEAD^", "HEAD", "--", "example.txt")
        self.assertEqual(stat.split()[:2], ["1", "0"])

    def test_without_conversion_commits_reviewed_bytes(self):
        files = self.publish("false")
        for name, content in files.items():
            self.assertEqual(self.blob(name), content)
        self.assertEqual(self.blob("example.txt"), b"after\r\n")

    def test_eol_attribute_is_respected(self):
        tree = str(self.tree)
        (self.tree / ".gitattributes").write_bytes(b"*.txt text eol=lf\n")
        self.git("-C", tree, "add", ".gitattributes")
        self.git("-C", tree, "commit", "-m", "trusted attributes")
        marker = json.loads(self.item.marker.read_text(encoding="utf8"))
        marker["base"] = self.git("-C", tree, "rev-parse", "HEAD")
        self.item.marker.write_text(json.dumps(marker), encoding="utf8")
        self.publish("false")
        self.assertEqual(self.blob("example.txt"), b"after\n")
        self.assertEqual(self.blob("new.txt"), b"created\n")


if __name__ == "__main__":
    unittest.main()
