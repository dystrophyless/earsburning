"""Offline tests for saving partial paid results in docs/product/decider/pilot.py (#381)."""
import csv
import importlib.util
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PILOT_PATH = ROOT / "docs" / "product" / "decider" / "pilot.py"
HEADER = ["product", "thread_id", "eligible", "p_request", "p_fit"]
SAMPLE_PAIRS = [
    ("Claude Code", "https://news.ycombinator.com/item?id=101", "1"),
    ("Codex", "https://news.ycombinator.com/item?id=102", "0"),
    ("Cursor", "https://news.ycombinator.com/item?id=103", "1"),
]


def _load_pilot():
    spec = importlib.util.spec_from_file_location("pilot_under_test", PILOT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_pairs(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["product", "thread", "eligible"])
        writer.writerows(rows)


def _read_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class PilotPartialResults(unittest.TestCase):
    def test_refusal_keeps_flushed_rows_and_resume_completes_scores(self):
        pilot = _load_pilot()
        expected_scores = {
            "Claude Code": (0.8123, 0.7456),
            "Codex": (0.2345, 0.1234),
            "Cursor": (0.9100, 0.8500),
        }
        original_scores = "product,thread_id,eligible,p_request,p_fit\nOld,1,0,0.1000,0.1000\n"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pairs_path = tmp_path / "pairs.csv"
            scores_path = tmp_path / "scores.csv"
            partial_path = tmp_path / "scores.partial.csv"
            _write_pairs(pairs_path, SAMPLE_PAIRS)
            scores_path.write_text(original_scores, encoding="utf-8")

            requested_first = []
            flushed_before_third_call = []

            def fake_urlopen_first(req, timeout=None):
                url = req.full_url if hasattr(req, "full_url") else req
                if "hn.algolia.com" in url:
                    return _FakeResponse(json.dumps({"title": "Need a tool", "text": "Help"}).encode())
                payload = json.loads(req.data.decode())
                product = payload["state"]["product"].split(":", 1)[0]
                requested_first.append(product)
                if len(requested_first) == 3:
                    flushed_before_third_call.extend(_read_csv(partial_path))
                    raise urllib.error.HTTPError(url, 402, "Payment Required", {}, None)
                p_req, p_fit = expected_scores[product]
                body = {"answers": {"request": {"probabilities": {"request": p_req}},
                                    "fit": {"noul": p_fit}}}
                return _FakeResponse(json.dumps(body).encode())

            with (
                patch.object(pilot, "PAIRS", pairs_path),
                patch.object(pilot, "SCORES", scores_path),
                patch.dict(os.environ, {"OPENROUTER_API_KEY": "fake-key-for-test"}, clear=False),
                patch.object(pilot.urllib.request, "urlopen", side_effect=fake_urlopen_first),
                patch.object(pilot.time, "sleep"),
            ):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    pilot.score()
            self.assertEqual(ctx.exception.code, 402)
            self.assertEqual(requested_first, ["Claude Code", "Codex", "Cursor"])
            self.assertEqual(
                flushed_before_third_call,
                [
                    HEADER,
                    ["Claude Code", "101", "1", "0.8123", "0.7456"],
                    ["Codex", "102", "0", "0.2345", "0.1234"],
                ],
            )
            self.assertEqual(_read_csv(partial_path), flushed_before_third_call)
            self.assertEqual(scores_path.read_text(encoding="utf-8"), original_scores)

            requested_second = []
            fetched_threads_second = []

            def fake_urlopen_second(req, timeout=None):
                url = req.full_url if hasattr(req, "full_url") else req
                if "hn.algolia.com" in url:
                    fetched_threads_second.append(url.rsplit("/", 1)[-1])
                    return _FakeResponse(json.dumps({"title": "Need a tool", "text": "Help"}).encode())
                payload = json.loads(req.data.decode())
                product = payload["state"]["product"].split(":", 1)[0]
                requested_second.append(product)
                p_req, p_fit = expected_scores[product]
                body = {"answers": {"request": {"probabilities": {"request": p_req}},
                                    "fit": {"noul": p_fit}}}
                return _FakeResponse(json.dumps(body).encode())

            with (
                patch.object(pilot, "PAIRS", pairs_path),
                patch.object(pilot, "SCORES", scores_path),
                patch.dict(os.environ, {"OPENROUTER_API_KEY": "fake-key-for-test"}, clear=False),
                patch.object(pilot.urllib.request, "urlopen", side_effect=fake_urlopen_second),
                patch.object(pilot.time, "sleep"),
            ):
                pilot.score()

            self.assertEqual(fetched_threads_second, ["103"])
            self.assertEqual(requested_second, ["Cursor"])
            self.assertFalse(partial_path.exists())
            self.assertEqual(
                _read_csv(scores_path),
                [
                    HEADER,
                    ["Claude Code", "101", "1", "0.8123", "0.7456"],
                    ["Codex", "102", "0", "0.2345", "0.1234"],
                    ["Cursor", "103", "1", "0.9100", "0.8500"],
                ],
            )

    def test_completed_partial_replaces_scores_without_requests(self):
        pilot = _load_pilot()
        rows = [
            HEADER,
            ["Claude Code", "101", "1", "0.8123", "0.7456"],
            ["Codex", "102", "0", "0.2345", "0.1234"],
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pairs_path = tmp_path / "pairs.csv"
            scores_path = tmp_path / "scores.csv"
            partial_path = tmp_path / "scores.partial.csv"
            _write_pairs(pairs_path, SAMPLE_PAIRS[:2])
            scores_path.write_text("stale\n", encoding="utf-8")
            with partial_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerows(rows)

            with (
                patch.object(pilot, "PAIRS", pairs_path),
                patch.object(pilot, "SCORES", scores_path),
                patch.dict(os.environ, {"OPENROUTER_API_KEY": "fake-key-for-test"}, clear=False),
                patch.object(pilot.urllib.request, "urlopen", side_effect=AssertionError("unexpected call")),
                patch.object(pilot.time, "sleep"),
            ):
                pilot.score()

            self.assertFalse(partial_path.exists())
            self.assertEqual(_read_csv(scores_path), rows)
