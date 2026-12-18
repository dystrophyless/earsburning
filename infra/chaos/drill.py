"""Controlled production failure drills for earsburning (#207).

    python infra/chaos/drill.py task-kill [--execute --confirm earsburning-prod]
    python infra/chaos/drill.py upstream-503 [--execute --confirm earsburning-prod]

Dry-run is the default and prints the plan without calling AWS. Execution
requires --confirm earsburning-prod, a healthy service at start, and always
attempts to revert in a finally block. Uses the AWS CLI through subprocess.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

CONFIRM = "earsburning-prod"
CLUSTER = "earsburning-pilot"
SERVICE = "earsburning-app"
TARGET_GROUP = "earsburning-app"
REGION = "eu-central-1"
FAULT_ENV = {"name": "EB_FAULT_UPSTREAM", "value": "503"}
RESULTS = Path(__file__).resolve().parent / "results"
# Keys that `register-task-definition` rejects when copied from describe output.
READ_ONLY = ("taskDefinitionArn", "revision", "status", "requiresAttributes", "compatibilities",
             "registeredAt", "registeredBy", "deregisteredAt")


class DrillError(Exception):
    pass


def now():
    return datetime.now(timezone.utc)


def stamp(moment=None):
    return (moment or now()).isoformat(timespec="seconds")


def run_aws(args):
    """Run the AWS CLI and return parsed JSON (or None for empty output)."""
    done = subprocess.run(["aws", *args, "--region", REGION, "--output", "json"],
                          capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise DrillError(f"aws {' '.join(args[:2])} failed: {done.stderr.strip()[:300]}")
    return json.loads(done.stdout) if done.stdout.strip() else None


class Drill:
    def __init__(self, aws=run_aws, sleep=time.sleep, clock=now, timeout=600, interval=10):
        self.aws, self.sleep, self.clock = aws, sleep, clock
        self.timeout, self.interval = timeout, interval

    # --- AWS reads -------------------------------------------------------
    def service(self):
        data = self.aws(["ecs", "describe-services", "--cluster", CLUSTER, "--services", SERVICE])
        services = data.get("services") or []
        if not services:
            raise DrillError(f"service {SERVICE} not found in {CLUSTER}")
        return services[0]

    def target_healthy(self, service):
        arn = service["loadBalancers"][0]["targetGroupArn"]
        data = self.aws(["elbv2", "describe-target-health", "--target-group-arn", arn])
        states = [d["TargetHealth"]["State"] for d in data.get("TargetHealthDescriptions", [])]
        return bool(states) and all(s == "healthy" for s in states)

    def is_healthy(self):
        svc = self.service()
        deployments = svc.get("deployments", [])
        return (svc.get("status") == "ACTIVE" and svc["runningCount"] >= svc["desiredCount"] > 0
                and len(deployments) == 1 and self.target_healthy(svc))

    def require_healthy(self):
        if not self.is_healthy():
            raise DrillError("refusing to start: service is not healthy at the start of the drill")

    def wait(self, check, what):
        deadline = self.clock().timestamp() + self.timeout
        while True:
            if check():
                return stamp(self.clock())
            if self.clock().timestamp() > deadline:
                raise DrillError(f"timed out waiting for {what}")
            self.sleep(self.interval)

    def alarm_history(self, alarm, since):
        data = self.aws(["cloudwatch", "describe-alarm-history", "--alarm-name", alarm,
                         "--history-item-type", "StateUpdate", "--start-date", since,
                         "--end-date", stamp(self.clock() + timedelta(minutes=1))])
        events = []
        for item in data.get("AlarmHistoryItems", []):
            summary = item.get("HistorySummary", "")
            state = "ALARM" if "to ALARM" in summary else "OK" if "to OK" in summary else None
            if state:
                events.append((item["Timestamp"], state, summary))
        return sorted(events)

    def alert_times(self, alarm, since):
        """Return the first ALARM and the first OK after it, with the history summary."""
        alarm_at = ok_at = ref = None
        for when, state, summary in self.alarm_history(alarm, since):
            if state == "ALARM" and not alarm_at:
                alarm_at, ref = when, summary
            elif state == "OK" and alarm_at and not ok_at:
                ok_at = when
        return alarm_at, ok_at, ref

    def wait_alarm_ok(self, alarm, since, expect_alarm):
        """Wait until the alarm history shows ALARM then OK (or just settle when not expected)."""
        times = {}

        def done():
            times["v"] = self.alert_times(alarm, since)
            return bool(times["v"][1]) if expect_alarm else True
        try:
            self.wait(done, f"alarm {alarm} to return to OK")
        except DrillError:
            pass  # keep whatever history exists; the operator records the rest by hand
        return times.get("v", (None, None, None))

    # --- drills ----------------------------------------------------------
    def plan(self, name):
        if name == "task-kill":
            return [f"Check {SERVICE} in {CLUSTER} is healthy (running == desired, one deployment, ALB target healthy).",
                    "Pick one RUNNING task and call `aws ecs stop-task` on it.",
                    "Poll until running count is back to desired and the ALB target is healthy.",
                    "Read the earsburning-prod-down alarm history for ALARM and OK times.",
                    "Write the JSON result and print a markdown row. Nothing to revert; ECS replaces the task."]
        return [f"Check {SERVICE} is healthy.",
                f"Register a new revision of the task definition with {FAULT_ENV['name']}={FAULT_ENV['value']} on container `app`.",
                "Point the service at it (rolling deployment) and wait until it is stable and healthy.",
                "Hold the fault for the observation window, then read earsburning-prod-5xx history (an alarm is optional: collection must degrade gracefully).",
                "Revert: point the service back at the original task definition, wait healthy, deregister the temporary revision.",
                "Write the JSON result and print a markdown row."]

    def task_kill(self):
        self.require_healthy()
        started = stamp(self.clock())
        arns = self.aws(["ecs", "list-tasks", "--cluster", CLUSTER, "--service-name", SERVICE,
                         "--desired-status", "RUNNING"]).get("taskArns", [])
        if not arns:
            raise DrillError("no RUNNING task found")
        injected = stamp(self.clock())
        self.aws(["ecs", "stop-task", "--cluster", CLUSTER, "--task", arns[0],
                  "--reason", "earsburning chaos drill #207"])
        recovered = self.wait(self.is_healthy_after_stop(), "service to return to healthy")
        alarm_at, ok_at, ref = self.wait_alarm_ok("earsburning-prod-down", started, True)
        return dict(drill="task-kill", task=arns[0].rsplit("/", 1)[-1], start=started, injected=injected,
                    alert_alarm=alarm_at, alert_ok=ok_at, recovered=recovered, alert_ref=ref,
                    alarm="earsburning-prod-down")

    def is_healthy_after_stop(self):
        state = {"down": False, "polls": 0}

        def check():
            state["polls"] += 1
            ok = self.is_healthy()
            if not ok:
                state["down"] = True
            # The stopped task may still look healthy for a poll or two.
            return ok and (state["down"] or state["polls"] >= 3)
        return check

    def upstream_503(self, hold=300):
        self.require_healthy()
        started = stamp(self.clock())
        svc = self.service()
        original = svc["taskDefinition"]
        print(f"Original task definition (revert target): {original}", file=sys.stderr)
        temp = None
        injected = recovered = None
        reverted = False
        try:
            body = self.aws(["ecs", "describe-task-definition", "--task-definition", original])["taskDefinition"]
            for key in READ_ONLY:
                body.pop(key, None)
            for container in body["containerDefinitions"]:
                if container["name"] == "app":
                    container["environment"] = [e for e in container.get("environment", [])
                                                if e["name"] != FAULT_ENV["name"]] + [FAULT_ENV]
            temp = self.aws(["ecs", "register-task-definition", "--cli-input-json", json.dumps(body)])[
                "taskDefinition"]["taskDefinitionArn"]
            injected = stamp(self.clock())
            self.aws(["ecs", "update-service", "--cluster", CLUSTER, "--service", SERVICE,
                      "--task-definition", temp])
            self.wait(self.is_healthy, "fault revision to become healthy")
            self.sleep(hold)
        finally:
            if temp:
                try:
                    self.aws(["ecs", "update-service", "--cluster", CLUSTER, "--service", SERVICE,
                              "--task-definition", original])
                    reverted = True
                except DrillError as error:
                    print(f"REVERT FAILED, run manually: aws ecs update-service --cluster {CLUSTER} "
                          f"--service {SERVICE} --task-definition {original} ({error})", file=sys.stderr)
        self.wait(self.is_healthy, "service to be healthy on the original revision")
        recovered = stamp(self.clock())
        try:
            self.aws(["ecs", "deregister-task-definition", "--task-definition", temp])
        except DrillError:
            pass
        alarm_at, ok_at, ref = self.wait_alarm_ok("earsburning-prod-5xx", started, False)
        return dict(drill="upstream-503", start=started, injected=injected, alert_alarm=alarm_at,
                    alert_ok=ok_at, recovered=recovered, alert_ref=ref, alarm="earsburning-prod-5xx",
                    reverted=reverted, original_task_definition=original, fault_task_definition=temp)


def markdown_row(result):
    cells = [result["drill"], result["start"], result.get("injected") or "-", result.get("alert_alarm") or "none",
             result.get("recovered") or "-", result.get("alert_ref") or "none"]
    return "| " + " | ".join(str(c) for c in cells) + " |"


def main(argv=None, drill=None, out=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", choices=("task-kill", "upstream-503"))
    parser.add_argument("--execute", action="store_true", help="run against production (default is dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan only (default)")
    parser.add_argument("--confirm", default="", help=f"must be {CONFIRM} with --execute")
    parser.add_argument("--hold", type=int, default=300, help="seconds to hold the upstream fault")
    args = parser.parse_args(argv)
    drill = drill or Drill()
    if args.dry_run or not args.execute:
        print(f"DRY RUN: {args.name} (no AWS calls). Re-run with --execute --confirm {CONFIRM}.")
        for number, step in enumerate(drill.plan(args.name), 1):
            print(f"{number}. {step}")
        return 0
    if args.confirm != CONFIRM:
        print(f"Refusing: --execute requires --confirm {CONFIRM}", file=sys.stderr)
        return 2
    try:
        result = drill.task_kill() if args.name == "task-kill" else drill.upstream_503(args.hold)
    except DrillError as error:
        print(f"Drill aborted: {error}", file=sys.stderr)
        return 1
    folder = Path(out) if out else RESULTS
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{args.name}-{result['start'].replace(':', '')}.json"
    path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(f"Result written to {path}")
    print("| Drill | Start | Injected | Alert (ALARM) | Recovered | Alert ref |")
    print("| --- | --- | --- | --- | --- | --- |")
    print(markdown_row(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
