"""Check the live AWS evidence required to switch or retire the outage alarm."""

import argparse
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone

PROBE_REGION = "us-east-1"
RELAY_REGION = "eu-central-1"
PROBE_FUNCTION = "earsburning-prod-app-probe"
RELAY_FUNCTION = "earsburning-prod-alerts"
ALERT_TOPIC = "earsburning-prod-alerts-us-east-1"
PROBE_HOST = "app.earsburning.app"
PROBE_NAMESPACE = "earsburning/Probe"
PROBE_METRIC = "AppHealthz"
PROBE_PERIOD = 10
STAGES = {
    "switch": (60, "earsburning-prod-unreachable-shadow"),
    "retire": (30, "earsburning-prod-unreachable"),
}
ALARM_CONFIG = {
    "Namespace": PROBE_NAMESPACE,
    "MetricName": PROBE_METRIC,
    "Dimensions": [{"Name": "Host", "Value": PROBE_HOST}],
    "Statistic": "Maximum",
    "Period": PROBE_PERIOD,
    "EvaluationPeriods": 3,
    "DatapointsToAlarm": 3,
    "Threshold": 1,
    "ComparisonOperator": "LessThanThreshold",
    "TreatMissingData": "breaching",
}
ALARM_ACTION_FIELDS = ("AlarmActions", "OKActions")


def now():
    return datetime.now(timezone.utc)


def run_aws(args):
    result = subprocess.run(
        ["aws", *args, "--output", "json", "--no-cli-pager"],
        capture_output=True, text=True, encoding="utf-8", check=True, timeout=120,
    )
    return json.loads(result.stdout)


def check(name, evaluate, *args):
    try:
        reasons, evidence = evaluate(*args)
    except (OSError, subprocess.SubprocessError):
        reasons, evidence = ["aws_read_failed"], {}
    except (AttributeError, KeyError, TypeError, ValueError):
        reasons, evidence = ["invalid_aws_response"], {}
    return {"name": name, "passed": not reasons, "reasons": reasons, **evidence}


def alarm_configuration(alarm, since, before):
    if alarm is None:
        return ["alarm_unavailable"], {}
    updated_at = datetime.fromisoformat(alarm["AlarmConfigurationUpdatedTimestamp"])
    mismatches = [key for key, expected in ALARM_CONFIG.items() if alarm.get(key) != expected]
    # CloudWatch assigns unit "None" to probe datapoints published without a unit.
    if alarm.get("Unit") not in (None, "None"):
        mismatches.append("Unit")
    if before == "switch":
        mismatches.extend(
            key for key in (*ALARM_ACTION_FIELDS, "InsufficientDataActions")
            if alarm.get(key, []) != []
        )
    else:
        if alarm.get("ActionsEnabled") is not True:
            mismatches.append("ActionsEnabled")
        # CloudWatch returns the owning account in the alarm ARN. The existing
        # Terraform topic has a fixed name in that account and region.
        alarm_name = STAGES[before][1]
        arn = re.fullmatch(
            rf"arn:aws:cloudwatch:{PROBE_REGION}:([0-9]{{12}}):alarm:{alarm_name}",
            alarm.get("AlarmArn", ""),
        )
        if arn is None:
            mismatches.append("AlarmArn")
        else:
            expected_actions = [f"arn:aws:sns:{PROBE_REGION}:{arn[1]}:{ALERT_TOPIC}"]
            mismatches.extend(key for key in ALARM_ACTION_FIELDS if alarm.get(key) != expected_actions)
    reasons = []
    if mismatches:
        reasons.append("alarm_configuration_mismatch")
    if updated_at > since:
        reasons.append("alarm_configuration_too_recent")
    return reasons, {"updated_at": updated_at.isoformat(), "mismatches": mismatches}


def alarm_state(aws, alarm_name, alarm, since, checked_at):
    if alarm is None:
        return ["alarm_unavailable"], {}
    history = aws([
        "cloudwatch", "describe-alarm-history", "--region", PROBE_REGION,
        "--alarm-name", alarm_name, "--history-item-type", "StateUpdate",
        "--start-date", since.isoformat(), "--end-date", checked_at.isoformat(),
    ])
    alarm_events = sum(
        json.loads(item["HistoryData"])["newState"]["stateValue"] == "ALARM"
        for item in history["AlarmHistoryItems"]
    )
    is_ok = alarm["StateValue"] == "OK"
    reasons = []
    if not is_ok:
        reasons.append("alarm_not_ok")
    if alarm_events:
        reasons.append("alarm_in_history")
    return reasons, {"current_state_ok": is_ok, "alarm_history_count": alarm_events}


def metric_stats(aws, namespace, metric, dimension, period, start, end, *statistics):
    result = aws([
        "cloudwatch", "get-metric-statistics", "--region", PROBE_REGION,
        "--namespace", namespace, "--metric-name", metric, "--dimensions", dimension,
        "--period", str(period), "--start-time", start.isoformat(), "--end-time", end.isoformat(),
        "--statistics", *statistics,
    ])
    return result["Datapoints"]


def probe_coverage(aws, since, checked_at):
    if checked_at - since > timedelta(hours=3):
        return ["window_exceeds_high_resolution_retention"], {}

    # CloudWatch timestamps each bucket at its start. Exclude the open slot.
    start = since.replace(second=since.second // PROBE_PERIOD * PROBE_PERIOD, microsecond=0)
    end = checked_at.replace(second=checked_at.second // PROBE_PERIOD * PROBE_PERIOD, microsecond=0)
    slots = int((end - start).total_seconds()) // PROBE_PERIOD
    expected = {start + timedelta(seconds=PROBE_PERIOD * index) for index in range(slots)}
    points = metric_stats(
        aws, PROBE_NAMESPACE, PROBE_METRIC, f"Name=Host,Value={PROBE_HOST}",
        PROBE_PERIOD, start, end, "Maximum", "SampleCount",
    )
    observed = {}
    for point in points:
        timestamp = datetime.fromisoformat(point["Timestamp"])
        if timestamp in expected:
            observed[timestamp] = point

    missing = len(expected - observed.keys())
    failed = sum(point["Maximum"] != 1 for point in observed.values())
    duplicates = sum(point["SampleCount"] > 1 for point in observed.values())
    newest_age = (checked_at - max(observed)).total_seconds() if observed else None
    reasons = []
    if missing:
        reasons.append("missing_probe_buckets")
    if failed:
        reasons.append("failed_probe_buckets")
    if newest_age is None or newest_age > 30:
        reasons.append("stale_probe_buckets")
    return reasons, {
        "expected_buckets": slots,
        "missing_buckets": missing,
        "failed_buckets": failed,
        "duplicate_buckets": duplicates,
        "newest_bucket_age_seconds": newest_age,
    }


def probe_health(aws, since, checked_at):
    totals = {}
    for metric in ("Errors", "Throttles"):
        points = metric_stats(
            aws, "AWS/Lambda", metric, f"Name=FunctionName,Value={PROBE_FUNCTION}",
            60, since, checked_at, "Sum",
        )
        totals[metric.lower()] = sum(point["Sum"] for point in points)
    reasons = [f"lambda_{metric}" for metric, total in totals.items() if total != 0]
    return reasons, totals


def relay_hook(aws):
    # Filter in the CLI so the environment values never enter the Python process.
    status = aws([
        "lambda", "get-function-configuration", "--region", RELAY_REGION,
        "--function-name", RELAY_FUNCTION, "--query",
        "{environment_readable: Environment.Error == `null`, "
        "hook_empty: (Environment.Variables.ONCALL_HOOK_URL == `null` || "
        "Environment.Variables.ONCALL_HOOK_URL == '')}",
    ])
    if status["environment_readable"] is not True:
        return ["relay_environment_unavailable"], {}
    empty = status["hook_empty"] is True
    return ([] if empty else ["relay_hook_set"]), {"hook_empty": empty}


def main(argv=None, aws=run_aws, clock=now):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--before", required=True, choices=STAGES)
    parser.add_argument("--window", type=int, metavar="MIN")
    args = parser.parse_args(argv)
    minimum, alarm_name = STAGES[args.before]
    window = minimum if args.window is None else args.window
    if window < minimum:
        parser.error(f"--window must be at least {minimum} minutes before {args.before}")

    checked_at = clock().astimezone(timezone.utc)
    try:
        since = checked_at - timedelta(minutes=window)
    except OverflowError:
        parser.error("--window is outside the supported timestamp range")

    alarm = None
    configuration = None
    try:
        response = aws([
            "cloudwatch", "describe-alarms", "--region", PROBE_REGION, "--alarm-names", alarm_name,
        ])
        alarms = response["MetricAlarms"]
        alarm = alarms[0] if alarms else None
    except (OSError, subprocess.SubprocessError):
        configuration = {"name": "alarm_configuration", "passed": False, "reasons": ["aws_read_failed"]}
    except (KeyError, TypeError, ValueError):
        configuration = {"name": "alarm_configuration", "passed": False, "reasons": ["invalid_aws_response"]}

    checks = [
        configuration or check("alarm_configuration", alarm_configuration, alarm, since, args.before),
        check("alarm_state_and_history", alarm_state, aws, alarm_name, alarm, since, checked_at),
        check("metric_coverage", probe_coverage, aws, since, checked_at),
        check("probe_health", probe_health, aws, since, checked_at),
        check("relay_hook", relay_hook, aws),
    ]
    ready = all(result["passed"] for result in checks)
    print(json.dumps({
        "ready": ready,
        "before": args.before,
        "alarm": alarm_name,
        "checked_at": checked_at.isoformat(),
        "window_minutes": window,
        "checks": checks,
    }, indent=2))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
