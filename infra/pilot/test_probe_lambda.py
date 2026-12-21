"""Offline tests of the external health probe and its slot cadence."""

import io
import socket
import ssl
import unittest
from collections import defaultdict
from contextlib import redirect_stdout
from email.message import Message
from unittest.mock import Mock, patch
from urllib.error import URLError
from urllib.request import HTTPSHandler
from urllib.response import addinfourl

from infra.pilot.probe_lambda import handler as probe

ENV = {
    "PROBE_URL": "https://app.earsburning.app/healthz",
    "METRIC_NAMESPACE": "earsburning/Probe",
    "METRIC_NAME": "AppHealthz",
    "METRIC_HOST": "app.earsburning.app",
}


def response(status, url=ENV["PROBE_URL"]):
    result = addinfourl(io.BytesIO(b"test response body"), Message(), url, status)
    result.msg = "test response"
    return result


class ClassificationTests(unittest.TestCase):
    def test_response_status(self):
        for status in (200, 204, 301, 404, 503):
            with self.subTest(status=status):
                successful = status in (200, 204)
                opener = Mock(return_value=response(status))
                self.assertEqual(
                    probe.classify(ENV["PROBE_URL"], opener),
                    (successful, "ok" if successful else f"http_{status}"),
                )
                (request,), kwargs = opener.call_args
                self.assertEqual(kwargs, {"timeout": 5})
                self.assertEqual(request.get_method(), "GET")
                self.assertEqual(request.full_url, ENV["PROBE_URL"])
                self.assertEqual(request.header_items(), [("User-agent", "earsburning-probe")])

    def test_network_errors(self):
        cases = [
            (TimeoutError(), "timeout"),
            (URLError(TimeoutError()), "timeout"),
            (ConnectionRefusedError(), "error"),
            (URLError(socket.gaierror()), "error"),
            (URLError(ssl.SSLError()), "error"),
        ]
        for error, reason in cases:
            with self.subTest(error=error):
                self.assertEqual(
                    probe.classify(ENV["PROBE_URL"], Mock(side_effect=error)),
                    (False, reason),
                )

    def test_default_opener_does_not_follow_redirects(self):
        redirected = response(301)
        redirected.headers["Location"] = "https://other.example/healthz"
        with patch.object(HTTPSHandler, "https_open", return_value=redirected) as transport:
            run = ProbeRun(0)
            context = Mock(get_remaining_time_in_millis=lambda: 5_000 if run.writes else 20_000)
            counts = run.invoke(context, default_opener=True)
        self.assertEqual(counts["failures"], 1)
        self.assertEqual([point["Value"] for point in run.points], [0])
        self.assertEqual(run.logs.getvalue().splitlines(), ["Probe failed: http_301"])
        transport.assert_called_once()


class ProbeRun:
    def __init__(self, start, probe_seconds=0, write_seconds=0, failed_probes=(), failed_writes=()):
        self.now = start
        self.probe_seconds = probe_seconds
        self.write_seconds = write_seconds
        self.failed_probes = failed_probes
        self.failed_writes = failed_writes
        self.starts = []
        self.writes = []
        self.points = []
        self.logs = io.StringIO()

    def sleep(self, seconds):
        self.now += seconds

    def open(self, request, *, timeout):
        index = len(self.starts)
        self.starts.append(self.now)
        self.now += self.probe_seconds
        return response(503 if index in self.failed_probes else 200)

    def put_metric_data(self, **kwargs):
        index = len(self.writes)
        self.writes.append(kwargs)
        self.now += self.write_seconds
        if index in self.failed_writes:
            raise OSError("test write exception")
        self.points.extend(kwargs["MetricData"])

    def invoke(self, context=None, default_opener=False):
        with redirect_stdout(self.logs):
            return probe.handler(
                {}, context, opener=None if default_opener else self.open, cloudwatch=self,
                clock=lambda: self.now, sleep=self.sleep, environ=ENV,
            )


class SchedulingTests(unittest.TestCase):
    def assert_healthy_run(self, run, start):
        self.assertEqual(run.invoke(), {"probes": 72, "failures": 0, "skipped": 0, "write_errors": 0})
        self.assertEqual(len(run.writes), 72)
        first_slot = int(start // 10) * 10
        slots = list(range(first_slot, first_slot + 720, 10))
        self.assertEqual(probe.covered_slots(start), slots)
        for slot, sampled_at, call in zip(slots, run.starts, run.writes, strict=True):
            self.assertEqual(call["Namespace"], ENV["METRIC_NAMESPACE"])
            [point] = call["MetricData"]
            self.assertEqual(point["MetricName"], ENV["METRIC_NAME"])
            self.assertEqual(point["Dimensions"], [{"Name": "Host", "Value": ENV["METRIC_HOST"]}])
            self.assertEqual(point["StorageResolution"], 1)
            self.assertEqual(point["Value"], 1)
            timestamp = point["Timestamp"].timestamp()
            self.assertAlmostEqual(timestamp, sampled_at, delta=0.000001)
            self.assertLessEqual(slot, timestamp)
            self.assertLess(timestamp, slot + 10)
        self.assertLessEqual(run.starts[-1], start + 710)
        self.assertLessEqual(run.now, start + 717)
        self.assertEqual(run.logs.getvalue(), "")

    def test_fast_probes_cover_every_slot(self):
        for start in (0, 50, 59.9):
            with self.subTest(start=start):
                self.assert_healthy_run(ProbeRun(start), start)

    def test_late_start_returns_to_absolute_boundaries(self):
        run = ProbeRun(9.9, probe_seconds=5, write_seconds=2)
        self.assert_healthy_run(run, 9.9)
        for actual, expected in zip(run.starts[:4], (9.9, 16.9, 23.9, 30.9), strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(run.starts[4:], list(range(40, 720, 10)))

    def test_full_duration_calls_do_not_shift_aligned_probes(self):
        run = ProbeRun(0, probe_seconds=5, write_seconds=2)
        self.assert_healthy_run(run, 0)
        self.assertEqual(run.starts, list(range(0, 720, 10)))
        self.assertEqual(run.now, 717)

    def test_submicrosecond_start_does_not_round_into_next_slot(self):
        start = 9.9999999
        self.assert_healthy_run(ProbeRun(start), start)

    def test_adjacent_runs_cover_slots_with_overlap_and_delay(self):
        cases = [
            (0, 0, []), (0, 50, []), (59.9, 0, []), (0, 110, []), (0, 121, []),
            (50, 0, []), (0, 130, [720]), (0, 150, [720, 730, 740]),
        ]
        for first_delay, second_delay, missing in cases:
            with self.subTest(delays=(first_delay, second_delay)):
                buckets = defaultdict(list)
                for start in (first_delay, 600 + second_delay):
                    run = ProbeRun(start)
                    run.invoke()
                    for point in run.points:
                        slot = int(point["Timestamp"].timestamp() // 10) * 10
                        buckets[slot].append(point["Value"])
                window = range(min(buckets), max(buckets) + 10, 10)
                self.assertEqual([slot for slot in window if slot not in buckets], missing)
                if (first_delay, second_delay) == (50, 0):
                    self.assertEqual(
                        [slot for slot in window if len(buckets[slot]) == 2],
                        list(range(600, 770, 10)),
                    )

    def test_overrun_skips_expired_slot_without_writing_for_it(self):
        run = ProbeRun(0, failed_writes=(0,))
        original_write = run.put_metric_data

        def write(**kwargs):
            if not run.writes:
                run.sleep(20)
            original_write(**kwargs)

        run.put_metric_data = write
        self.assertEqual(run.invoke(), {"probes": 71, "failures": 0, "skipped": 1, "write_errors": 1})
        self.assertEqual(run.starts[:3], [0, 20, 30])

    def test_failed_write_is_dropped_and_later_probes_continue(self):
        run = ProbeRun(0, failed_writes=(0,))
        self.assertEqual(run.invoke(), {"probes": 72, "failures": 0, "skipped": 0, "write_errors": 1})
        self.assertEqual(len(run.writes), 72)
        self.assertEqual(len(run.points), 71)
        self.assertEqual(run.logs.getvalue().splitlines(), ["Probe metric write failed"])

    def test_stops_when_context_has_five_seconds_remaining(self):
        run = ProbeRun(0)
        context = Mock(get_remaining_time_in_millis=lambda: 5_000)
        self.assertEqual(run.invoke(context), {"probes": 0, "failures": 0, "skipped": 0, "write_errors": 0})
        self.assertEqual(run.writes, [])
        self.assertEqual(run.now, 0)

    def test_single_failure_does_not_fill_three_consecutive_slots(self):
        run = ProbeRun(0, failed_probes=(8,))
        self.assertEqual(run.invoke()["failures"], 1)
        values = [point["Value"] for point in run.points]
        self.assertEqual(values[7:10], [1, 0, 1])
        self.assertTrue(all(max(values[i:i + 3]) == 1 for i in range(len(values) - 2)))
        [log] = run.logs.getvalue().splitlines()
        self.assertEqual(log, "Probe failed: http_503")
        self.assertLessEqual(len(log.encode()) + 1, 200)


if __name__ == "__main__":
    unittest.main()
