### outage-probe-tf
- Goal: Add the external outage probe to `infra/pilot/observability.tf` as ADR 0008 describes.
  - **Provider alias.** Add `provider "aws" { alias = "us_east_1"; region = "us-east-1"; default_tags { tags = { Project = "earsburning", Issue = "36", Stage = "pilot" } } }`.
  - **Gating.** Every new resource uses `count = local.alarm_count`.
  - **Health check.** `aws_route53_health_check.app` on the default provider: `type = "HTTPS"`, `fqdn = local.hosts.app`, `port = 443`, `resource_path = "/healthz"`, `request_interval = 10`, `failure_threshold = 3`, `enable_sni = true`, `measure_latency = false`, tags `merge(local.obs_tags, { Name = "earsburning-prod-app-healthz" })`.
  - **Topic.** `aws_sns_topic.alerts_us_east_1` on `aws.us_east_1`, named `earsburning-prod-alerts-us-east-1`.
  - **Alarm.** `aws_cloudwatch_metric_alarm.unreachable` on `aws.us_east_1`:
    - `alarm_name = "earsburning-prod-unreachable"`;
    - description `"External Route 53 probe of https://app.earsburning.app/healthz failed 3 times at 10 s intervals. Runbook: Production SLOs and alerts."`;
    - `AWS/Route53` `HealthCheckStatus`, dimension `HealthCheckId = aws_route53_health_check.app[0].id`;
    - `Minimum`, `period = 60`, `evaluation_periods = 1`, `datapoints_to_alarm = 1`, `threshold = 1`, `LessThanThreshold`, `treat_missing_data = "breaching"`;
    - `alarm_actions` and `ok_actions` both `[aws_sns_topic.alerts_us_east_1[0].arn]`;
    - tags `local.obs_tags`.
  - **Relay permission.** `aws_lambda_permission.alerts_us_east_1` on the default provider: `statement_id = "AllowSnsUsEast1"`, `lambda:InvokeFunction`, `function_name = aws_lambda_function.alerts.function_name`, `principal = "sns.amazonaws.com"`, `source_arn` = the new topic.
  - **Subscription.** `aws_sns_topic_subscription.alerts_us_east_1` on `aws.us_east_1`: `protocol = "lambda"`, `endpoint = aws_lambda_function.alerts.arn`.
  - **Output.** `output "unreachable_alarm"` gives the name, or null when the app is off.
  - **Dashboard.** Add two widgets to `aws_cloudwatch_dashboard.prod`, following the existing `local.app_on` pattern:
    - "Service CPU and memory (%)": `AWS/ECS` `CPUUtilization` and `MemoryUtilization`, Average and Maximum, region `eu-central-1`;
    - "External probe (Route 53, us-east-1)": `HealthCheckStatus` Minimum, period 60, region `us-east-1`.
  - **Leave alone.** Do not change `earsburning-prod-down`, `earsburning-prod-5xx`, the latency alarm, `aws_sns_topic.alerts` or the relay Lambda.
  - **Test files (owner-approved exception).** Add exactly one line, `mock_provider "aws" { alias = "us_east_1" }`, after `mock_provider "aws" {}` in both tftest files. Nothing else changes in them.
  - **Checks to run.** `terraform fmt -check -recursive`, `terraform init -backend=false -input=false -lockfile=readonly`, `terraform validate` and `terraform test` in `infra/pilot`, without AWS credentials.
- Files: `infra/pilot/observability.tf`, `infra/pilot/tests/fit_check.tftest.hcl`, `infra/pilot/tests/model_drafts.tftest.hcl`, `infra/chaos/test_outage_probe_tf.py`
- Depends: none
- Criteria: 1, 2, 3, 4, 5, 6, 7
- Tests:
  - A static parse asserts the health check settings, the alarm settings (alias provider, metric, Minimum < 1, `breaching`, both actions on the us-east-1 topic), the subscription to `aws_lambda_function.alerts`, and `local.alarm_count` on every new resource.
  - The static test asserts that the `down` and `errors` blocks keep their names and `local.alarm_actions`.
  - The static test asserts that every `infra/pilot/tests/*.tftest.hcl` file contains the aliased mock line exactly once.

### app-min-capacity
- Goal: Make the autoscaling minimum configurable in `infra/pilot/app_scaling.tf`.
  - **Variable.** Add `variable "app_min_capacity"`:
    - `type = number`, `default = 1`;
    - description `"Minimum app tasks. 1 saves cost; 2 keeps one task serving while another is replaced (HA and demos)."`;
    - validation `var.app_min_capacity >= 1 && var.app_min_capacity <= 6 && floor(var.app_min_capacity) == var.app_min_capacity`;
    - error message `"app_min_capacity must be a whole number from 1 to the autoscaling maximum (6)."`
  - **Wiring.** Add `locals { app_max_capacity = 6 }`, with a comment that the validation literal must match it. Set `aws_appautoscaling_target.app` to `min_capacity = var.app_min_capacity` and `max_capacity = local.app_max_capacity`.
  - **Leave alone.** Nothing else changes.
  - **Checks to run.** `terraform fmt -check` and `terraform validate`.
- Files: `infra/pilot/app_scaling.tf`, `infra/chaos/test_app_scaling_tf.py`
- Depends: none
- Criteria: 7, 8, 9, 10
- Tests:
  - A static parse asserts the default is 1, the validation bounds (1, 6 and whole numbers), and the min/max wiring with the local equal to 6.
  - QA-only, not committed: a throwaway tftest in a temporary copy with `expect_failures` for 0 and 7 and `min_capacity == 2` for 2.

### app-check-client
- Goal: Create `infra/chaos/app_check.py` (Python 3.11 standard library only).
  - **Exceptions.**
    - `AppCheckError(reason)`: never contains credentials or cookies.
    - `MissingCredentials(names: list[str])`: the message lists names only.
  - **`from_env(environ) -> AppClient`.**
    - Requires non-empty `EB_DRILL_EMAIL` and `EB_DRILL_PASSWORD`. Otherwise it raises `MissingCredentials` naming the missing ones.
    - Optional `EB_DRILL_BASE_URL`, default `https://app.earsburning.app`. A value that is not `https://` raises `AppCheckError`.
  - **`AppClient(base_url, email, password, opener=urllib.request.urlopen, timeout=20)`.** Each method makes exactly one HTTP attempt and never retries.
    - `login() -> int`: `POST /api/auth/login` with JSON `{"email","password"}` and `Content-Type: application/json`. It keeps the `eb_session` value from `Set-Cookie` in memory only. A 200 without it raises `AppCheckError("no session cookie")`.
    - `refresh(phrase) -> (status, body_dict_or_None)`: `PUT /api/discover/product` with `{"product": "earsburning chaos drill", "phrases": [phrase]}`.
    - `feed() -> (status, body_dict_or_None)`: `GET /api/discover`.
    - After login, every request sends `Cookie: eb_session=<value>`.
    - `HTTPError` is returned as its status code. `URLError` and `OSError` raise `AppCheckError(f"network: {type(e).__name__}")`.
    - `__repr__` hides the email, password and cookie.
  - **`source_failed_events(aws, start_ms, end_ms) -> list[dict]`.**
    - Calls `aws(["logs","filter-log-events","--log-group-name","/earsburning/app","--start-time",str(start_ms),"--end-time",str(end_ms),"--filter-pattern",'{ $.eb_event = "source_failed" }'])`.
    - Parses each `message` as JSON and skips messages that are not JSON.
    - Keeps only `eb_event`, `source`, `reason` and `at`, and returns at most 20 items.
- Files: `infra/chaos/app_check.py`, `infra/chaos/test_app_check.py`
- Depends: none
- Criteria: 14, 15, 18, 19, 20, 30
- Tests:
  - `from_env` names the missing variables without values and rejects `http://`.
  - With a fake opener:
    - login keeps the cookie and sends it on refresh and feed;
    - a 200 without a cookie raises;
    - 401 and 429 come back as status codes after exactly one opener call;
    - a network error raises `AppCheckError`.
  - The sentinel email, password and cookie never appear in `repr()` or in exception text.
  - The log reader builds the expected AWS arguments, drops extra fields such as `email` and `account`, skips non-JSON messages and caps the result at 20.

### drill-upgrade
- Goal: Extend `infra/chaos/drill.py`. The existing `infra/chaos/test_drill.py` must pass unchanged. Its fake has only an `app` container, always reports the original task definition from `describe-services`, and its wait-failure test intercepts `self.wait` calls whose `what` contains "fault revision".
  - **`run_aws(args)`** appends `--region REGION` only when `"--region"` is not in `args`.
  - **`Drill.__init__`** gains `app=None`.
  - **`alarm_history(alarm, since, region=None)`** appends `["--region", region]` when given.
  - **task-kill:**
    - Waits on `earsburning-prod-unreachable` (`us-east-1`) through `wait_alarm_ok`, then reads `earsburning-prod-down` once.
    - The result keeps all existing keys. The probe alarm's times go into `alert_alarm`, `alert_ok` and `alert_ref`, and `alarm = "earsburning-prod-unreachable"`.
    - New keys:
      - `alarms = {name: {"alarm","ok","seconds_to_alarm"}}`, measured from `injected` or null;
      - `objective_met`: true only when the probe alarm's `seconds_to_alarm` is not null and at most 120;
      - `telegram_alarm_received: None` and `oncall_reply_received: None`, never filled by the script;
      - `objective_note = "objective_met covers alarm time only; the two-minute objective is proven only after telegram_alarm_received is recorded."`
  - **Revision verification:**
    - `serving(expected_arn) -> (bool, actual_arn)`: one `describe-services` read. It is true only when all of these hold:
      - the service's `taskDefinition == expected_arn`;
      - there is exactly one deployment;
      - every deployment with a `taskDefinition` key equals `expected_arn`;
      - `is_healthy()` holds.
    - `wait_serving(expected_arn, what) -> (bool, actual_arn)`: polls `serving` every `interval` seconds until it is true or `self.timeout` passes. It never raises on timeout and returns the last actual ARN.
    - Keep `is_healthy()` unchanged for task-kill and the existing waits.
  - **Fault injection:**
    - Add `FAULT_CONTAINERS = ("app", "worker")`.
    - After `describe-task-definition` and before `register-task-definition`:
      - if any container sets `EB_FAULT_UPSTREAM`, raise `DrillError("original task definition already sets EB_FAULT_UPSTREAM; refusing")`;
      - if no container is named `app`, raise `DrillError("no app container in task definition")`.
    - Append `FAULT_ENV` to every container named in `FAULT_CONTAINERS`, leaving the others unchanged. Record `fault_containers`.
  - **upstream-503 flow.** Constants: `GUARDED_SOURCES = ("stackexchange", "lemmy")`, `UNGUARDED_SOURCES = ("hn",)`, `VALID_STATES = ("ready", "empty", "stale", "unavailable")`, `LOG_DELAY = 120`.
    1. Register the fault revision, call `update-service` to it, and keep `self.wait(self.is_healthy, "fault revision to become healthy")` unchanged.
    2. `fault_revision_serving`: `ok, actual = self.wait_serving(temp, "fault revision serving")`. If not ok, fail it with detail `f"before checks: running {actual}"`, record `login`, `refresh_200`, `feed_state_valid` and `log_source_failed` as `"not run"`, skip the hold and go to the revert.
    3. Otherwise run `check_upstream(hold)`:
       1. `login`: call `login()` exactly once. On 401, detail `"401 wrong credentials, not retried"`; on 429, `"429 account locked, not retried"`; on any other non-200, the status. After a failure, the remaining checks are `"not run"`, but the hold and revert continue.
       2. `refresh_200`: set `refresh_at = clock()` just before `refresh(f"chaos drill {run_stamp}")`, which must return 200.
       3. `feed_state_valid`: poll `feed()` every `interval` seconds for up to `min(hold, 240)` seconds. The check passes when it returns 200 and `state in VALID_STATES`. It fails when the state is still `pending` at the deadline or the status is not 200. The detail is the final status and state.
       4. Sleep for the remaining hold, then set `hold_end = clock()`.
       5. Call `serving(temp)` once. If it is false, set `fault_revision_serving` to failed with detail `f"after hold: running {actual} (rolled back)"`.
       6. `log_source_failed`: repeatedly call `app_check.source_failed_events(aws, ms(refresh_at), ms(clock()))` every `interval` until every guarded source is found or `clock()` passes `hold_end + LOG_DELAY`. Keep only events with `refresh_at <= at <= hold_end + LOG_DELAY`. The check passes when every name in `GUARDED_SOURCES` has a kept event. The detail lists the missing guarded sources.
       - An `AppCheckError` fails the current check with its reason and marks the rest `"not run"`.
    4. `finally`: the revert is unchanged (`update-service` to the original ARN, `reverted=True`, or the existing manual message on error).
    5. Keep `self.wait(self.is_healthy, "service to be healthy on the original revision")`, then `ok, actual = self.wait_serving(original, "original revision serving")`.
       - If ok: `restored=True`, `recovered=stamp(clock())`, deregister the temporary revision, and `original_revision_restored` passes.
       - If not: `restored=False`, `recovered=None`, no deregister, and `original_revision_restored` fails with detail `f"running {actual}"`. Print to stderr: `RESTORE NOT CONFIRMED, run manually: aws ecs update-service --cluster earsburning-pilot --service earsburning-app --task-definition <original>`.
  - **upstream-503 result:**
    - `checks`, in order: `fault_revision_serving`, `login`, `refresh_200`, `feed_state_valid`, `log_source_failed`, `original_revision_restored`.
    - `source_failed_events`, `fault_containers`, `refresh_at`, `hold_end`, `restored`, `recovered`.
    - `guarded_sources` and `unguarded_sources` (as lists).
    - `scope_note = "Hacker News does not honour EB_FAULT_UPSTREAM; this run proves partial-upstream degradation only."`
    - `drill_account = "configured"`.
    - `passed`: true only when every check passes.
    - With `app is None`: still run and record both revision checks, record a single `{"name":"app_checks","passed":False,"detail":"not run"}` in place of the four app checks, and set `passed=False`.
  - **`main(argv=None, drill=None, out=None, environ=None)`:**
    - When `drill` is None and the drill is `upstream-503 --execute` with a valid confirm, call `app_check.from_env(environ if environ is not None else os.environ)` before creating `Drill` or calling AWS.
    - `MissingCredentials` prints `Refusing: set <names>` and returns 2.
    - For upstream-503, write the result, then return 1 when `passed` is false, printing the failed check names. Task-kill exit codes do not change.
  - **Markdown row.** It gets a 7th cell (`objective_met` or `passed`) and a matching header column. The Recovered cell is `-` when `recovered` is None.
  - **Dry-run plan text.** Covers:
    - both alarms, the 120-second objective and its note;
    - refusing an already-faulted original;
    - faulting the `app` and `worker` containers;
    - confirming the fault revision is serving before the checks and after the hold;
    - the single sign-in, the refresh, the valid-state check, the guarded-source log check and its window;
    - confirming the original revision is serving before reporting recovery;
    - the HN scope note.
    
    Dry run makes no AWS or HTTP calls.
  - **No auth material in output.** Never print or store the email, password or cookie.
- Files: `infra/chaos/drill.py`, `infra/chaos/test_drill_probe.py`, `infra/chaos/test_drill_upstream.py`
- Depends: app-check-client
- Criteria: 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 28, 29, 30, 31, 32, 33
- Tests:
  - Probe timing:
    - a probe ALARM at injection plus 90 seconds gives `objective_met=true`, while 150 seconds or no ALARM gives `false`;
    - the probe query carries `--region us-east-1`;
    - the Telegram and on-call fields are null and `objective_note` is present.
  - New fake: in `test_drill_upstream.py`, `describe-services` reports the ARN from the last `update-service`, can be overridden per phase to simulate rollback or a failed revert, and serves a scripted task definition.
  - Fault injection:
    - with `app`, `worker` and `proxy`, the registered revision has `EB_FAULT_UPSTREAM=503` on `app` and `worker` only, and `fault_containers == ["app","worker"]`;
    - an app-only definition faults `app` only;
    - a definition without `app` raises before any register call;
    - an original that already has `EB_FAULT_UPSTREAM` in `worker` raises before any register or update call.
  - Rolled back before the checks: the fault revision is healthy, but the service reports the original ARN. `fault_revision_serving` fails naming that ARN, zero login calls are made, the revert still runs, and `main` exits 1.
  - Rolled back during the hold: the service switches to the original ARN before `hold_end`, the after-hold detail says rolled back, and `passed` is false.
  - Revert not taking effect: the service still reports the temporary ARN after the revert. `restored` is false, `recovered` is None, there is no `deregister-task-definition` call, stderr contains `RESTORE NOT CONFIRMED` and the original ARN, and `main` exits 1.
  - Happy path: with the fault serving, feed `ready` and events for `stackexchange` and `lemmy` inside the window, all six checks pass, `restored=True`, the temporary revision is deregistered, the result has `scope_note` and `unguarded_sources == ["hn"]`, and `main` exits 0.
  - Log window:
    - a `stackexchange` event before `refresh_at`, or after `hold_end + 120`, does not count;
    - events for `lemmy` only fail and name `stackexchange`.
  - Feed checks: a feed stuck at `pending`, or a feed returning 500, fails `feed_state_valid`.
  - Other failures that still revert:
    - refresh 503 fails, reverts and makes `main` exit 1;
    - login 401 or 429 makes exactly one login call, marks the remaining checks "not run" and still reverts.
  - Missing credentials: `main([... "upstream-503","--execute","--confirm","earsburning-prod"], environ={})` exits 2 with zero AWS calls and names the variables.
  - Sentinel credential and cookie values never appear in stdout, stderr or the result file.
  - Dry run makes zero AWS and opener calls and prints the new steps.

### run-drills-entry
- Goal: Create the operator entry point `infra/chaos/run_drills.py`. The name avoids shadowing the standard `operator` module.
  - **Usage.** `python infra/chaos/run_drills.py [--execute --confirm earsburning-prod] [--hold 300]`.
  - **Signature.** `main(argv=None, aws=None, environ=None, drill_main=None, results=None)`, where `aws` defaults to `drill.run_aws`, `drill_main` to `drill.main`, and `results` to `infra/chaos/results`.
  - **Dry run (default).** Prints `CHECKLIST` and both plans through `drill_main([name])`, with no AWS or HTTP calls.
  - **Execute, in order:**
    1. Preflight:
       - `sts get-caller-identity`, printing the account ID only;
       - the presence of `EB_DRILL_EMAIL` and `EB_DRILL_PASSWORD`, by name only, exit 2 if missing;
       - `cloudwatch describe-alarms --alarm-names earsburning-prod-unreachable --region us-east-1`, exit 2 with "apply Terraform first" if absent.
    2. Create `run_dir = results/<UTC stamp>/`.
    3. Run task-kill, then upstream-503 (with `--hold`), each through `drill_main([...,"--execute","--confirm",CONFIRM], out=run_dir)`. Stop after the first non-zero exit and return its code.
    4. Write `run_dir/CHECKLIST.md` from `CHECKLIST` with empty `[ ]` items and no values.
  - **`CHECKLIST` contents:**
    - **Before.**
      - Apply the probe Terraform off-peak and before the drill. A false ALARM followed by OK may arrive while the new health check has no data.
      - Planned outage window: about 1–3 minutes of full outage at `app_min_capacity=1`, plus degraded collection for all users while the upstream fault is held on the `app` and `worker` containers. Run off-peak and announce to the team first.
      - Confirm the drill-account password once in the browser. Never retry failed sign-ins.
    - **Abort and recovery.**
      - Task-kill: `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --force-new-deployment`.
      - Upstream: `aws ecs update-service --cluster earsburning-pilot --service earsburning-app --task-definition <original ARN from the result JSON>`, then `aws ecs describe-services --cluster earsburning-pilot --services earsburning-app` and confirm that `taskDefinition` equals the original ARN with a single deployment.
      - If the drill printed `RESTORE NOT CONFIRMED` (`restored=false` in the result), run the printed command, confirm as above, and only then run `aws ecs deregister-task-definition --task-definition <fault_task_definition from the result>`.
      - Locked drill account (429): wait for the lock to expire, check the password, then rerun once. Do not retry in a loop.
    - **Artifacts, each with its file name in `run_dir`:**
      - `telegram-alarm.png` and `telegram-ok.png`, with receipt times. Record the ALARM receipt time in the task-kill result's `telegram_alarm_received`, because only that proves the two-minute objective. The receipt can trail the ALARM time by up to about 20 seconds while the relay waits for the on-call reply.
      - `oncall-reply.txt`, with the receipt time.
      - `dashboard-red.png` and `dashboard-use.png`, of the `earsburning-prod` dashboard for the drill window.
      - `xray-trace.png` and `xray-trace-id.txt`, with `aws xray get-trace-summaries --start-time <start> --end-time <end> --filter-expression 'service("earsburning-app")' --region eu-central-1`.
      - `app-log-excerpt.json`, from the Logs Insights query `fields @timestamp, eb_event, source, reason | filter eb_event = "source_failed"` on `/earsburning/app`, without `@message`.
      - `ssllabs-app.png`, `ssllabs-api.png`, `ssllabs-dev.png` and `ssllabs-obs.png`, with `https://www.ssllabs.com/ssltest/analyze.html?d=<host>&hideResults=on` for `app.`, `api.`, `dev.` and `obs.earsburning.app`.
- Files: `infra/chaos/run_drills.py`, `infra/chaos/test_run_drills.py`
- Depends: drill-upgrade
- Criteria: 23, 24, 25, 29, 30, 32
- Tests:
  - Dry run prints both plans, the first-apply warning, the outage window naming both containers, all four recovery items (including `RESTORE NOT CONFIRMED` handling and the lockout), the Telegram-receipt note with the 20-second lag and every artifact with all four SSL hosts, and makes zero AWS calls.
  - Execute with a fake AWS callable and a stubbed `drill_main` stops after a failing task-kill without calling upstream-503.
  - `CHECKLIST.md` has every artifact with empty boxes.
  - Preflight exits 2 when the probe alarm is missing or a drill variable is unset, and never prints variable values.

### drill-docs
- Goal: Update the operator docs. Use role names only and the lowercase brand "earsburning". Never invent results.
  - **`docs/infra/chaos-drills.md`:**
    - **Probe.** Describe the probe and the alarm `earsburning-prod-unreachable` (us-east-1, 10-second HTTPS checks of app `/healthz`, 3 failures).
    - **SLO boundary.** Task stop to Telegram ALARM within 2 minutes.
      - `objective_met` (alarm within 120 seconds) is necessary but not sufficient.
      - The Telegram receipt can trail the ALARM time by up to the relay's on-call wait: a 20-second read timeout, within the relay's 45-second Lambda timeout.
      - The objective is proven only once the operator records the receipt time.
      - AI On-Call reply time is measured only. Its summary may be thinner because the responder looks up alarms in eu-central-1.
    - **Drill account.** Create it once through normal sign-up with a dedicated mailbox and verify it. Export `EB_DRILL_EMAIL`, `EB_DRILL_PASSWORD` and optionally `EB_DRILL_BASE_URL` in the operator shell only. Never commit or paste them. The drill signs in once without retrying, and repeated failures lock the account.
    - **Drill 2 mechanism, replaced.**
      - The drill refuses if the original task definition already sets `EB_FAULT_UPSTREAM`.
      - The temporary revision sets `EB_FAULT_UPSTREAM=503` on the `app` and `worker` containers. In production, `app` only queues refreshes (`QUEUE_URL`) and `worker` runs the collection.
      - The ECS deployment circuit breaker can roll a deployment back without error. So the drill confirms the fault revision is the one serving before the authenticated checks and again after the hold.
      - After the revert, the drill confirms the original revision is serving before it reports recovery. Otherwise the result has `restored=false`, the temporary revision is kept, `RESTORE NOT CONFIRMED` with the manual command is printed, and the drill exits 1.
    - **Drill 2 hypothesis, replaced.**
      - With the fault set, Stack Exchange and Lemmy (guarded through `discover/live.py`) return 503 and log `source_failed` after the drill's refresh.
      - The app keeps serving: refresh 200, feed 200 with a valid state (`ready`, `empty`, `stale` or `unavailable`), `earsburning-prod-5xx` stays OK.
      - State plainly that Hacker News (`discover/feed.py`) does not honour `EB_FAULT_UPSTREAM` today and keeps collecting, so the drill proves partial-upstream degradation only.
      - Reddit is guarded but enabled only with `reddit_enabled`.
      - Recommend a follow-up Issue to make Hacker News honour the fault switch.
    - **Checks.**
      - Describe the six upstream checks: `fault_revision_serving`, `login`, `refresh_200`, `feed_state_valid`, `log_source_failed`, `original_revision_restored`.
      - The log window runs from the drill's own refresh request to the end of the hold plus 120 seconds of log delay. The residual risk is that another user's refresh in that window can also produce a matching event.
      - Exit 1 on any failed check, and the revert always runs.
    - **Blast radius.** Update it to cover degraded collection for all users during the hold.
    - **Operator section.** Describe `infra/chaos/run_drills.py` (dry run by default) and an operator checklist mirroring `CHECKLIST` in `run_drills.py` exactly, including the `RESTORE NOT CONFIRMED` recovery.
    - **Results table.** Keep the existing rows. Add a 7th column ("Objective / checks passed") and two rows, `| task-kill (probe, #285) | pending | … |` and `| upstream-503 (authenticated, #285) | pending | … |`, with "pending" cells only.
  - **`docs/infra/postmortem-01.md`:** add a "Follow-up status (#285)" section:
    - the external probe and alarm are implemented;
    - they are waiting for terraform apply and a verification drill;
    - the detection gap is not closed until the alarm time and the Telegram receipt time are recorded from a real drill;
    - AI On-Call region lookup is a known follow-up.
- Files: `docs/infra/chaos-drills.md`, `docs/infra/postmortem-01.md`
- Depends: run-drills-entry
- Criteria: 24, 25, 26, 27, 28, 29, 30, 31, 32, 33
- Tests: no automated test. QA:
  - compares the checklist item by item with `CHECKLIST`;
  - confirms the mechanism text names both containers, the refusal of an already-faulted original, and both revision checks with the `RESTORE NOT CONFIRMED` path;
  - confirms the hypothesis names Hacker News as unguarded and recommends the follow-up Issue;
  - confirms the log-window text, the `objective_met` note and the Telegram-lag note;
  - confirms pending rows contain no numbers and the postmortem does not claim closure.
