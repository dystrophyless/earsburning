"""Controlled production failure drills for earsburning (#207).

    python infra/chaos/drill.py task-kill [--execute --confirm earsburning-prod]
    python infra/chaos/drill.py upstream-503 [--execute --confirm earsburning-prod]
    python infra/chaos/drill.py full-outage [--hold 180] [--execute --confirm earsburning-prod]

Dry-run is the default and prints the plan without calling AWS. Execution
requires --confirm earsburning-prod, a healthy service at start, and always
attempts to revert in a finally block. Uses the AWS CLI through subprocess.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from . import app_check
else:
    import app_check

CONFIRM = "earsburning-prod"
CLUSTER = "earsburning-pilot"
SERVICE = "earsburning-app"
TARGET_GROUP = "earsburning-app"
REGION = "eu-central-1"
PROBE_ALARM = "earsburning-prod-unreachable"
PROBE_REGION = "us-east-1"
DOWN_ALARM = "earsburning-prod-down"
ALARM_OBJECTIVE = 120
OUTAGE_MIN_HOLD = 180
OUTAGE_ZERO_TIMEOUT = 300
OUTAGE_POLL_INTERVAL = 10
SCALABLE_TARGET = ("--service-namespace", "ecs", "--resource-id", f"service/{CLUSTER}/{SERVICE}",
                   "--scalable-dimension", "ecs:service:DesiredCount")
SUSPEND_SCALING = dict(DynamicScalingInSuspended=True, DynamicScalingOutSuspended=True,
                       ScheduledScalingSuspended=True)
OBJECTIVE_NOTE = ("objective_met covers alarm time only; the two-minute objective is proven only "
                  "after telegram_alarm_received is recorded.")
FAULT_ENV = {"name": "EB_FAULT_UPSTREAM", "value": "503"}
FAULT_CONTAINERS = ("app", "worker")
GUARDED_SOURCES = ("stackexchange", "lemmy")
UNGUARDED_SOURCES = ("hn",)
VALID_STATES = ("ready", "empty", "stale", "unavailable")
LOG_DELAY = 120
LOG_EXCERPT_LIMIT = 20
SCOPE_NOTE = "Hacker News does not honour EB_FAULT_UPSTREAM; this run proves partial-upstream degradation only."
APP_CHECKS = ("login", "refresh_200", "feed_state_valid", "log_source_failed")
RESULTS = Path(__file__).resolve().parent / "results"
# Keys that `register-task-definition` rejects when copied from describe output.
READ_ONLY = ("taskDefinitionArn", "revision", "status", "requiresAttributes", "compatibilities",
             "registeredAt", "registeredBy", "deregisteredAt")


class DrillError(Exception):
    pass


class WaitTimeout(DrillError):
    pass


class DrillRefused(DrillError):
    pass


def now():
    return datetime.now(timezone.utc)


def stamp(moment=None):
    return (moment or now()).isoformat(timespec="seconds")


def run_aws(args):
    """Run the AWS CLI and return parsed JSON (or None for empty output)."""
    region = [] if "--region" in args else ["--region", REGION]
    done = subprocess.run(["aws", *args, *region, "--output", "json"],
                          capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise DrillError(f"aws {' '.join(args[:2])} failed: {done.stderr.strip()[:300]}")
    return json.loads(done.stdout) if done.stdout.strip() else None


def alarm_result(alarm_at, ok_at, injected):
    elapsed = (datetime.fromisoformat(alarm_at) - injected).total_seconds() if alarm_at else None
    return dict(alarm=alarm_at, ok=ok_at, seconds_to_alarm=elapsed)


def check_result(name, passed=False, detail="not run"):
    return dict(name=name, passed=passed, detail=detail)


def ms(moment):
    return int(moment.timestamp() * 1000)


def desired_count_command(count):
    return ["ecs", "update-service", "--cluster", CLUSTER, "--service", SERVICE, "--desired-count", str(count)]


def scaling_command(minimum, maximum, suspended):
    state = ",".join(f"{field}={str(value).lower()}" for field, value in suspended.items())
    return ["application-autoscaling", "register-scalable-target", *SCALABLE_TARGET,
            "--min-capacity", str(minimum), "--max-capacity", str(maximum), "--suspended-state", state]


class Drill:
    def __init__(self, aws=run_aws, sleep=time.sleep, clock=now, timeout=600, interval=10, app=None):
        self.aws, self.sleep, self.clock = aws, sleep, clock
        self.timeout, self.interval = timeout, interval
        self.app = app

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

    def is_healthy(self, svc=None):
        if svc is None:
            svc = self.service()
        deployments = svc.get("deployments", [])
        return (svc.get("status") == "ACTIVE" and svc["runningCount"] >= svc["desiredCount"] > 0
                and len(deployments) == 1 and self.target_healthy(svc))

    def serving(self, expected_arn):
        svc = self.service()
        actual = svc.get("taskDefinition")
        deployments = svc.get("deployments", [])
        # Verify the ARN and service health from the same snapshot.
        ok = (actual == expected_arn and len(deployments) == 1
              and deployments[0].get("taskDefinition", expected_arn) == expected_arn
              and svc.get("status") == "ACTIVE" and svc["runningCount"] >= svc["desiredCount"] > 0
              and self.target_healthy(svc))
        return ok, actual

    def wait_serving(self, expected_arn, what):
        deadline = self.clock() + timedelta(seconds=self.timeout)
        while True:
            ok, actual = self.serving(expected_arn)
            remaining = (deadline - self.clock()).total_seconds()
            if ok or remaining <= 0:
                return ok, actual
            self.sleep(min(self.interval, remaining))

    def require_healthy(self):
        if not self.is_healthy():
            raise DrillError("refusing to start: service is not healthy at the start of the drill")

    def wait(self, check, what):
        deadline = self.clock().timestamp() + self.timeout
        while True:
            if check():
                return stamp(self.clock())
            if self.clock().timestamp() > deadline:
                raise WaitTimeout(f"timed out waiting for {what}")
            self.sleep(self.interval)

    def alarm_history(self, alarm, since, region=None):
        args = ["cloudwatch", "describe-alarm-history", "--alarm-name", alarm,
                "--history-item-type", "StateUpdate", "--start-date", since,
                "--end-date", stamp(self.clock() + timedelta(minutes=1))]
        if region:
            args.extend(["--region", region])
        data = self.aws(args)
        events = []
        for item in data.get("AlarmHistoryItems", []):
            summary = item.get("HistorySummary", "")
            state = "ALARM" if "to ALARM" in summary else "OK" if "to OK" in summary else None
            if state:
                events.append((item["Timestamp"], state, summary))
        return sorted(events)

    def alert_times(self, alarm, since, region=None):
        """Return the first ALARM and the first OK after it, with the history summary."""
        alarm_at = ok_at = ref = None
        for when, state, summary in self.alarm_history(alarm, since, region):
            if state == "ALARM" and not alarm_at:
                alarm_at, ref = when, summary
            elif state == "OK" and alarm_at and not ok_at:
                ok_at = when
        return alarm_at, ok_at, ref

    def wait_alarm_ok(self, alarm, since, expect_alarm, region=None):
        """Wait until the alarm history shows ALARM then OK (or just settle when not expected)."""
        times = {}

        def done():
            times["v"] = self.alert_times(alarm, since, region)
            return bool(times["v"][1]) if expect_alarm else True
        try:
            self.wait(done, f"alarm {alarm} to return to OK")
        except DrillError:
            pass  # keep whatever history exists; the operator records the rest by hand
        return times.get("v", (None, None, None))

    # --- drills ----------------------------------------------------------
    def plan(self, name):
        if name == "full-outage":
            return [f"Check {SERVICE} is healthy and {PROBE_ALARM} in {PROBE_REGION} reads earsburning/Probe.",
                    "Snapshot desired count, scaling configuration and RUNNING tasks.",
                    "Suspend scaling, record the scale-down to zero, and stop every snapshotted task.",
                    f"Wait for zero running and pending tasks, then verify the outage for at least {OUTAGE_MIN_HOLD} seconds.",
                    "Read probe alarm history during the hold; independently restore and verify desired count and scaling.",
                    f"Write the result and record the Telegram receipt separately. {OBJECTIVE_NOTE}"]
        if name == "task-kill":
            return [f"Check {SERVICE} in {CLUSTER} is healthy (running == desired, one deployment, ALB target healthy).",
                    "Pick one RUNNING task and call `aws ecs stop-task` on it.",
                    "Poll until running count is back to desired and the ALB target is healthy.",
                    f"Wait for ALARM and OK on {PROBE_ALARM} in {PROBE_REGION}, then read {DOWN_ALARM} once.",
                    f"Measure the probe ALARM against the {ALARM_OBJECTIVE}-second objective. {OBJECTIVE_NOTE}",
                    "Write the JSON result and print a markdown row. Nothing to revert; ECS replaces the task."]
        return [f"Check {SERVICE} is healthy. Refuse if any original container already sets EB_FAULT_UPSTREAM.",
                "Register a fault revision with EB_FAULT_UPSTREAM=503 on `app` and `worker` (when present).",
                "Deploy the fault revision. Confirm it is healthy and serving before the app checks.",
                "Sign in once with the drill account, trigger a refresh and check for HTTP 200.",
                "Poll the feed for HTTP 200 and a valid state (ready, empty, stale or unavailable).",
                "Finish the hold and confirm the fault revision is still serving.",
                f"Check source_failed logs for stackexchange and lemmy from refresh to hold end plus {LOG_DELAY} seconds.",
                "Revert and confirm the original revision is serving before reporting recovery and deregistering the fault revision.",
                SCOPE_NOTE,
                "Write the JSON result and print a markdown row."]

    def scaling_snapshot(self):
        data = self.aws(["application-autoscaling", "describe-scalable-targets", "--resource-ids",
                         f"service/{CLUSTER}/{SERVICE}", "--service-namespace", "ecs",
                         "--scalable-dimension", "ecs:service:DesiredCount"])
        targets = data.get("ScalableTargets", [])
        if len(targets) != 1:
            raise DrillError("expected one scalable target for the app service")
        target, = targets
        suspended = target["SuspendedState"]
        if set(suspended) != set(SUSPEND_SCALING) or any(type(value) is not bool for value in suspended.values()):
            raise DrillError("scaling suspension state is incomplete or invalid")
        return target["MinCapacity"], target["MaxCapacity"], suspended.copy()

    def full_outage_snapshot(self):
        service = self.service()
        if not self.is_healthy(service):
            raise DrillError("service is not healthy at the start of the drill")
        data = self.aws(["cloudwatch", "describe-alarms", "--alarm-names", PROBE_ALARM, "--region", PROBE_REGION])
        alarms = data.get("MetricAlarms", [])
        if len(alarms) != 1 or alarms[0].get("Namespace") != "earsburning/Probe":
            raise DrillError(f"{PROBE_ALARM} must read earsburning/Probe before this drill")
        desired = service["desiredCount"]
        scaling = self.scaling_snapshot()
        tasks = self.aws(["ecs", "list-tasks", "--cluster", CLUSTER, "--service-name", SERVICE,
                          "--desired-status", "RUNNING"]).get("taskArns", [])
        if desired <= 0 or not tasks:
            raise DrillError("no RUNNING tasks or positive desired count to snapshot")
        return desired, scaling, list(tasks)

    def no_app_tasks(self):
        service = self.service()
        return service["runningCount"] == 0 and service["pendingCount"] == 0

    def wait_for_zero_tasks(self):
        deadline = self.clock() + timedelta(seconds=OUTAGE_ZERO_TIMEOUT)
        while True:
            zero = self.no_app_tasks()
            checked_at = self.clock()
            if zero and checked_at <= deadline:
                return checked_at
            remaining = (deadline - checked_at).total_seconds()
            if remaining <= 0:
                raise WaitTimeout("timed out waiting for zero running and pending app tasks")
            self.sleep(min(OUTAGE_POLL_INTERVAL, remaining))

    def hold_full_outage(self, zero_at, hold, result):
        deadline = zero_at + timedelta(seconds=hold)
        checked_at = zero_at
        while checked_at < deadline:
            alarm_at, ok_at, _ = self.alert_times(PROBE_ALARM, result["injected"], PROBE_REGION)
            result["alert_alarm"] = alarm_at or result["alert_alarm"]
            result["alert_ok"] = ok_at or result["alert_ok"]
            next_poll = min(deadline, checked_at + timedelta(seconds=OUTAGE_POLL_INTERVAL))
            remaining = (next_poll - self.clock()).total_seconds()
            if remaining > 0:
                self.sleep(remaining)
            if not self.no_app_tasks():
                raise DrillError("running or pending app tasks reappeared during the outage hold")
            checked_at = self.clock()
        return checked_at

    def restore_full_outage(self, desired, scaling, commands, errors):
        for label, command in commands:
            try:
                self.aws(command)
            except BaseException as error:
                errors.append(f"{label} restore: {type(error).__name__}: {error}")
        try:
            actual = self.service()["desiredCount"]
            if actual != desired:
                errors.append(f"desired count read-back: expected {desired}, found {actual}")
        except BaseException as error:
            errors.append(f"desired count read-back: {type(error).__name__}: {error}")
        try:
            if self.scaling_snapshot() != scaling:
                errors.append("scaling read-back does not match the snapshot")
        except BaseException as error:
            errors.append(f"scaling read-back: {type(error).__name__}: {error}")
        try:
            healthy_at = self.wait(self.is_healthy, "the restored service to be healthy")
        except BaseException as error:
            errors.append(f"health verification: {type(error).__name__}: {error}")
            return None
        return healthy_at if not errors else None

    def full_outage(self, hold=OUTAGE_MIN_HOLD):
        if hold < OUTAGE_MIN_HOLD:
            raise DrillRefused(f"--hold must be at least {OUTAGE_MIN_HOLD} seconds for full-outage")
        started = stamp(self.clock())
        try:
            desired, scaling, tasks = self.full_outage_snapshot()
        except (DrillError, OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
            raise DrillRefused(str(error)) from error

        commands = (("desired count", desired_count_command(desired)), ("scaling", scaling_command(*scaling)))
        scale_down = desired_count_command(0)
        result = dict(drill="full-outage", start=started, tasks_snapshot=tasks, tasks_stopped=[], injected=None,
                      zero_running_at=None, hold_seconds=hold, hold_end=None, outage_complete=False,
                      alarm=PROBE_ALARM, alert_alarm=None, alert_ok=None, restore_errors=[],
                      telegram_alarm_received=None, objective_note=OBJECTIVE_NOTE)
        injected = None
        try:
            self.aws(scaling_command(scaling[0], scaling[1], SUSPEND_SCALING))
            injected = self.clock()
            self.aws(scale_down)
            result["injected"] = injected.isoformat()
            for task in tasks:
                status = "stopped"
                try:
                    stopped = self.aws(["ecs", "stop-task", "--cluster", CLUSTER, "--task", task,
                                        "--reason", "earsburning full-outage drill #310"])
                    if (stopped or {}).get("task", {}).get("lastStatus") == "STOPPED":
                        status = "already stopped"
                except DrillError as error:
                    if "already stopped" not in str(error).lower():
                        raise
                    status = "already stopped"
                result["tasks_stopped"].append(dict(task=task, status=status))
            zero_at = self.wait_for_zero_tasks()
            result["zero_running_at"] = zero_at.isoformat()
            result["hold_end"] = self.hold_full_outage(zero_at, hold, result).isoformat()
            result["outage_complete"] = True
        except BaseException as error:
            print(f"Drill aborted: {type(error).__name__}: {error}", file=sys.stderr)
        finally:
            recovered = self.restore_full_outage(desired, scaling, commands, result["restore_errors"])

        result["injected"] = injected.isoformat() if injected else None
        result["recovered"] = recovered
        result["restored"] = recovered is not None
        if not result["outage_complete"] or not result["restored"]:
            for error in result["restore_errors"]:
                print(error, file=sys.stderr)
            print("Manual restore commands (snapshot values):", file=sys.stderr)
            for _, command in commands:
                print(" ".join(["aws", *command, "--region", REGION]), file=sys.stderr)
        else:
            try:
                alarm_at, ok_at, _ = self.wait_alarm_ok(PROBE_ALARM, result["injected"], True, PROBE_REGION)
                result["alert_alarm"] = alarm_at or result["alert_alarm"]
                result["alert_ok"] = ok_at or result["alert_ok"]
            except (OSError, subprocess.SubprocessError, ValueError) as error:
                print(f"Could not confirm post-restore alarm history: {error}", file=sys.stderr)
        seconds = alarm_result(result["alert_alarm"], result["alert_ok"], injected)["seconds_to_alarm"]
        result["seconds_to_alarm"] = seconds
        result["objective_met"] = result["outage_complete"] and seconds is not None and 0 <= seconds <= ALARM_OBJECTIVE
        return result

    def task_kill(self):
        self.require_healthy()
        started = stamp(self.clock())
        arns = self.aws(["ecs", "list-tasks", "--cluster", CLUSTER, "--service-name", SERVICE,
                         "--desired-status", "RUNNING"]).get("taskArns", [])
        if not arns:
            raise DrillError("no RUNNING task found")
        injected = self.clock()
        self.aws(["ecs", "stop-task", "--cluster", CLUSTER, "--task", arns[0],
                  "--reason", "earsburning chaos drill #207"])
        recovered = self.wait(self.is_healthy_after_stop(), "service to return to healthy")
        alarm_at, ok_at, ref = self.wait_alarm_ok(PROBE_ALARM, injected.isoformat(), True, PROBE_REGION)
        down_at, down_ok, _ = self.alert_times(DOWN_ALARM, injected.isoformat())
        probe = alarm_result(alarm_at, ok_at, injected)
        seconds = probe["seconds_to_alarm"]
        return dict(drill="task-kill", task=arns[0].rsplit("/", 1)[-1], start=started, injected=injected.isoformat(),
                    alert_alarm=alarm_at, alert_ok=ok_at, recovered=recovered, alert_ref=ref,
                    alarm=PROBE_ALARM, alarms={PROBE_ALARM: probe, DOWN_ALARM: alarm_result(down_at, down_ok, injected)},
                    objective_met=seconds is not None and 0 <= seconds <= ALARM_OBJECTIVE,
                    telegram_alarm_received=None, oncall_reply_received=None, objective_note=OBJECTIVE_NOTE)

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
        reverted = False
        app_checks = APP_CHECKS if self.app is not None else ("app_checks",)
        names = ("fault_revision_serving", *app_checks, "original_revision_restored")
        checks = {name: check_result(name) for name in names}
        evidence = dict(refresh_at=None, hold_end=None, source_failed_events=[])
        try:
            body = self.aws(["ecs", "describe-task-definition", "--task-definition", original])["taskDefinition"]
            containers = body["containerDefinitions"]
            if any(
                item["name"] == FAULT_ENV["name"]
                for container in containers
                for field in ("environment", "secrets")
                for item in container.get(field, [])
            ):
                raise DrillError("original task definition already sets EB_FAULT_UPSTREAM; refusing")
            if not any(container["name"] == "app" for container in containers):
                raise DrillError("no app container in task definition")
            for key in READ_ONLY:
                body.pop(key, None)
            fault_containers = []
            for container in containers:
                if container["name"] in FAULT_CONTAINERS:
                    container.setdefault("environment", []).append(FAULT_ENV)
                    fault_containers.append(container["name"])
            temp = self.aws(["ecs", "register-task-definition", "--cli-input-json", json.dumps(body)])[
                "taskDefinition"]["taskDefinitionArn"]
            injected = stamp(self.clock())
            self.aws(["ecs", "update-service", "--cluster", CLUSTER, "--service", SERVICE,
                      "--task-definition", temp])
            try:
                self.wait(self.is_healthy, "fault revision to become healthy")
            except WaitTimeout:
                pass  # The revision check records the actual ARN and health.
            ok, actual = self.wait_serving(temp, "fault revision serving")
            name = "fault_revision_serving"
            checks[name] = check_result(name, ok, f"before checks: running {actual}")
            if ok:
                self.check_upstream(hold, started, temp, checks, evidence)
        finally:
            if temp:
                try:
                    self.aws(["ecs", "update-service", "--cluster", CLUSTER, "--service", SERVICE,
                              "--task-definition", original])
                    reverted = True
                except DrillError as error:
                    print(f"REVERT FAILED, run manually: aws ecs update-service --cluster {CLUSTER} "
                          f"--service {SERVICE} --task-definition {original} ({error})", file=sys.stderr)
        try:
            self.wait(self.is_healthy, "service to be healthy on the original revision")
        except WaitTimeout:
            pass  # The revision check records the actual ARN and unconfirmed restoration.
        restored, actual = self.wait_serving(original, "original revision serving")
        name = "original_revision_restored"
        checks[name] = check_result(name, restored, f"running {actual}")
        fault_verified = checks["fault_revision_serving"]["passed"]
        recovered = stamp(self.clock()) if restored and fault_verified else None
        # Keep cleanup for legacy app-less callers once the original revision is confirmed.
        if restored and (fault_verified or self.app is None):
            try:
                self.aws(["ecs", "deregister-task-definition", "--task-definition", temp])
            except DrillError:
                pass
        if recovered is None:
            reason = "FAULT REVISION NOT CONFIRMED" if restored else "RESTORE NOT CONFIRMED"
            print(f"{reason}, run manually: aws ecs update-service --cluster {CLUSTER} "
                  f"--service {SERVICE} --task-definition {original}", file=sys.stderr)
        alarm_at, ok_at, ref = self.wait_alarm_ok("earsburning-prod-5xx", started, False)
        return dict(drill="upstream-503", start=started, injected=injected, alert_alarm=alarm_at,
                    alert_ok=ok_at, recovered=recovered, alert_ref=ref, alarm="earsburning-prod-5xx",
                    reverted=reverted, original_task_definition=original, fault_task_definition=temp,
                    checks=list(checks.values()), fault_containers=fault_containers, restored=restored,
                    guarded_sources=list(GUARDED_SOURCES), unguarded_sources=list(UNGUARDED_SOURCES),
                    scope_note=SCOPE_NOTE, drill_account="configured",
                    passed=all(check["passed"] for check in checks.values()), **evidence)

    def check_upstream(self, hold, run_stamp, temp, checks, evidence):
        hold_until = self.clock() + timedelta(seconds=hold)
        check_logs = self.app is not None and self.check_app(hold_until, run_stamp, checks, evidence)
        remaining = (hold_until - self.clock()).total_seconds()
        if remaining > 0:
            self.sleep(remaining)
        hold_end = self.clock()
        evidence["hold_end"] = hold_end.isoformat()

        ok, actual = self.serving(temp)
        name = "fault_revision_serving"
        detail = f"after hold: running {actual}"
        checks[name] = check_result(name, ok, detail if ok else f"{detail} (rolled back)")

        if check_logs:
            name = "log_source_failed"
            try:
                missing = self.wait_source_failed(
                    datetime.fromisoformat(evidence["refresh_at"]), hold_end, evidence["source_failed_events"]
                )
            except app_check.AppCheckError as error:
                checks[name] = check_result(name, detail=str(error))
            except DrillError:
                checks[name] = check_result(name, detail="CloudWatch log query failed")
            else:
                detail = f"missing: {', '.join(missing)}" if missing else "all guarded sources logged"
                checks[name] = check_result(name, not missing, detail)

    def check_app(self, hold_until, run_stamp, checks, evidence):
        """Record app checks and return whether the refresh can be checked in the logs."""
        name = "login"
        try:
            status = self.app.login()
            detail = {401: "401 wrong credentials, not retried", 429: "429 account locked, not retried"}
            checks[name] = check_result(name, status == 200, detail.get(status, status))
            if status != 200:
                return False

            name = "refresh_200"
            evidence["refresh_at"] = self.clock().isoformat()
            status, _ = self.app.refresh(f"chaos drill {run_stamp}")
            checks[name] = check_result(name, status == 200, status)
            if status != 200:
                return False

            name = "feed_state_valid"
            deadline = min(hold_until, self.clock() + timedelta(seconds=240))
            while True:
                status, body = self.app.feed()
                state = (body or {}).get("state")
                valid = status == 200 and state in VALID_STATES
                remaining = (deadline - self.clock()).total_seconds()
                if valid or status != 200 or state != "pending" or remaining <= 0:
                    # Only report known states. An unexpected response may contain sensitive data.
                    safe_state = state if state in (*VALID_STATES, "pending", None) else "invalid"
                    checks[name] = check_result(name, valid, f"{status} {safe_state}")
                    return True
                self.sleep(min(self.interval, remaining))
        except app_check.AppCheckError as error:
            checks[name] = check_result(name, detail=str(error))
            return False

    def wait_source_failed(self, refresh_at, hold_end, events):
        deadline = hold_end + timedelta(seconds=LOG_DELAY)
        seen = set()
        while True:
            for event in app_check.source_failed_events(self.aws, ms(refresh_at), ms(self.clock())):
                try:
                    at = datetime.fromisoformat(event.get("at"))
                except (ValueError, TypeError):
                    continue
                if at.tzinfo is None or not refresh_at <= at <= deadline:
                    continue
                source = event.get("source")
                if source in GUARDED_SOURCES and source not in seen:
                    # Reserve one excerpt entry per guarded source even when it arrives late.
                    events.insert(len(seen), event)
                    seen.add(source)
                    del events[LOG_EXCERPT_LIMIT:]
                elif len(events) < LOG_EXCERPT_LIMIT and event not in events:
                    events.append(event)
            missing = [source for source in GUARDED_SOURCES if source not in seen]
            remaining = (deadline - self.clock()).total_seconds()
            if not missing or remaining <= 0:
                return missing
            self.sleep(min(self.interval, remaining))


def markdown_row(result):
    outcome = "passed" if result["drill"] == "upstream-503" else "objective_met"
    cells = [result["drill"], result["start"], result.get("injected") or "-", result.get("alert_alarm") or "none",
             result.get("recovered") or "-", result.get("alert_ref") or "none", result[outcome]]
    return "| " + " | ".join(str(c) for c in cells) + " |"


def main(argv=None, drill=None, out=None, environ=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", choices=("task-kill", "upstream-503", "full-outage"))
    parser.add_argument("--execute", action="store_true", help="run against production (default is dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan only (default)")
    parser.add_argument("--confirm", default="", help=f"must be {CONFIRM} with --execute")
    parser.add_argument("--hold", type=int, help="seconds to hold the fault (upstream-503: 300, full-outage: 180)")
    args = parser.parse_args(argv)
    if args.hold is None:
        args.hold = OUTAGE_MIN_HOLD if args.name == "full-outage" else 300
    if args.name == "full-outage" and args.hold < OUTAGE_MIN_HOLD:
        print(f"Refusing: --hold must be at least {OUTAGE_MIN_HOLD} seconds for full-outage", file=sys.stderr)
        return 2
    if args.dry_run or not args.execute:
        print(f"DRY RUN: {args.name} (no AWS calls). Re-run with --execute --confirm {CONFIRM}.")
        for number, step in enumerate((drill if drill is not None else Drill()).plan(args.name), 1):
            print(f"{number}. {step}")
        return 0
    if args.confirm != CONFIRM:
        print(f"Refusing: --execute requires --confirm {CONFIRM}", file=sys.stderr)
        return 2
    if drill is None:
        app = None
        if args.name == "upstream-503":
            try:
                app = app_check.from_env(environ if environ is not None else os.environ)
            except app_check.MissingCredentials as error:
                print(f"Refusing: set {error}", file=sys.stderr)
                return 2
            except app_check.AppCheckError as error:
                print(f"Refusing: {error}", file=sys.stderr)
                return 2
        drill = Drill(app=app)
    try:
        if args.name == "full-outage":
            result = drill.full_outage(args.hold)
        elif args.name == "task-kill":
            result = drill.task_kill()
        else:
            result = drill.upstream_503(args.hold)
    except DrillRefused as error:
        print(f"Refusing: {error}", file=sys.stderr)
        return 2
    except DrillError as error:
        print(f"Drill aborted: {error}", file=sys.stderr)
        return 1
    folder = Path(out) if out else RESULTS
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{args.name}-{result['start'].replace(':', '')}.json"
    path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(f"Result written to {path}")
    outcome = "passed" if args.name == "upstream-503" else "objective_met"
    print(f"| Drill | Start | Injected | Alert (ALARM) | Recovered | Alert ref | {outcome} |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    print(markdown_row(result))
    if args.name == "full-outage" and not (result["outage_complete"] and result["restored"]):
        return 1
    if args.name == "upstream-503" and not result["passed"]:
        failed = ", ".join(check["name"] for check in result["checks"] if not check["passed"])
        print(f"Failed checks: {failed}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
