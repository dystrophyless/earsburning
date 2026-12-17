"""Exercise the tracked skill bundle with an empty agent home and no package manager."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class LocalSkillsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.checkout = self.home / "fresh checkout"
        self.skills = self.checkout / ".agents" / "skills"
        root = Path(__file__).resolve().parents[1]
        scripts = self.checkout / "scripts"
        scripts.mkdir(parents=True)
        for file in ("setup-skills.py", "skills-lock.json", "install-gstack.sh"):
            shutil.copyfile(root / "scripts" / file, scripts / file)
        lock = json.loads((scripts / "skills-lock.json").read_text(encoding="utf8"))
        source = root / ".agents" / "skills"
        for name in lock["superpowers"]["sha256"]:
            dst = self.skills / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, dst)
        for name in ("eb-groom-issue", "eb-qa-evidence"):
            shutil.copytree(source / name, self.skills / name)
        shutil.copytree(root / ".claude" / "skills", self.checkout / ".claude" / "skills",
                        ignore=shutil.ignore_patterns("gstack"))

    def invoke(self, *args):
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), PATH="")
        return subprocess.run(
            [sys.executable, "-I", "-B", self.checkout / "scripts/setup-skills.py", *args],
            cwd=self.home, env=env, capture_output=True, text=True, timeout=30,
        )

    def test_claude_entries_point_at_tracked_skills(self):
        entries = self.checkout / ".claude" / "skills"
        names = sorted(path.parent.name for path in entries.glob("*/SKILL.md"))
        self.assertEqual(len(names), 8)
        for name in names:
            text = (entries / name / "SKILL.md").read_text(encoding="utf8")
            self.assertIn(f"name: {name}\n", text)
            self.assertIn(f".agents/skills/{name}/SKILL.md", text)
            self.assertTrue((self.skills / name / "SKILL.md").is_file())

    def test_new_skill_needs_claude_entry(self):
        extra = self.skills / "new-skill" / "SKILL.md"
        extra.parent.mkdir()
        extra.write_text("---\nname: new-skill\ndescription: test\n---\n", encoding="utf8")
        result = self.invoke()
        self.assertIn("Stale Claude Code entry: new-skill", result.stderr)

    def test_stale_claude_entry_rejected(self):
        path = self.checkout / ".claude" / "skills" / "eb-qa-evidence" / "SKILL.md"
        path.write_text("---\nname: eb-qa-evidence\ndescription: old\n---\n", encoding="utf8")
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Stale Claude Code entry", result.stderr)

    def test_empty_home_runs_offline(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.home / ".agents").exists())
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.checkout / ".runs").exists())

    def test_damaged_reference_rejected(self):
        doc = self.skills / "requesting-code-review/code-reviewer.md"
        doc.write_text("changed", encoding="utf8")
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(doc.name, result.stderr)

    def test_no_global_fallback(self):
        doc = self.skills / "test-driven-development/SKILL.md"
        copy = self.home / ".agents/skills/test-driven-development/SKILL.md"
        copy.parent.mkdir(parents=True)
        shutil.move(doc, copy)
        self.assertNotEqual(self.invoke().returncode, 0)

    def test_optional_gstack_needs_local_source(self):
        result = self.invoke("--verify-gstack")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gstack", result.stderr)
