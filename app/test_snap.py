"""Run npm run build:prototype before python -B -m unittest test_snap."""

from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from unittest import TestCase
from unittest.mock import patch

import snap


class SnapshotTests(TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.output = Path(scratch) / "screens"
        self.output.mkdir()
        self.old_file = self.output / "S0--old--desktop.png"
        self.old_file.write_bytes(b"previous screenshot")

    def run_snap(self, feature):
        return subprocess.run(
            [sys.executable, "-B", "snap.py", feature, "--out", str(self.output)],
            cwd=snap.ROOT, capture_output=True, text=True, timeout=60,
        )

    def assert_previous_output(self):
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])
        self.assertEqual(list(self.output.iterdir()), [self.old_file])
        self.assertEqual(self.old_file.read_bytes(), b"previous screenshot")

    def test_example_captures_every_state_and_replaces_existing_output(self):
        result = self.run_snap("example")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Captured 12 screenshots", result.stdout)
        expected = {
            f"{screen}--{state}--{size}.png": width
            for screen in ("S1", "S2")
            for state in ("default", "empty", "long-text")
            for size, width in (("desktop", 1440), ("mobile", 390))
        }
        self.assertEqual({png.name for png in self.output.iterdir()}, expected.keys())
        for name, width in expected.items():
            with self.subTest(png=name):
                data = (self.output / name).read_bytes()
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(data[12:16], b"IHDR")
                self.assertEqual(struct.unpack(">I", data[16:20])[0], width)
                self.assertIn(b"IDAT", data)

    def test_unknown_feature_leaves_existing_output(self):
        result = self.run_snap("issue-unknown")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Unknown prototype feature", result.stderr)
        self.assert_previous_output()

    def test_unrelated_file_in_output_is_rejected_before_launch(self):
        unrelated = self.output / "notes.txt"
        unrelated.write_bytes(b"keep these notes")
        errors = StringIO()
        with patch.object(snap, "launch") as launch, redirect_stderr(errors):
            code = snap.main(["example", "--out", str(self.output)])

        self.assertEqual(code, 2)
        launch.assert_not_called()
        self.assertIn(unrelated.name, errors.getvalue())
        self.assertEqual({item.name for item in self.output.iterdir()}, {self.old_file.name, unrelated.name})
        self.assertEqual(unrelated.read_bytes(), b"keep these notes")
        self.assertEqual(self.old_file.read_bytes(), b"previous screenshot")

    def test_subdirectory_with_snapshot_name_is_rejected(self):
        subdirectory = self.output / "S1--old--mobile.png"
        subdirectory.mkdir()
        note = subdirectory / "notes.txt"
        note.write_bytes(b"keep these notes")

        result = self.run_snap("example")

        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(subdirectory.name, result.stderr)
        self.assertEqual(note.read_bytes(), b"keep these notes")
        self.assertEqual(self.old_file.read_bytes(), b"previous screenshot")

    def test_unrelated_file_added_during_capture_is_preserved(self):
        snap.previous_screenshots(self.output)
        scratch = self.output.parent / "staging"
        stage = scratch / "screens"
        stage.mkdir(parents=True)
        (stage / "S1--default--desktop.png").write_bytes(b"new screenshot")
        unrelated = self.output / "late.txt"
        unrelated.write_bytes(b"added during capture")

        with self.assertRaisesRegex(snap.InvalidOutputError, "late.txt"):
            snap.replace_output(stage, self.output)

        self.assertEqual(unrelated.read_bytes(), b"added during capture")
        self.assertEqual(self.old_file.read_bytes(), b"previous screenshot")
        self.assertEqual(set(self.output.parent.iterdir()), {self.output, scratch})

    def test_missing_bundle_leaves_existing_output(self):
        errors = StringIO()
        with patch.object(snap, "DIST", self.output.parent / "missing"), redirect_stderr(errors):
            code = snap.main(["example", "--out", str(self.output)])
        self.assertEqual(code, 2)
        self.assertIn("npm run build:prototype", errors.getvalue())
        self.assert_previous_output()

    def test_invalid_state_reports_failure_after_capturing_a_valid_state(self):
        errors = StringIO()
        # The real bundle renders the first state, then returns an error marker
        # for the second. Only the manifest lookup is substituted.
        with (
            patch.object(snap, "read_screens", return_value={"S1": ["default", "missing-state"]}),
            patch.object(snap, "capture", wraps=snap.capture) as capture,
            redirect_stderr(errors),
        ):
            code = snap.main(["example", "--out", str(self.output)])
        self.assertEqual(code, 1)
        self.assertIn("Unknown state: missing-state", errors.getvalue())
        self.assertEqual(capture.call_count, 3)
        self.assert_previous_output()

    def test_zero_states_leaves_existing_output(self):
        errors = StringIO()
        with patch.object(snap, "read_screens", return_value={"S1": []}), redirect_stderr(errors):
            code = snap.main(["example", "--out", str(self.output)])
        self.assertEqual(code, 1)
        self.assertIn("no states", errors.getvalue())
        self.assert_previous_output()

    def test_timeout_leaves_existing_output(self):
        errors = StringIO()
        with TemporaryDirectory() as bundle:
            dist = Path(bundle)
            (dist / "prototype.html").write_text(
                '<script>window.__EB_PROTOTYPES__ = {"example": {"S1": ["loading"]}};</script>',
                encoding="utf-8",
            )
            with patch.object(snap, "DIST", dist), patch.object(snap, "TIMEOUT_MS", 1_000), redirect_stderr(errors):
                code = snap.main(["example", "--out", str(self.output)])
        self.assertEqual(code, 1)
        self.assertIn("S1 / loading / desktop", errors.getvalue())
        self.assertIn("Timeout", errors.getvalue())
        self.assert_previous_output()

    def test_snapshot_blocks_http_and_websocket_requests_to_another_origin(self):
        with TemporaryDirectory() as bundle, snap.serve(Path(bundle)) as other_origin:
            dist = Path(bundle)
            (dist / "allowed.txt").write_text("local fixture", encoding="utf-8")
            (dist / "prototype.html").write_text(
                '<script>window.__EB_PROTOTYPES__ = {"example": {"S1": ["default"]}};</script>'
                '<script type="module">'
                f'const other = {json.dumps(other_origin)};'
                'if (location.search) {'
                '  const local = await fetch("/allowed.txt");'
                '  await Promise.all(['
                '    fetch(`${other}/unexpected-http`, {mode: "no-cors"}).catch(() => {}),'
                '    new Promise(resolve => {'
                '      const socket = new WebSocket(`${other.replace("http:", "ws:")}/unexpected-ws`);'
                '      socket.addEventListener("error", resolve);'
                '      socket.addEventListener("close", resolve);'
                '    }),'
                '  ]);'
                '  if (await local.text() === "local fixture") {'
                '    document.body.setAttribute("data-prototype-ready", "");'
                '  }'
                '}'
                '</script>',
                encoding="utf-8",
            )
            with (
                patch.object(snap.StaticBundle, "do_GET", autospec=True, side_effect=snap.StaticBundle.do_GET) as get,
                TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as log,
            ):
                result = subprocess.run(
                    [sys.executable, "-B", "-c",
                     "from pathlib import Path; import snap, sys; "
                     "snap.DIST = Path(sys.argv.pop(1)); sys.exit(snap.main())",
                     str(dist), "example", "--out", str(self.output)],
                    cwd=snap.ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=30,
                )
                paths = {call.args[0].path for call in get.call_args_list}
                log.seek(0)
                self.assertEqual(result.returncode, 0, log.read())

        self.assertEqual(len(list(self.output.glob("*.png"))), 2)
        self.assertNotIn("/unexpected-http", paths)
        self.assertNotIn("/unexpected-ws", paths)
