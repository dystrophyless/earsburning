"""Run the earsburning production drills in order and save the operator checklist."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

if __package__:
    from . import drill
else:
    import drill


CHECKLIST = """# Production drill checklist

## Before

- [ ] Apply the probe Terraform off-peak and before the drill. A false ALARM followed by OK may arrive while the new health check has no data.
- [ ] Announce the planned outage window to the team and run off-peak. Expect about 1–3 minutes of full outage at `app_min_capacity=1`, plus degraded collection for all users while the upstream fault is held on the `app` and `worker` containers.
- [ ] Confirm the drill-account password once in the browser. Never retry failed sign-ins. Repeated failures can lock the account.

## Abort and recovery

- [ ] Task-kill. Run `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --force-new-deployment`.
- [ ] Upstream-503. Run `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --task-definition <original ARN from the result JSON>`, then `aws ecs describe-services --cluster earsburning-pilot --services earsburning-app`. Confirm that `taskDefinition` equals the original ARN and there is a single deployment.
- [ ] If the drill printed `RESTORE NOT CONFIRMED` (`restored=false` in the result), run the printed command and confirm the original revision as above. Only then run `aws ecs deregister-task-definition --task-definition <fault_task_definition from the result>`.
- [ ] Locked drill account (429). Wait for the lock to expire, check the password, then rerun once. Do not retry in a loop.

## Artifacts

Save each file alongside `CHECKLIST.md` in the run directory.

- [ ] `telegram-alarm.png` and `telegram-ok.png` with receipt times. Record the ALARM receipt time in the task-kill result's `telegram_alarm_received` and compare it with the injection time to verify the two-minute objective. The receipt can trail the ALARM time by up to about 20 seconds while the relay waits for the on-call reply.
- [ ] `oncall-reply.txt` with the AI On-Call reply and its receipt time. Record the time in the task-kill result's `oncall_reply_received`.
- [ ] `dashboard-red.png` and `dashboard-use.png` from the `earsburning-prod` dashboard for the drill window. Capture rate, errors and duration for RED and utilization, saturation and errors for USE.
- [ ] `xray-trace.png` and `xray-trace-id.txt` for one end-to-end app request. Find the trace with `aws xray get-trace-summaries --start-time <start> --end-time <end> --filter-expression 'service("earsburning-app")' --region eu-central-1`.
- [ ] `app-log-excerpt.json` from `/earsburning/app`. Run the Logs Insights query `fields @timestamp, eb_event, source, reason | filter eb_event = "source_failed"` for the drill window. Exclude `@message` and personal data.
- [ ] `ssllabs-app.png` from https://www.ssllabs.com/ssltest/analyze.html?d=app.earsburning.app&hideResults=on
- [ ] `ssllabs-api.png` from https://www.ssllabs.com/ssltest/analyze.html?d=api.earsburning.app&hideResults=on
- [ ] `ssllabs-dev.png` from https://www.ssllabs.com/ssltest/analyze.html?d=dev.earsburning.app&hideResults=on
- [ ] `ssllabs-obs.png` from https://www.ssllabs.com/ssltest/analyze.html?d=obs.earsburning.app&hideResults=on
"""


def _preflight(aws, environ):
    identity = aws(["sts", "get-caller-identity"]) or {}
    account = identity.get("Account")
    if not account:
        print("Refusing: AWS caller identity has no account ID.", file=sys.stderr)
        return 2
    print(account)

    missing = [name for name in ("EB_DRILL_EMAIL", "EB_DRILL_PASSWORD") if not environ.get(name)]
    if missing:
        print(f"Refusing: set {', '.join(missing)}.", file=sys.stderr)
        return 2

    alarms = aws([
        "cloudwatch", "describe-alarms", "--alarm-names", drill.PROBE_ALARM,
        "--region", drill.PROBE_REGION,
    ]) or {}
    if not alarms.get("MetricAlarms"):
        print(f"Refusing: {drill.PROBE_ALARM} is missing in {drill.PROBE_REGION}; apply Terraform first.",
              file=sys.stderr)
        return 2
    return 0


def main(argv=None, aws=None, environ=None, drill_main=None, results=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="run against production (default is dry run)")
    parser.add_argument("--confirm", help=f"must be {drill.CONFIRM} with --execute")
    parser.add_argument("--hold", type=int, default=300, help="seconds to hold the upstream fault (default: 300)")
    args = parser.parse_args(argv)
    if drill_main is None:
        drill_main = drill.main

    if not args.execute:
        print(CHECKLIST)
        drill_main(["task-kill"])
        drill_main(["upstream-503"])
        return 0
    if args.confirm != drill.CONFIRM:
        print(f"Refusing: --execute requires --confirm {drill.CONFIRM}", file=sys.stderr)
        return 2

    try:
        code = _preflight(aws if aws is not None else drill.run_aws,
                          environ if environ is not None else os.environ)
    except (drill.DrillError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        print(f"Refusing: AWS preflight failed ({type(error).__name__}).", file=sys.stderr)
        return 2
    if code:
        return code

    run_dir = (Path(results) if results is not None else drill.RESULTS) / drill.now().strftime("%Y%m%dT%H%M%S.%fZ")
    run_dir.mkdir(parents=True)
    execute = ["--execute", "--confirm", drill.CONFIRM]
    try:
        code = drill_main(["task-kill", *execute], out=run_dir)
        if code:
            return code
        return drill_main(["upstream-503", *execute, "--hold", str(args.hold)], out=run_dir)
    finally:
        checklist = run_dir / "CHECKLIST.md"
        checklist.write_text(CHECKLIST, encoding="utf-8")
        print(f"Checklist written to {checklist}")


if __name__ == "__main__":
    sys.exit(main())
