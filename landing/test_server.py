"""Fault-injection and contract tests for landing/server.py (#31).

Run from the repository root after `npm run build` in landing/:
    python -m unittest landing/test_server.py -v
"""

from __future__ import annotations

import http.client
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402

P = "Qa7f3c9e2b1d4a6058Zz01"


class LogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        server.LOG_PATH = self.dir / "events.jsonl"
        server.OPS_PATH = self.dir / "events-ops.jsonl"
        server.init_log()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def lines(self, path: Path) -> list[dict]:
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_failed_fsync_is_rolled_back_and_reported(self) -> None:
        self.assertTrue(server.record({"event": "landing_requested", "p": P}))
        with mock.patch.object(server.os, "fsync", side_effect=[OSError("disk")] + [None] * 20), redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "starter", "p": P}))
        self.assertTrue(server.record({"event": "landing_requested", "p": P}))
        rows = self.lines(server.LOG_PATH)
        self.assertEqual([r["event"] for r in rows], ["landing_requested", "landing_requested"])
        self.assertEqual([r["seq"] for r in rows], [1, 2])
        ops = self.lines(server.OPS_PATH)
        self.assertEqual(ops[0]["kind"], "event_not_recorded")
        self.assertTrue(ops[0]["rolled_back"])
        self.assertEqual(ops[0]["event"], "continue_activated")

    def test_unrecoverable_write_halts_measurement(self) -> None:
        real_open = Path.open

        def broken_open(self, mode="r", *a, **k):  # append works, rollback (truncate) fails
            if mode == "r+b":
                raise OSError("read-only")
            return real_open(self, mode, *a, **k)

        with mock.patch.object(server.os, "fsync", side_effect=OSError("disk")), \
                mock.patch.object(Path, "open", broken_open), redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "pro", "p": P}))
        with redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "pro", "p": P}))
        self.assertEqual(self.lines(server.OPS_PATH)[-1]["reason"], "log_compromised")
        # The unconfirmed row is still on disk; a restart must not resume measurement.
        self.assertEqual([r["event"] for r in self.lines(server.LOG_PATH)], ["continue_activated"])
        with redirect_stderr(io.StringIO()):
            server.init_log()
            self.assertTrue(server._compromised)
            self.assertFalse(server.record({"event": "reserve_activated", "tier": "pro", "p": P}))
        marker = json.loads(server.halt_path().read_text(encoding="utf-8"))
        self.assertEqual((marker["seq"], marker["offset"], marker["reason"]), (1, 0, "rollback_failed"))
        # Confirmed repair removes exactly that row, then measurement resumes.
        with redirect_stderr(io.StringIO()), mock.patch("builtins.print"):
            self.assertTrue(server.repair_log())
            server.init_log()
        self.assertFalse(server._compromised)
        self.assertEqual(self.lines(server.LOG_PATH), [])
        self.assertTrue(server.record({"event": "landing_requested", "p": P}))
        self.assertEqual(self.lines(server.LOG_PATH)[0]["seq"], 1)

    def test_unsynced_rollback_halts_across_restart(self) -> None:
        self.assertTrue(server.record({"event": "landing_requested", "p": P}))
        fsync = [OSError("disk"), OSError("disk")] + [None] * 20  # write fails, then rollback sync fails
        with mock.patch.object(server.os, "fsync", side_effect=fsync), redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "starter", "p": P}))
        self.assertTrue(server._compromised)
        with redirect_stderr(io.StringIO()):
            server.init_log()
        self.assertTrue(server._compromised)
        kinds = [r["kind"] for r in self.lines(server.OPS_PATH)]
        self.assertIn("measurement_halted", kinds)
        self.assertEqual(json.loads(server.halt_path().read_text(encoding="utf-8"))["reason"], "rollback_not_synced")

    def test_halt_survives_restart_without_marker(self) -> None:
        real_open = Path.open

        def broken_open(path, mode="r", *a, **k):  # rollback and marker creation both fail
            if mode == "r+b" or path.name.endswith(".halted"):
                raise OSError("read-only")
            return real_open(path, mode, *a, **k)

        fsync = [OSError("disk")] + [None] * 20  # only the event write fails
        with mock.patch.object(server.os, "fsync", side_effect=fsync), \
                mock.patch.object(Path, "open", broken_open), redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "starter", "p": P}))
        self.assertFalse(server.halt_path().exists())
        self.assertEqual([r["event"] for r in self.lines(server.LOG_PATH)], ["continue_activated"])
        with redirect_stderr(io.StringIO()):
            server.init_log()
            self.assertTrue(server._compromised)
            self.assertFalse(server.record({"event": "reserve_activated", "tier": "pro", "p": P}))
        with redirect_stderr(io.StringIO()), mock.patch("builtins.print"):
            self.assertTrue(server.repair_log())
            server.init_log()
        self.assertFalse(server._compromised)
        self.assertEqual(self.lines(server.LOG_PATH), [])

    def test_repair_refuses_unrelated_torn_data(self) -> None:
        self.assertTrue(server.record({"event": "landing_requested", "p": P}))
        fsync = [OSError("disk"), OSError("disk")] + [None] * 20
        with mock.patch.object(server.os, "fsync", side_effect=fsync), redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "starter", "p": P}))
        with server.LOG_PATH.open("ab") as fh:
            fh.write(b'{"seq":99,"event":"contin')
        size = server.LOG_PATH.stat().st_size
        with redirect_stderr(io.StringIO()):
            server.init_log()  # a halted start must not trim the tail on its own
        self.assertTrue(server._compromised)
        self.assertEqual(server.LOG_PATH.stat().st_size, size)
        with mock.patch("builtins.print"):
            self.assertFalse(server.repair_log())
        self.assertEqual(server.LOG_PATH.stat().st_size, size)
        self.assertTrue(server.halt_path().exists())

    def test_torn_ops_write_before_halt_keeps_the_halt(self) -> None:
        with server.OPS_PATH.open("ab") as fh:
            fh.write(b'{"kind":"server_err')  # crash mid-write of an earlier ops line
        real_open = Path.open

        def broken_open(path, mode="r", *a, **k):
            if mode == "r+b" or path.name.endswith(".halted"):
                raise OSError("read-only")
            return real_open(path, mode, *a, **k)

        with mock.patch.object(server.os, "fsync", side_effect=[OSError("disk")] + [None] * 20), \
                mock.patch.object(Path, "open", broken_open), redirect_stderr(io.StringIO()):
            self.assertFalse(server.record({"event": "continue_activated", "tier": "starter", "p": P}))
        with redirect_stderr(io.StringIO()):
            server.init_log()
            self.assertTrue(server._compromised)
            self.assertFalse(server.record({"event": "reserve_activated", "tier": "pro", "p": P}))
        self.assertEqual(server.unresolved_halt()["reason"], "rollback_failed")  # its own line survived
        with redirect_stderr(io.StringIO()), mock.patch("builtins.print"):
            self.assertTrue(server.repair_log())
            server.init_log()
        self.assertFalse(server._compromised)
        self.assertEqual(self.lines(server.LOG_PATH), [])

    def test_damaged_ops_line_halts_until_a_manual_check(self) -> None:
        self.assertTrue(server.record({"event": "continue_activated", "tier": "starter", "p": P}))
        server.OPS_PATH.write_bytes(b'{"kind":"server_err{"kind":"measurement_halted","offset":0}\n')
        with redirect_stderr(io.StringIO()):
            server.init_log()
            self.assertTrue(server._compromised)
            self.assertFalse(server.record({"event": "reserve_activated", "tier": "pro", "p": P}))
        with redirect_stderr(io.StringIO()), mock.patch("builtins.print"):
            self.assertFalse(server.repair_log())
            self.assertEqual(len(self.lines(server.LOG_PATH)), 1)  # nothing removed automatically
            self.assertTrue(server.repair_log(checked=True))
            server.init_log()
        self.assertFalse(server._compromised)
        self.assertEqual(server._seq, 1)

    def test_undecodable_or_kindless_ops_lines_halt(self) -> None:
        for bad in (b"\xff\xfe broken\n", b'{"kind":null}\n', b'{"ts":"x"}\n', b"[1,2]\n"):
            server.OPS_PATH.write_bytes(bad)
            with redirect_stderr(io.StringIO()):
                server.init_log()
            self.assertTrue(server._compromised, bad)
            self.assertEqual(server.unresolved_halt()["reason"], "ops_log_malformed", bad)
            with redirect_stderr(io.StringIO()), mock.patch("builtins.print"):
                self.assertFalse(server.repair_log())
                self.assertTrue(server.repair_log(checked=True))
            self.assertIsNone(server.unresolved_halt(), bad)

    def test_repair_refuses_unexpected_rows(self) -> None:
        server.record({"event": "landing_requested"})
        server.halt_path().write_text('{"seq": 9, "offset": 0}', encoding="utf-8")
        with mock.patch("builtins.print"):
            self.assertFalse(server.repair_log())
        self.assertTrue(server.halt_path().exists())
        self.assertEqual(len(self.lines(server.LOG_PATH)), 1)

    def test_restart_repairs_torn_tail_and_continues_sequence(self) -> None:
        server.record({"event": "landing_requested"})
        server.record({"event": "landing_requested"})
        with server.LOG_PATH.open("ab") as fh:
            fh.write(b'{"seq":3,"event":"contin')
        with redirect_stderr(io.StringIO()):
            server.init_log()
        self.assertFalse(server._compromised)
        server.record({"event": "landing_requested"})
        self.assertEqual([r["seq"] for r in self.lines(server.LOG_PATH)], [1, 2, 3])
        self.assertEqual(self.lines(server.OPS_PATH)[0]["kind"], "log_tail_repaired")


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not (server.DIST / "index.html").is_file():
            raise unittest.SkipTest("run `npm run build` in landing/ first")

    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        server.LOG_PATH = self.dir / "events.jsonl"
        server.OPS_PATH = self.dir / "events-ops.jsonl"
        server.PUBLIC_ORIGIN = ""
        server.init_log()
        self.httpd = server.Server(("127.0.0.1", 0), server.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        server.DIST = server.ROOT / "dist"
        shutil.rmtree(self.dir, ignore_errors=True)

    def request(self, method: str, path: str, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, headers={"User-Agent": "Mozilla/5.0 test", **(headers or {})})
        res = conn.getresponse()
        body = res.read()
        conn.close()
        return res, body

    def events(self) -> list[dict]:
        return [json.loads(x) for x in server.LOG_PATH.read_text(encoding="utf-8").splitlines()] if server.LOG_PATH.exists() else []

    def test_continue_not_counted_when_write_fails(self) -> None:
        with mock.patch.object(server.os, "fsync", side_effect=[OSError("disk")] + [None] * 20), redirect_stderr(io.StringIO()):
            res, body = self.request("POST", f"/continue/starter?p={P}", {"Content-Length": "0"})
        self.assertEqual(res.status, 503)
        self.assertIn(b"No order was placed", body)
        self.assertEqual([e for e in self.events() if e["event"] == "continue_activated"], [])
        ops = [json.loads(x) for x in server.OPS_PATH.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(ops[-1]["event"], "continue_activated")

    def test_unrecorded_visit_is_not_served(self) -> None:
        for path, event in (("/", "landing_requested"), ("/reserve/pro", "summary_requested"),
                            ("/reserved/pro", "reveal_requested")):
            with mock.patch.object(server.os, "fsync", side_effect=[OSError("disk")] + [None] * 20), redirect_stderr(io.StringIO()):
                res, body = self.request("GET", f"{path}?p={P}")
            self.assertEqual(res.status, 503, path)
            self.assertIn(b"No order was placed", body)
            ops = [json.loads(x) for x in server.OPS_PATH.read_text(encoding="utf-8").splitlines()]
            self.assertEqual((ops[-1]["kind"], ops[-1]["event"]), ("event_not_recorded", event))
        self.assertEqual(self.events(), [])
        self.assertFalse(server._compromised)

    def test_video_seek_ranges_are_not_visits(self) -> None:
        for name in ("discover", "discover-mobile"):
            path = f"/brand/{name}.webm"
            res, video = self.request("GET", path)
            size = len(video)
            self.assertEqual((res.status, res.getheader("Accept-Ranges")), (200, "bytes"))
            self.assertGreater(size, 1000)
            for requested, start, end in (("100-199", 100, 199), ("-30", size - 30, size - 1),
                                          ("200-", 200, size - 1), (f"500-{size}", 500, size - 1)):
                res, chunk = self.request("GET", path, {"Range": "bytes=" + requested})
                self.assertEqual(res.status, 206)
                self.assertEqual(res.getheader("Content-Range"), f"bytes {start}-{end}/{size}")
                self.assertEqual(chunk, video[start:end + 1])
            res, chunk = self.request("GET", path, {"Range": f"bytes={size}-"})
            self.assertEqual((res.status, chunk, res.getheader("Content-Range")), (416, b"", f"bytes */{size}"))
            res, chunk = self.request("HEAD", path, {"Range": "bytes=0-99"})
            self.assertEqual((res.status, chunk, res.getheader("Content-Length")), (200, b"", str(size)))
        self.assertEqual(self.events(), [])

    def test_origin_policy(self) -> None:
        host = f"http://127.0.0.1:{self.port}"
        cases = {host: 303, None: 303, "null": 403, f"https://127.0.0.1:{self.port}": 403,
                 "http://127.0.0.1:1": 403, "https://evil.example": 403, "not a url": 403,
                 f"{host}/": 403, f"{host}/path": 403, f"{host}?q=1": 403, f"{host}#x": 403,
                 f"http://user@127.0.0.1:{self.port}": 403, "http://127.0.0.1:0": 403,
                 f"http://127.0.0.1:0{self.port}": 403, "http://127.0.0.1:99999": 403}
        for origin, expected in cases.items():
            headers = {"Content-Length": "0", **({"Origin": origin} if origin else {})}
            res, _ = self.request("POST", f"/continue/pro?p={P}", headers)
            self.assertEqual(res.status, expected, origin)
        rows = [e for e in self.events() if e["method"] == "POST"]
        self.assertTrue(all("origin_status" in e for e in rows))
        self.assertEqual(sum(e["event"] == "continue_activated" for e in rows), 2)

    def test_public_origin_includes_scheme(self) -> None:
        server.PUBLIC_ORIGIN = "https://earsburning.app"
        ok, _ = self.request("POST", f"/reserve/pro?p={P}", {"Content-Length": "0", "Origin": "https://earsburning.app"})
        port, _ = self.request("POST", f"/reserve/pro?p={P}", {"Content-Length": "0", "Origin": "https://EarsBurning.app:443"})
        for bad in ("http://earsburning.app", "https://earsburning.app/x", "https://earsburning.app?x",
                    "https://earsburning.app:0", "https://earsburning.app.evil.example"):
            res, _ = self.request("POST", f"/reserve/pro?p={P}", {"Content-Length": "0", "Origin": bad})
            self.assertEqual(res.status, 403, bad)
        self.assertEqual((ok.status, port.status), (303, 303))

    def test_personal_id_validation(self) -> None:
        for raw, status in ((P, "valid"), ("abcdefgh%0A", "invalid"), ("short", "invalid"), (f"{P}&p={P}", "duplicate")):
            self.request("GET", f"/?p={raw}")
            self.assertEqual(self.events()[-1]["p_status"], status, raw)
        res, body = self.request("GET", f"/?p={P}")
        self.assertIn(f'data-p="{P}"'.encode(), body)
        self.assertIn(f'action="/reserve/starter?p={P}"'.encode(), body)

    def test_missing_page_is_not_logged_as_a_visit(self) -> None:
        empty = self.dir / "dist"
        empty.mkdir()
        server.DIST = empty.resolve()
        with redirect_stderr(io.StringIO()):
            res, _ = self.request("GET", f"/?p={P}")
        self.assertEqual(res.status, 503)
        self.assertEqual(self.events(), [])
        ops = [json.loads(x) for x in server.OPS_PATH.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(ops[-1]["kind"], "page_unavailable")

    def test_emergency_error_page_keeps_the_personal_id(self) -> None:
        empty = self.dir / "dist"
        empty.mkdir()
        server.DIST = empty.resolve()
        for path in ("/reserve/starter", "/reserved/business"):
            with redirect_stderr(io.StringIO()):
                res, body = self.request("GET", f"{path}?p={P}")
            self.assertEqual(res.status, 503, path)
            self.assertIn(f'href="/?p={P}#pricing"'.encode(), body)
        self.assertEqual(self.events(), [])

    def test_errors_never_print_client_address(self) -> None:
        err = io.StringIO()
        with mock.patch.object(server, "dist_page", side_effect=RuntimeError("boom")), redirect_stderr(err):
            res, _ = self.request("GET", f"/reserve/pro?p={P}")
        self.assertEqual(res.status, 500)
        self.assertEqual(res.getheader("Referrer-Policy"), "same-origin")
        self.assertNotIn("127.0.0.1", err.getvalue())
        self.assertIn("server_error", err.getvalue())
        with mock.patch.object(server, "dist_page", side_effect=RuntimeError("boom")), redirect_stderr(io.StringIO()):
            res, body = self.request("GET", f"/reserved/pro?p={P}")
        self.assertEqual(res.status, 500)
        self.assertIn(f'href="/?p={P}#pricing"'.encode(), body)

    def test_unknown_methods_get_405_with_headers(self) -> None:
        for method, path, allow in (("PUT", "/continue/starter", "POST"), ("DELETE", "/", "GET, HEAD"),
                                    ("PROPFIND", "/reserve/pro", "GET, HEAD, POST")):
            res, _ = self.request(method, path)
            self.assertEqual(res.status, 405, method)
            self.assertEqual(res.getheader("Allow"), allow)
            self.assertEqual(res.getheader("X-Robots-Tag"), "noindex, nofollow")

    def test_unknown_tier_never_defaults(self) -> None:
        for path in ("/reserve/gold", "/reserve/STARTER", "/continue/starter/extra"):
            res, _ = self.request("POST", f"{path}?p={P}", {"Content-Length": "0"})
            self.assertEqual(res.status, 404, path)
        self.assertFalse(any(e["event"].endswith("_activated") for e in self.events()))


if __name__ == "__main__":
    unittest.main()
