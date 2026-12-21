"""Sample the public app health endpoint on 10-second UTC boundaries."""

import math
import os
import time
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

SLOT_SECONDS = 10


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def covered_slots(start: float, count: int = 72) -> list[float]:
    first = float(math.floor(start / SLOT_SECONDS) * SLOT_SECONDS)
    return [first + index * SLOT_SECONDS for index in range(count)]


def classify(url, opener, timeout=5) -> tuple[bool, str]:
    """Classify the response status without reading the body."""
    try:
        request = Request(url, headers={"User-Agent": "earsburning-probe"})
        try:
            with opener(request, timeout=timeout) as response:
                status = int(response.status)
        except HTTPError as response:
            status = int(response.code)
            response.close()
        if 200 <= status < 300:
            return True, "ok"
        return False, f"http_{status}"
    except TimeoutError:
        return False, "timeout"
    except URLError as exc:
        return False, "timeout" if isinstance(exc.reason, TimeoutError) else "error"
    except Exception:
        return False, "error"


def _cloudwatch_client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "cloudwatch",
        config=Config(connect_timeout=1, read_timeout=1, retries={"total_max_attempts": 1}),
    )


def handler(event, context, *, opener=None, cloudwatch=None, clock=time.time,
            sleep=time.sleep, environ=os.environ) -> dict:
    counts = {"probes": 0, "failures": 0, "skipped": 0, "write_errors": 0}
    try:
        slots = covered_slots(clock())
        url = environ["PROBE_URL"]
        namespace = environ["METRIC_NAMESPACE"]
        metric = environ["METRIC_NAME"]
        dimensions = [{"Name": "Host", "Value": environ["METRIC_HOST"]}]
        if opener is None:
            opener = build_opener(ProxyHandler({}), NoRedirect()).open
        if cloudwatch is None:
            cloudwatch = _cloudwatch_client()
        remaining = getattr(context, "get_remaining_time_in_millis", None)

        for slot in slots:
            if remaining is not None and remaining() < SLOT_SECONDS * 1000:
                break
            started = clock()
            while started < slot:
                sleep(slot - started)
                started = clock()
            if remaining is not None and remaining() < SLOT_SECONDS * 1000:
                break
            if started >= slot + SLOT_SECONDS:
                counts["skipped"] += 1
                continue

            success, reason = classify(url, opener)
            counts["probes"] += 1
            if not success:
                counts["failures"] += 1
                print(f"Probe failed: {reason}")

            try:
                # Truncate fractional seconds so rounding cannot move a late probe into the next slot.
                timestamp = datetime.fromtimestamp(math.floor(started), UTC).replace(
                    microsecond=int(started % 1 * 1_000_000),
                )
                cloudwatch.put_metric_data(
                    Namespace=namespace,
                    MetricData=[{
                        "MetricName": metric,
                        "Dimensions": dimensions,
                        "Timestamp": timestamp,
                        "Value": int(success),
                        "StorageResolution": 1,
                    }],
                )
            except Exception:
                counts["write_errors"] += 1
                print("Probe metric write failed")
    except Exception:
        print("Probe invocation stopped")
    return counts
