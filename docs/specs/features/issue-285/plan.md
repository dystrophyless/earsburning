UI: none

### Approach

There are four parts:
1. An external probe and its alarm. They live in the existing pilot root but are created in `us-east-1`, the only region where Route 53 health-check metrics exist.
2. A configurable autoscaling minimum.
3. An authenticated upstream-503 drill. It injects the fault into every container that collects and checks which revision is actually serving. Its checks match what the app exposes when only some sources fail.
4. One operator entry point, `infra/chaos/run_drills.py`, with a checklist.

No AWS writes happen during implementation.

#### 1. External probe (`infra/pilot/observability.tf`)

**Provider alias.** Add `provider "aws" { alias = "us_east_1"; region = "us-east-1"; default_tags { tags = { Project = "earsburning", Issue = "36", Stage = "pilot" } } }`.

**Gating.** Every new resource uses `count = local.alarm_count`.

**Health check.** `aws_route53_health_check.app` on the default provider:
- `type = "HTTPS"`, `fqdn = local.hosts.app`, `port = 443`, `resource_path = "/healthz"`.
- `request_interval = 10`, `failure_threshold = 3`.
- `enable_sni = true`, `measure_latency = false`.
- Tags: `merge(local.obs_tags, { Name = "earsburning-prod-app-healthz" })`.

**Topic.** `aws_sns_topic.alerts_us_east_1` on `aws.us_east_1`, named `earsburning-prod-alerts-us-east-1`.

**Alarm.** `aws_cloudwatch_metric_alarm.unreachable` on `aws.us_east_1`:
- `alarm_name = "earsburning-prod-unreachable"`.
- Metric: `AWS/Route53` `HealthCheckStatus`, dimension `HealthCheckId`.
- `Minimum`, `period = 60`, `evaluation_periods = 1`, `datapoints_to_alarm = 1`, `threshold = 1`, `LessThanThreshold`.
- `treat_missing_data = "breaching"`.
- `alarm_actions` and `ok_actions` both point to the new topic.

A newly created health check has no data for its first minutes. The first apply can therefore send a false ALARM followed by OK, which the checklist covers.

**Relay wiring.**
- `aws_lambda_permission.alerts_us_east_1` on the default provider: `statement_id = "AllowSnsUsEast1"`, `principal = "sns.amazonaws.com"`, `source_arn` = the new topic.
- `aws_sns_topic_subscription.alerts_us_east_1` on `aws.us_east_1`: `protocol = "lambda"`, `endpoint = aws_lambda_function.alerts.arn`.

This reuses the existing relay, which already prints `Region:`. There is no new secret.

**Unchanged.** `earsburning-prod-down`, `earsburning-prod-5xx` and the latency alarm.

**Dashboard widgets.**
- "Service CPU and memory (%)": `AWS/ECS` `CPUUtilization` and `MemoryUtilization`, Average and Maximum, region `eu-central-1`.
- "External probe (Route 53, us-east-1)": `HealthCheckStatus` Minimum, period 60, region `us-east-1`.

**Output.** `output "unreachable_alarm"`.

**Cost.** About $2.60 a month.

#### 2. Configurable capacity (`infra/pilot/app_scaling.tf`)

- `variable "app_min_capacity"`: number, default 1.
- Validation: `>= 1 && <= 6 && floor(x) == x`, with the message `"app_min_capacity must be a whole number from 1 to the autoscaling maximum (6)."`
- `locals { app_max_capacity = 6 }`.
- The target sets `min_capacity = var.app_min_capacity` and `max_capacity = local.app_max_capacity`.

The existing `ignore_changes = [desired_count]` means default 1 produces no diff.

#### 3. Existing test files (approved exception) and parallel tracks

**The change.** Add exactly one line, `mock_provider "aws" { alias = "us_east_1" }`, after `mock_provider "aws" {}` in `infra/pilot/tests/fit_check.tftest.hcl` and `infra/pilot/tests/model_drafts.tftest.hcl`.

**Effect on other Issues.** Once this lands, any `.tftest.hcl` file under `infra/pilot/tests/` without that line fails `terraform test`, because it tries to use real credentials. The PR description must state this, so a parallel Issue adding such a file rebases and adds the line. ADR 0008 records it.

#### 4. Drill (`infra/chaos/drill.py` and new `infra/chaos/app_check.py`)

##### `app_check.py` (standard library only)

- **Exceptions.**
  - `AppCheckError(reason)`: no secrets in the reason.
  - `MissingCredentials(names)`: names only.
- **`from_env(environ)`.**
  - Requires `EB_DRILL_EMAIL` and `EB_DRILL_PASSWORD`.
  - Optional `EB_DRILL_BASE_URL`, default `https://app.earsburning.app`. It must be https.
- **`AppClient(base_url, email, password, opener=urllib.request.urlopen, timeout=20)`.** Exactly one attempt per call and no retries.
  - `login() -> int`: `POST /api/auth/login`. It keeps `eb_session` in memory. A 200 without the cookie raises `AppCheckError("no session cookie")`.
  - `refresh(phrase) -> (status, body)`: `PUT /api/discover/product` with `{"product": "earsburning chaos drill", "phrases": [phrase]}`.
  - `feed() -> (status, body)`: `GET /api/discover`.
  - `HTTPError` is returned as a status code. Network errors raise `AppCheckError("network: <ClassName>")`.
  - `__repr__` hides secrets.
- **`source_failed_events(aws, start_ms, end_ms)`.** Uses `logs filter-log-events` on `/earsburning/app` with the pattern `{ $.eb_event = "source_failed" }`. It keeps only `eb_event`, `source`, `reason` and `at`, up to 20 items.

##### `drill.py` (the existing `test_drill.py` passes unchanged)

**Shared changes.**
- `run_aws(args)` adds the default `--region` only when `args` lacks one.
- `Drill.__init__(..., app=None)`.
- `alarm_history(alarm, since, region=None)`.

**task-kill.**
- Waits on `earsburning-prod-unreachable` (us-east-1), then reads `earsburning-prod-down` once.
- Existing keys are kept. The probe alarm's times fill `alert_alarm`, `alert_ok` and `alert_ref`, and `alarm = "earsburning-prod-unreachable"`.
- New keys:
  - `alarms = {name: {alarm, ok, seconds_to_alarm}}`;
  - `objective_met`: probe `seconds_to_alarm` ≤ 120;
  - `telegram_alarm_received: None` and `oncall_reply_received: None`;
  - `objective_note = "objective_met covers alarm time only; the two-minute objective is proven only after telegram_alarm_received is recorded."`

**Revision check (new, AC 32).** `serving(expected_arn) -> (bool, actual_arn)` makes one `describe-services` read. It is true only when all of these hold:
- the service's `taskDefinition == expected_arn`;
- every deployment that has a `taskDefinition` field has `expected_arn`;
- there is exactly one deployment;
- `is_healthy()` holds.

`actual_arn` is the service's `taskDefinition`.

`wait_serving(expected_arn, what) -> (bool, actual_arn)` polls `serving` every `interval` seconds until it is true or `self.timeout` passes. It never raises on timeout and returns the last `actual_arn`. That way, wrong-revision cases become recorded failures rather than exceptions, and the existing fake (which always reports the original revision) still completes.

**Fault injection.**
- New constant `FAULT_CONTAINERS = ("app", "worker")`.
- After describing the original task definition and before registering anything:
  - If any container sets `EB_FAULT_UPSTREAM`, raise `DrillError("original task definition already sets EB_FAULT_UPSTREAM; refusing")` (AC 33).
  - If no container is named `app`, raise `DrillError("no app container in task definition")`.
- Append `FAULT_ENV` to every container named in `FAULT_CONTAINERS`. Other containers are untouched. Record `fault_containers`.

**upstream-503 flow.** Constants: `GUARDED_SOURCES = ("stackexchange", "lemmy")`, `UNGUARDED_SOURCES = ("hn",)`, `VALID_STATES = ("ready", "empty", "stale", "unavailable")`, `LOG_DELAY = 120`.

1. Register the fault revision and `update-service` to it. Keep `self.wait(self.is_healthy, "fault revision to become healthy")` unchanged; the existing test intercepts it.
2. **`fault_revision_serving` (before).** `ok, actual = wait_serving(temp, "fault revision serving")`. If not ok, this check fails with detail `"before checks: running <actual>"`. Mark `login`, `refresh_200`, `feed_state_valid` and `log_source_failed` as `"not run"`, skip the hold, and go to the revert.
3. If serving, `check_upstream(hold)`:
   1. `login`, exactly once. A 401 gives detail `"401 wrong credentials, not retried"`, a 429 gives `"429 account locked, not retried"`, and any other non-200 gives that status. After a failure, the rest are `"not run"`.
   2. `refresh_200`. Record `refresh_at`. `refresh(f"chaos drill {run_stamp}")` must return 200.
   3. `feed_state_valid`. Poll `feed()` for up to `min(hold, 240)` seconds. Pass on 200 with `state in VALID_STATES`.
   4. Sleep for the rest of the hold. Record `hold_end`.
   5. **`fault_revision_serving` (after hold).** Call `serving(temp)` once. If it is false, the check fails with detail `"after hold: running <actual> (rolled back)"`. The log check still runs and its events are recorded, but `passed` is false.
   6. `log_source_failed`. Poll `source_failed_events(aws, ms(refresh_at), ms(now))` until every guarded source is found or `hold_end + LOG_DELAY`. Keep only events with `refresh_at <= at <= hold_end + LOG_DELAY`. Pass when every name in `GUARDED_SOURCES` has an event.

   An `AppCheckError` fails the current check and marks the rest `"not run"`.
4. **`finally`.** The revert is unchanged: `update-service` to the original ARN, setting `reverted=True`, or printing the manual command on error.
5. **Restoration (AC 32).** After the revert, keep `self.wait(self.is_healthy, "service to be healthy on the original revision")` unchanged. Then `ok, actual = wait_serving(original, "original revision serving")`.
   - If ok: `restored=True`, `recovered = stamp(now)`, deregister the temporary revision, and the check `original_revision_restored` passes.
   - If not: `restored=False`, `recovered=None`, no deregister. The check `original_revision_restored` fails with detail `"running <actual>"`. Print `RESTORE NOT CONFIRMED, run manually: aws ecs update-service --cluster earsburning-pilot --service earsburning-app --task-definition <original>` to stderr.

**Result.**
- `checks`, in order: `fault_revision_serving`, `login`, `refresh_200`, `feed_state_valid`, `log_source_failed`, `original_revision_restored`.
- `source_failed_events`, `fault_containers`, `refresh_at`, `hold_end`.
- `guarded_sources`, `unguarded_sources`, `scope_note`.
- `restored`, `drill_account = "configured"`.
- `passed`: true only when every check passes.
- With `app is None` (the existing tests): the revision checks still run and are recorded, the app checks are replaced by a single `{"app_checks", False, "not run"}`, and `passed=False`. The existing happy-path test still returns a result with `reverted=True`. Its fake reports the original revision, so restoration succeeds and the temporary revision is deregistered.

**`main(argv=None, drill=None, out=None, environ=None)`.**
- For `upstream-503 --execute` with a valid confirm and no injected drill, it calls `from_env` before any AWS call. Missing credentials exit 2 and name only the variables.
- For upstream-503 it writes the result, then returns 1 when `passed` is false and prints the failed checks.
- Task-kill is unchanged.

**Markdown row.** Gains a 7th cell. The Recovered cell shows `-` when `recovered` is None.

**Dry-run plan text.** Adds the refusal of an already-faulted original, faulting `app` and `worker`, confirming the fault revision is serving before the checks and after the hold, and confirming the original revision before reporting recovery. It keeps the sign-in, refresh, state, log window and HN scope steps. Dry run makes no AWS or HTTP calls.

#### 5. Operator entry point (`infra/chaos/run_drills.py`)

- **Signature.** `main(argv=None, aws=None, environ=None, drill_main=None, results=None)`.
- **Dry run (default).** Prints `CHECKLIST` and both plans.
- **Execute.**
  1. Preflight: `sts get-caller-identity` (the account ID only), the drill variables (names only, exit 2 if missing), and the probe alarm in us-east-1 (exit 2 if absent).
  2. Creates `results/<UTC stamp>/`.
  3. Runs task-kill, then upstream-503, and stops after the first failure.
  4. Writes `CHECKLIST.md` with empty boxes.
- **`CHECKLIST` contents:**
  - **Before.**
    - Apply the probe off-peak and before the drill. Expect a possible false ALARM followed by OK.
    - Outage window: about 1–3 minutes at `app_min_capacity=1`, plus degraded collection for all users while the fault is held on `app` and `worker`. Run off-peak and announce first.
    - Confirm the drill-account password once.
  - **Abort and recovery.**
    - Task-kill: `--force-new-deployment`.
    - Upstream: `update-service --task-definition <original ARN>`, then `describe-services`, confirming that `taskDefinition` equals the original ARN and that there is one deployment.
    - If the drill printed `RESTORE NOT CONFIRMED`, run that command, confirm as above, and only then deregister the temporary revision named in the result.
    - Locked drill account (429): wait, check the password, rerun once.
  - **Artifacts.** Telegram ALARM/OK (receipt can trail the ALARM by about 20 seconds), on-call reply, RED and USE dashboards, X-Ray trace, the log excerpt query, and SSL Labs for four hosts. Each has a file name.

#### 6. Docs

**`docs/infra/chaos-drills.md`:**
- **Probe.** The probe, the alarm and the SLO boundary. `objective_met` is necessary but not sufficient. The Telegram receipt can trail the ALARM by up to the relay's 20-second on-call wait. AI On-Call reply time is measured only.
- **Drill account.** Setup and the lockout warning.
- **Drill 2 mechanism.**
  - Refuse if the original already sets the fault.
  - Fault the `app` and `worker` containers. In production, `app` only queues refreshes and `worker` collects.
  - Verify the fault revision is serving before the checks and after the hold, because the ECS circuit breaker can roll it back silently.
  - Revert, then verify the original revision is serving before reporting recovery. Otherwise the result says `restored=false` and prints the manual command.
- **Drill 2 hypothesis.** Partial upstream outage: Stack Exchange and Lemmy fail and the app keeps serving. Hacker News does not honour the switch. Reddit is guarded only when enabled. Recommend a follow-up Issue for HN.
- **Checks.** The six checks and the log window, plus the residual risk that another user's refresh in the same window can also produce an event.
- **Blast radius.** Degraded collection for all users during the hold.
- **Operator section.** `run_drills.py` and the checklist mirror.
- **Results table.** A 7th column and pending rows.

**`docs/infra/postmortem-01.md`:** a "Follow-up status (#285)" section.

### Shared interfaces

- Alarm `earsburning-prod-unreachable` (us-east-1), notifying the topic `earsburning-prod-alerts-us-east-1`, which feeds the Lambda `earsburning-prod-alerts` (eu-central-1).
- Terraform variable `app_min_capacity: number = 1`, valid range 1–6, whole numbers.
- Environment variables `EB_DRILL_EMAIL`, `EB_DRILL_PASSWORD`, `EB_DRILL_BASE_URL`.
- `app_check.py`: `AppClient`, `from_env`, `MissingCredentials`, `AppCheckError`, `source_failed_events(aws, start_ms, end_ms)`.
- `drill.py`:
  - methods: `Drill.serving(arn) -> (bool, str)` and `Drill.wait_serving(arn, what) -> (bool, str)`;
  - constants: `FAULT_CONTAINERS`, `GUARDED_SOURCES`, `UNGUARDED_SOURCES`, `VALID_STATES`, `LOG_DELAY`;
  - check names: `fault_revision_serving`, `login`, `refresh_200`, `feed_state_valid`, `log_source_failed`, `original_revision_restored`;
  - result keys: `restored`, `recovered` (None when not restored);
  - exit codes: 0 success, 1 aborted or check failed, 2 refused.
- `run_drills.py`: `CHECKLIST` and `main(argv, aws, environ, drill_main, results)`.

### Risks and edge cases

- **Circuit-breaker rollback.** ECS can roll the fault revision back before or during the hold. Revision checks before and after the hold catch this, and the result names the running revision.
- **Unsuccessful revert.** A failed or rolled-back revert is caught by `wait_serving(original)`. The temporary revision is kept, and the manual command is printed.
- **Already-faulted original.** The drill refuses before registering anything.
- **Existing fake.** The `test_drill.py` fake always reports the original revision. `wait_serving` never raises, so its happy path still returns. The fault-serving check simply fails there, and that run never asserts `passed`.
- **Detection time is an estimate.** It is about 60–100 seconds, plus about 20 seconds of relay wait. Only recorded receipts prove the objective.
- **AI On-Call region lookup** may give a thinner summary. Reply time is measured only.
- **Partial-upstream scope.** HN coverage is a recommended follow-up.
- **Log attribution** has a residual risk, which is documented.
- **Login lockout and the first-apply false alarm** are covered by the checklist.
- **Parallel tftest files.** Covered by the PR description and ADR 0008.
- **CI coverage.** New tests run locally and by QA. Agent-checks runs only `test_drill.py`.

### Verification per criterion

1–6: `test_outage_probe_tf.py` and a review of `git diff --stat`.

7: `terraform fmt -check -recursive`, `init -backend=false`, `validate` and `test` in `infra/pilot`, without credentials.

8–10: `test_app_scaling_tf.py`, plus a QA throwaway tftest (not committed).

11–13, 29: `test_drill_probe.py`.

14–22, 28, 30–33:
- `test_app_check.py`.
- `test_drill_upstream.py`, using a fake whose `describe-services` follows `update-service` and can be scripted per call:
  - **Fault injection:** `app` and `worker` faulted, `proxy` untouched.
  - **Already-faulted original:** refused with no register call.
  - **No `app` container:** refused.
  - **Rolled back before the checks:** the fault revision becomes healthy but the service reports the original ARN. `fault_revision_serving` fails, zero login calls are made, the revert still runs and `main` exits 1.
  - **Rolled back during the hold:** the after-hold detail says rolled back, and `passed` is false.
  - **Revert not taking effect:** the service still reports the temporary ARN after the revert. `restored` is false, `recovered` is None, there is no deregister call, stderr has `RESTORE NOT CONFIRMED` with the original ARN, and the exit code is 1.
  - **Other paths:** happy path, log window, feed, login lockout, missing credentials, secrets never appearing, and dry run.
- `python -B -m unittest discover -s infra/chaos -p "test_*.py"` passes, including the unchanged `test_drill.py`.

23–25, 30, 32: `test_run_drills.py`.

26–33 (docs): QA review.
