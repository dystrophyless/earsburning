"""Compare app/src/competitor-names.ts with Python's own rules over every code point.

Local check, run before the PR: it needs no build or browser, only Node 22.18+.
From the worktree root run python -B -m unittest discover -s app -p "test_competitor_names.py".
"""

import json
import re
import subprocess
import unicodedata
from pathlib import Path
from unittest import SkipTest, TestCase

MODULE = Path(__file__).with_name("src") / "competitor-names.ts"

SCRIPT = """
const mod = await import(process.argv[1]);
const casefolded = JSON.parse(await new Promise((resolve) => {
  let data = "";
  process.stdin.on("data", (chunk) => { data += chunk; });
  process.stdin.on("end", () => resolve(data));
}));
const fold = {};
const spaces = [];
for (let cp = 0; cp <= 0x10ffff; cp++) {
  if (cp >= 0xd800 && cp <= 0xdfff) continue;
  const ch = String.fromCodePoint(cp);
  const folded = mod.foldName(ch);
  if (folded !== ch) fold[cp] = folded;
  if (mod.tidyName("a" + ch + "b") === "a b") spaces.push(cp);
}
const ofCasefold = {};
for (const [cp, text] of Object.entries(casefolded)) ofCasefold[cp] = mod.foldName(text);
console.log(JSON.stringify({
  fold, spaces, ofCasefold,
  strasse: [mod.foldName("STRA\\u1e9eE"), mod.foldName("strasse")],
  emoji: mod.nameLength("a".repeat(79) + "\\u{1f600}"),
}));
"""


def node_version():
    out = subprocess.run(["node", "--version"], capture_output=True, text=True, check=True).stdout
    return tuple(int(n) for n in re.findall(r"\d+", out)[:3])


class CompetitorNamesTest(TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            version = node_version()
        except (OSError, subprocess.CalledProcessError):
            raise SkipTest("node is not available")
        if version < (22, 18):
            raise SkipTest(f"node {version} is older than 22.18, which cannot import TypeScript files")
        unicode_node = subprocess.run(
            ["node", "-p", "process.versions.unicode"], capture_output=True, text=True, check=True
        ).stdout.strip()
        as_tuple = lambda v: tuple(int(n) for n in v.split("."))  # noqa: E731
        if as_tuple(unicodedata.unidata_version) > as_tuple(unicode_node):
            raise SkipTest(
                f"Python's Unicode {unicodedata.unidata_version} is newer than Node's {unicode_node}; "
                "the exhaustive comparison would report differences that are not bugs"
            )
        folded = {}
        for cp in range(0x110000):
            if 0xD800 <= cp <= 0xDFFF:
                continue
            ch = chr(cp)
            if ch.casefold() != ch:
                folded[cp] = ch.casefold()
        result = subprocess.run(
            ["node", "--no-warnings", "--input-type=module", "-e", SCRIPT, MODULE.resolve().as_uri()],
            input=json.dumps(folded),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if result.returncode:
            raise AssertionError(result.stderr)
        cls.out = json.loads(result.stdout)
        cls.casefolded = folded

    def fold(self, cp):
        return self.out["fold"].get(str(cp), chr(cp))

    def test_equal_casefold_means_equal_fold(self):
        groups = {}
        for cp in range(0x110000):
            if 0xD800 <= cp <= 0xDFFF:
                continue
            groups.setdefault(self.casefolded.get(cp, chr(cp)), set()).add(self.fold(cp))
        split = {key: folds for key, folds in groups.items() if len(folds) > 1}
        self.assertEqual(split, {})

    def test_fold_of_a_casefolded_text_equals_fold_of_the_code_point(self):
        for cp in self.casefolded:
            with self.subTest(cp=hex(cp)):
                self.assertEqual(self.fold(cp), self.out["ofCasefold"][str(cp)])

    def test_capital_sharp_s(self):
        self.assertEqual(self.out["strasse"][0], self.out["strasse"][1])

    def test_length_counts_code_points(self):
        self.assertEqual(self.out["emoji"], len("a" * 79 + "\U0001f600"))
        self.assertEqual(self.out["emoji"], 80)

    def test_whitespace_matches_python(self):
        expected = [cp for cp in range(0x110000) if not 0xD800 <= cp <= 0xDFFF and chr(cp).isspace()]
        self.assertEqual(self.out["spaces"], expected)
