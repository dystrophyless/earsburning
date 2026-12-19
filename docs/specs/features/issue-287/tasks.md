### tf-foundation
- **Goal:** Create the isolated root, the variables, the phase gate, the foundation, ECR and the `stand_config` output (plan: State, Variables, Foundation).
  - **versions.tf**
    - S3 backend key `loadtest/terraform.tfstate`, region `eu-central-1`, `encrypt`, `use_lockfile`.
    - Pins `aws` 6.75.0 and `archive` 2.7.1, plus pinned `tls`, `random` and `time`.
    - `default_tags`: `Project=earsburning`, `Issue=287`, `Stage=loadtest`, `Stand=eb-loadtest`.
    - No remote state and no reads of other roots.
  - **variables.tf**: every variable in the plan table.
    - Seven nullable digests with regex validation, and a cross-variable rule that `deploy_compute=true` requires all of them.
    - `tuning_config` (`before|after`) and `pool_*` (production defaults, bounded).
    - `vpc_cidr` inside `172.16.0.0/12`.
    - App min/max (maximum at most 60) and production container sizes: task 256/1024; app 112/224, proxy 32/40, pgbouncer 32/40, worker 80/128.
    - `generator_max_tasks`, and protocol, browser and one-off sizes.
    - `db_instance_class`, `budget_usd` (at most 60), `budget_alert_email`, `stand_lifetime_hours` (at most 24) and `final_cleanup_hours` (default 24, at most 48).
  - **network.tf**
    - VPC and two private subnets, no internet gateway or NAT.
    - Interface endpoints `ecr.api`, `ecr.dkr`, `logs`, `monitoring`, `xray`, `sqs`, `secretsmanager` and `sts`, plus the S3 gateway endpoint.
    - DNS Firewall that allows `*.amazonaws.com` and internal names and blocks everything else with NXDOMAIN.
    - Security groups `app`, `alb`, `generator`, `oneoff`, `db` and `endpoints`. `db` ingress on 5432 only from `app` and `oneoff`.
  - **data.tf**
    - RDS PostgreSQL 17 `eb-loadtest` with `ca_cert_identifier=rds-ca-rsa2048-g1`: private, encrypted, no deletion protection, final snapshot skipped, backup retention 0.
    - `random_password` and the secret `eb-loadtest/db` with recovery window 0.
    - SQS queue.
    - Bucket `eb-loadtest-results-<suffix>`: SSE-S3, public access blocked, `force_destroy`.
  - **registry.tf**
    - ECR repositories `eb-loadtest/{app,proxy-stand,pgbouncer-stand,seed,k6,awscli,adot}`, each with `force_delete`.
    - `time_static.created`, plus `local.expires_at` and `local.final_cleanup_at`.
    - Outputs `registry`, `results_bucket` and `stand_config`, the last one with exactly the plan's shape. `azCount` is 2 and `endpointCount` is 8.
  - Locals for the other tasks:
    - `local.subnets`, `local.vpc_id` and `local.sg`;
    - `local.db_address`, `local.db_id`, `local.db_arn` and `local.db_secret_arn`;
    - `local.queue_url` and `local.queue_arn`;
    - `local.results_bucket` and `local.results_bucket_arn`;
    - `local.repo`;
    - `local.created_at`, `local.expires_at` and `local.final_cleanup_at`;
    - `local.endpoint_ids`.
- **Files:** `infra/loadtest/versions.tf`, `infra/loadtest/variables.tf`, `infra/loadtest/network.tf`, `infra/loadtest/data.tf`, `infra/loadtest/registry.tf`, `infra/loadtest/tests/foundation.tftest.hcl`
- **Depends:** none
- **Criteria:** 1, 2, 3, 4, 8, 11, 14
- **Tests:**
  - `fmt -check`, plus `init -backend=false` and `validate`, offline.
  - `foundation.tftest.hcl`:
    - CIDR validation;
    - digest validation with a tag, an empty value, and `deploy_compute=true` with nulls;
    - `final_cleanup_hours` above 48 is rejected;
    - no internet gateway, NAT or `0.0.0.0/0` route, and the DNS Firewall blocks by default;
    - `db` ingress only from `app` and `oneoff`;
    - `default_tags` include `Stand`;
    - `stand_config` keys are present.

### stand-lifecycle
- **Goal:** Budget, reap and final cleanup, and teardown (plan: Lifecycle).
  - **budget.tf**
    - Budget `eb-loadtest` of type COST, limit `var.budget_usd`, filtered by `user:Stand$eb-loadtest`.
    - Email at 50/80/100% actual and 100% forecast. The 100% actual and forecast alerts also go to the SNS topic `eb-loadtest-reaper`, whose policy allows `budgets.amazonaws.com`.
  - **reaper.tf**
    - Lambda `eb-loadtest-reaper` (Python 3.13, outside the VPC), zipped with `archive`, logs kept 1 day. Output `reaper_function`.
    - IAM permissions, limited to stand ARNs and `Stand=eb-loadtest` conditions:
      - autoscaling `RegisterScalableTarget`;
      - ECS `UpdateService`, `ListTasks` and `StopTask` on the cluster;
      - ELB `DeleteLoadBalancer` with the tag condition;
      - EC2 `DeleteVpcEndpoints` on `local.endpoint_ids`;
      - RDS `StopDBInstance`, `DeleteDBInstance`, `DescribeDBSnapshots` and `DeleteDBSnapshot` on `eb-loadtest*`;
      - Secrets Manager `DeleteSecret` on `local.db_secret_arn`;
      - **S3 `ListBucket` and `ListBucketVersions` on `local.results_bucket_arn`, and S3 `DeleteObject` and `DeleteObjectVersion` on `${local.results_bucket_arn}/*`**;
      - ECR `ListImages` and `BatchDeleteImage` on `eb-loadtest/*`;
      - Logs `DescribeLogGroups` and `DeleteLogGroup` on `/eb-loadtest/*`;
      - Budgets `ModifyBudget` and `DeleteBudget` on `eb-loadtest`.
    - SNS subscription.
    - Scheduler schedules:
      - `expiry` at `local.expires_at` with `{"mode":"reap","reason":"expiry"}`;
      - `final` at `local.final_cleanup_at` and `final-backup` 12 h later, both with `{"mode":"final","reason":"final"}`.
      - Each has a retry policy of 24 h maximum event age and 185 attempts.
  - **`reaper/reaper.py`**: `handler(event, context, clients=None)`.
    - An SNS record means `{"mode":"reap","reason":"budget"}`.
    - `reap` mode:
      1. set the scalable target to min 0 and max 0;
      2. set the desired count to 0;
      3. stop all tasks in the cluster;
      4. delete the ALB tagged `Stand=eb-loadtest`;
      5. delete the interface endpoints;
      6. stop RDS.
    - `final` mode runs `reap`, then:
      1. delete RDS with `SkipFinalSnapshot=True` and `DeleteAutomatedBackups=True`, and delete manual snapshots `eb-loadtest*`;
      2. delete the secret with `ForceDeleteWithoutRecovery`;
      3. empty the bucket: page through `list_object_versions` and delete every `Versions` and `DeleteMarkers` entry with `delete_objects` in batches of up to 1,000;
      4. delete all ECR images;
      5. delete the log groups `/eb-loadtest/*` except the reaper's own;
      6. delete the budget.
    - "Not found" and "already stopped or deleting" count as success.
    - Returns `{"mode", "reason", "actions": [...]}`.
  - **`teardown.sh`**
    1. If the bucket exists, empty it of every object version and delete marker with `aws s3api list-object-versions` and `delete-objects`.
    2. Run `terraform -chdir=infra/loadtest destroy -auto-approve -var deploy_compute=false`, adding each existing var-file `loadtest/private/stand/images.auto.tfvars.json` and `tuning.auto.tfvars.json`.
    3. Run `check_teardown.sh` and exit with its status.
  - **`check_teardown.sh`**
    - Tagging API `Stand=eb-loadtest`.
    - Explicit checks: RDS instances and snapshots `eb-loadtest*`, ECS clusters, load balancers and VPCs tagged `Stand`, ECR, S3 and log groups with the `eb-loadtest` prefix, DNS Firewall rule groups, the secret, the budget.
    - One retry after `CHECK_RETRY_SECONDS` (default 60).
    - Prints the ARNs and exits 1 if anything remains, otherwise exits 0.
- **Files:** `infra/loadtest/budget.tf`, `infra/loadtest/reaper.tf`, `infra/loadtest/reaper/reaper.py`, `infra/loadtest/teardown.sh`, `infra/loadtest/check_teardown.sh`, `infra/loadtest/tests/lifecycle.tftest.hcl`, `infra/loadtest/tests/test_reaper.py`, `infra/loadtest/tests/test_teardown.py`
- **Depends:** tf-foundation
- **Criteria:** 15, 16, 17, 21
- **Tests:**
  - `lifecycle.tftest.hcl`:
    - budget 60 and its notifications, with SNS to the reaper;
    - the expiry schedule at `expires_at`;
    - the two final schedules with retry policies, the last one earlier than `created_at + 168h` with the maximum values;
    - the reaper policy grants `s3:ListBucket` and `s3:ListBucketVersions` on the bucket ARN and `s3:DeleteObject` and `s3:DeleteObjectVersion` on `bucket/*`.
  - `test_reaper.py` with fake clients:
    - reap actions run in order;
    - missed teardown: a final run with everything present deletes RDS (skipping the snapshot, deleting automated backups) and the snapshots, the secret, the images, the logs and the budget;
    - a versioned bucket with 2,500 objects across several versions, delete markers and paginated listing is completely empty afterwards;
    - a second final run is a no-op success;
    - "not found" is tolerated;
    - a resource without the stand tag is never touched.
  - `test_teardown.py` with a stub `aws`: exit 0 when nothing remains, exit 1 with the ARNs, the retry is honored, the bucket is emptied of versions, and destroy succeeds after a simulated final cleanup.

### tf-compute
- **Goal:** Phase-3 compute and one-off tasks behind `count = var.deploy_compute ? 1 : 0` (plan: Compute).
  - **ECS cluster** `eb-loadtest` with Container Insights, always created.
  - **App task**, digest-pinned from `local.repo`, tagged `TuningConfig=var.tuning_config`:
    - `app`: command `--sources hn`. Environment `EB_DATABASE_URL=postgresql://discover@127.0.0.1:6432/discover?sslmode=disable`, `EB_MANAGED_SCHEMA=1`, `QUEUE_URL` and OTel. Secret `PGPASSWORD`.
    - `worker`: `-m discover.worker`, the same environment plus `EB_COLLECTION_SOURCES=hn`. Secret `PGPASSWORD`.
    - `pgbouncer`: environment `DB_HOST`, `POOL_MAX_CLIENT_CONN`, `POOL_DEFAULT_SIZE`, `POOL_RESERVE_SIZE` and `POOL_MIN_SIZE` from `var.pool_*`, and `EB_TUNING_CONFIG=var.tuning_config`. Secret `PGPASSWORD`. Log option `awslogs-stream-prefix = "pgbouncer"`. Health check and HEALTHY ordering as in production.
    - `proxy-init` and `proxy` use the `proxy_stand` image.
    - ADOT sidecar as in `infra/pilot/observability.tf`.
    - `PGPASSWORD` always appears as `secrets: [{name: "PGPASSWORD", valueFrom: local.db_secret_arn}]`, never in `environment`.
    - No environment variable or secret name matches `OPENROUTER|MONID|RESEND|EB_MODEL`.
  - **Service**
    - Security group `app` and an internal ALB tagged `Stand`. HTTPS listener with a `tls_self_signed_cert` imported into ACM, forwarding to the proxy on 8080 with `/healthz`.
    - `deployment_circuit_breaker { enable = true, rollback = false }`.
    - Autoscaling as in `infra/pilot/app_scaling.tf`, with min and max from the variables.
  - **Logs and dashboard**: log groups `/eb-loadtest/{app,generator,oneoff}` with 1-day retention, and the `eb-loadtest` dashboard covering ALB, ECS service and generator, RDS and SQS.
  - **Generator** `protocol` and `browser` on `FARGATE_SPOT`, security group `generator`, no DB secret:
    1. `fetch` (awscli) copies `s3://$BUCKET/$RUN/suite/` and `$TOKENS_KEY` to `/work`.
    2. `k6` uses `entryPoint ["sh", "-ec"]` with one script that:
       - validates `MAX_SECONDS` and `START_AT` as integers, `MAX_SECONDS` between 60 and 14,400, and exits 64 otherwise;
       - sleeps until `START_AT`;
       - runs `timeout --signal=TERM --kill-after=30s "$MAX_SECONDS" k6 run --out json=/work/metrics.json.gz --summary-export /work/summary.json hybrid.js`;
       - writes `/work/exit_code`.

       It passes `BASE_URL`, `TIER`, `SHARD`, `ROLE`, `TLS_INSECURE`, `EARLY_ABORT`, `TOKENS_FILE`, `RAMP`, `HOLD`, `ARRIVAL_RATE` and `PERSONA`.
    3. `upload` (`dependsOn COMPLETE`) copies `/work` to S3.
  - **One-off tasks** in security group `oneoff`, each with the `PGPASSWORD` secret and `DB_HOST`. No shell. `entryPoint = ["timeout", "--signal=TERM", "--kill-after=30s"]` and default `command = ["3600", "python", "-B", "-m", <module>, <fixed args>]`:
    - `migrate`: app image, `discover.migrate`, `EB_DATABASE_URL=postgresql://discover@<db>:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem`.
    - `seed`: seed image, `loadtest.stand.seed`.
    - `indexes`: seed image, `loadtest.stand.seed --apply-indexes`.
    - `inventory`: seed image, `loadtest.stand.seed --inventory`.

    The runner always overrides `command`, and no variable expansion is ever needed.
  - **outputs.tf**: `cluster`, `service`, `alb_url`, `subnets`, `generator_sg`, `oneoff_sg`, `task_definitions` (map `protocol`, `browser`, `migrate`, `seed`, `indexes`, `inventory`), `dashboard` and `tuning_config`. Values are null-safe when compute is off.
- **Files:** `infra/loadtest/app.tf`, `infra/loadtest/observability.tf`, `infra/loadtest/generator.tf`, `infra/loadtest/outputs.tf`, `infra/loadtest/tests/compute.tftest.hcl`
- **Depends:** tf-foundation
- **Criteria:** 4, 5, 6, 7, 8, 12, 14
- **Tests:** `compute.tftest.hcl`:
  - `PGPASSWORD` is secret-only in app, worker, pgbouncer, migrate, seed, indexes and inventory, and absent from every `environment`;
  - app and worker URLs point to `127.0.0.1:6432`;
  - the generator has no DB secret;
  - no third-party names;
  - `@sha256:` everywhere;
  - `POOL_*` and `EB_TUNING_CONFIG` equal the variables, and the pgbouncer stream prefix is `pgbouncer`;
  - each one-off `entryPoint` equals `["timeout","--signal=TERM","--kill-after=30s"]`, and its default `command` starts with `"3600","python","-B","-m"` followed by the right module, with no `$` in either;
  - the generator script contains the integer validation and `--kill-after=30s`;
  - circuit breaker without rollback, autoscaling, ADOT and `FARGATE_SPOT` present;
  - no compute resources when `deploy_compute=false`.

### stand-seed
- **Goal:** Seeding, indexes and the index inventory.
  - **`loadtest/stand/seed.py`**: `python -B -m loadtest.stand.seed` with one of three modes:
    - seed: `--offset N --count M [--browser B] --bucket <b> --run <id>`;
    - `--apply-indexes`;
    - `--inventory --label <l> --bucket <b> --run <id>`.
  - **Connection**
    - URL `postgresql://discover@$DB_HOST:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem`.
    - libpq reads `PGPASSWORD`, which ECS injects as a secret. Passwords never come from files or arguments and are never printed.
    - `LOADTEST_DATABASE_URL` overrides the URL for local tests.
  - **Seed**: reuses `loadtest.fixtures.seed`. Each fragment is written with mode 0600 to a private temporary directory and uploaded with boto3 to `s3://<b>/<run>/seed/<offset>.json`. Tokens are never printed.
  - **Inventory**: selects `schemaname`, `tablename`, `indexname` and `indexdef` from `pg_indexes` where `schemaname='public'`, ordered by table and index name. Uploads `{label, capturedAt, indexes}` to `s3://<b>/<run>/inventory/<label>.json`.
  - **`indexes.sql`**: only `CREATE INDEX IF NOT EXISTS` statements, each citing the query in `discover/` it serves for `/api/discover`, `/api/discover/product`, `/api/discover/profile` and the decisions write.
  - **`infra/loadtest/images/Seedfile`**: `ARG APP_IMAGE` and `FROM ${APP_IMAGE}`. Copies `loadtest/fixtures.py`, `loadtest/stand/seed.py`, `loadtest/stand/indexes.sql` and `pilot/index.html` under `/srv`, keeping the production user.
- **Files:** `loadtest/stand/seed.py`, `loadtest/stand/indexes.sql`, `infra/loadtest/images/Seedfile`, `loadtest/stand/test_seed.py`
- **Depends:** none
- **Criteria:** 4, 13, 29
- **Tests:**
  - Seed shards on SQLite produce disjoint, distinct, valid tokens with the expected counts, mode 0600 and no output.
  - The URL contains no password.
  - The inventory has the sorted shape with the label.
  - `indexes.sql` applied twice succeeds when `LOADTEST_TEST_DATABASE_URL` is set, and otherwise every statement is checked to be `IF NOT EXISTS`.

### stand-images
- **Goal:** Phase-2 publication with in-image checks and digest-bound configuration records (plan: Images and tuning).
  - **`build.sh --commit <sha> --config before|after [--from-release <r>]`**
    1. Requires `terraform -chdir=infra/loadtest output -json registry`, otherwise fails with "Apply phase 1 first (deploy_compute=false)".
    2. `git archive` the commit.
    3. Build `app`, `proxy` and `pgbouncer` from the unchanged `infra/app` Dockerfiles for `linux/amd64`, or copy them by digest from pilot ECR.
    4. Render `nginx.conf` with `pgbouncer.py render_nginx` and compute its SHA-256 with `nginx_sha256`.
    5. Build **Proxyfile** (`FROM <proxy>`, `COPY nginx.conf`, `LABEL eb.loadtest.nginx.sha256=<sha>`, `RUN nginx -t`). Then:
       - run `docker run --rm --entrypoint cat <image> /etc/nginx/nginx.conf`;
       - hash the output;
       - abort with "nginx config in image does not match render" if it differs.
    6. Build **Pgbouncerfile** (`FROM <pgbouncer>` plus the stand `pgbouncer.py`) and **Seedfile** (from stand-seed, with `APP_IMAGE`).
    7. Mirror the k6 1.4.0 browser image, a pinned aws-cli and ADOT v0.51.0. Check `docker run --rm --entrypoint timeout <img> 1 true` for the k6, app and seed images.
    8. Push, read the digests back with `ecr describe-images`, and write through `pgbouncer.py record_config`:
       - `loadtest/private/stand/images.auto.tfvars.json` with the seven digests;
       - `loadtest/private/stand/tuning.auto.tfvars.json` with `tuning_config` and `pool_*`;
       - `loadtest/private/stand/images.json` with `{commit, configs: {<config>: {digests, proxyDigest, nginx, nginxSha256, pool, tuningSha256}}}`, merged.
    9. Print the phase-3 apply command with both var-files.
  - **`nginx.conf.tmpl`**: `infra/app/nginx.conf` with placeholders for the `nginx` section. `marker` adds `add_header X-Earsburning-Loadtest "fixtures" always;` at server level.
  - **Tuning files**
    - `tuning/before.json`: `{"nginx": {production values, "marker": true}, "pool": {"max_client_conn": 100, "default_pool_size": 8, "reserve_pool_size": 0, "min_pool_size": 0}}`.
    - `after.json` starts identical.
  - **Stand `pgbouncer.py`**
    - Same rendering as production (SCRAM `auth_file` from `PGPASSWORD`, `verify-full`, transaction mode), with validated `POOL_*` values. A value of 0 omits the reserve or minimum line.
    - Logs `eb-loadtest pool config=<EB_TUNING_CONFIG> max_client_conn=<v> default_pool_size=<v> reserve_pool_size=<v> min_pool_size=<v>` before `exec`, without the password.
    - Exposes `render`, `render_nginx(template, values)`, `nginx_sha256(text)`, `tfvars(tuning, config)` and `record_config(images_json_path, config, commit, digests, tuning_path, rendered_nginx)`.
    - `record_config` writes the entry, and refuses if `digests.proxy_stand_digest` is missing or if `nginx_sha256(rendered_nginx)` differs from the label hash passed in.
- **Files:** `infra/loadtest/images/build.sh`, `infra/loadtest/images/nginx.conf.tmpl`, `infra/loadtest/images/pgbouncer.py`, `infra/loadtest/images/Proxyfile`, `infra/loadtest/images/Pgbouncerfile`, `infra/loadtest/tuning/before.json`, `infra/loadtest/tuning/after.json`, `infra/loadtest/tests/test_images.py`
- **Depends:** stand-seed
- **Criteria:** 8, 9, 10
- **Tests:**
  - The `before` render with `marker:false` equals `infra/app/nginx.conf` byte for byte. With `marker:true` the marker line is the only difference.
  - The default PgBouncer render equals production's output.
  - `tfvars` matches the `pool` section.
  - `record_config` writes `proxyDigest`, `nginx`, `nginxSha256` and `tuningSha256` correctly, merges `before` and `after` entries, and refuses a hash mismatch or a missing digest.
  - The startup log line has no password.
  - Invalid `POOL_*` values exit with an error.
  - `bash -n build.sh` passes.

### suite-sharding
- **Goal:** Shards, role-specific entry points, TLS and early-abort control. Legacy behavior is unchanged (plan: Suite).
  - **`lib/plan.js`**
    - `plan()` adds `shard`, `shards`, `role` (default `hybrid`), `abortOnFail` (from `EARLY_ABORT`, which must be `0` or `1`, default 1) and `tlsInsecure`.
    - `tlsInsecure` comes from `TLS_INSECURE=1`. If the origin is not allowed, it throws "TLS_INSECURE requires an https *.elb.amazonaws.com origin".
    - `SHARD` must match `^[1-9]\d*/[1-9]\d*$` with i ≤ n, otherwise it throws `SHARD must be i/n with 1 ≤ i ≤ n`. A bad `ROLE` or `EARLY_ABORT` throws.
    - Exact floor-plus-remainder split of protocol starts across shards. `browserVus` is 0 for the protocol role and protocol VUs are 0 for the browser role.
    - Export `tlsInsecureAllowed(origin)`.
  - **`lib/options.js`** (new, pure): `protocolScenario(load)`, `protocolThresholds(load)`, `browserScenario(load)`, `browserThresholds(origin)`, `entryOptions(load, origin, summaryTrendStats)` and `preflightFlags(role)`.
    - `protocolThresholds` keeps `http_req_failed` `rate<0.05` with `abortOnFail: load.abortOnFail` and `delayAbortEval: '15s'`, plus the existing thresholds.
    - `entryOptions` includes only the scenarios and thresholds for `load.role`, plus `insecureSkipTLSVerify: load.tlsInsecure`.
    - `preflightFlags(role)` returns `{protocol: role !== 'browser', browser: role !== 'protocol'}`.
  - **`protocol.js`**: options from `entryOptions` with the role forced to protocol. Tag samples with `shard`.
  - **`browser.js`**: options from `entryOptions` with the role forced to browser. `ignoreHTTPSErrors: load.tlsInsecure`. Click the first visible `a[href="/login"]`.
  - **`hybrid.js`**: `options = entryOptions(load, origin, summaryTrendStats)` and `setup()` calls `preflight(flags.protocol, flags.browser)`, re-exporting `protocol` and `journey`.
  - **`lib/runtime.js`**
    - The token requirement is per shard.
    - Browser credentials are required only when `browser` is true.
    - The domain rejection and the marker check are unchanged.
- **Files:** `loadtest/lib/plan.js`, `loadtest/lib/options.js`, `loadtest/lib/runtime.js`, `loadtest/protocol.js`, `loadtest/browser.js`, `loadtest/hybrid.js`, `loadtest/stand/plan.test.mjs`, `loadtest/stand/options.test.mjs`
- **Depends:** none
- **Criteria:** 19, 20, 23
- **Tests:**
  - `plan.test.mjs`: exact shard sums; legacy output unchanged for all tiers; invalid `SHARD`, `ROLE`, `EARLY_ABORT` and `TLS_INSECURE` combinations throw; earsburning.app and its subdomains are rejected.
  - `options.test.mjs`:
    - the `protocol` role gives only the protocol scenario, `insecureSkipTLSVerify` true and preflight `{protocol: true, browser: false}`;
    - the `browser` role gives only the browser scenario and preflight `{false, true}`;
    - `hybrid` gives both;
    - `EARLY_ABORT=0` gives `abortOnFail: false`, and the default is true.

### runner-budget
- **Goal:** The ledger with a worst-case fixed reservation and per-launch reservations (plan: Budget ledger).
  - **`infra/loadtest/pricing.json`**
    - Upper bounds for `eu-central-1`:
      - Fargate on-demand and Spot per vCPU-hour, GB-hour and ephemeral storage;
      - RDS per class-hour and gp3 GB-month;
      - ALB hour and LCU-hour, plus `albLcuAllowancePerHour`;
      - endpoint AZ-hour;
      - DNS Firewall;
      - Container Insights per task-hour;
      - Logs per GB;
      - `GetMetricData` and `GetMetricWidgetImage`;
      - S3, ECR and Secrets Manager;
      - Budgets per day;
      - Lambda and Scheduler.
    - Allowances `postFinalAllowanceUsd`, `teardownAllowanceUsd` and `startupSeconds`.
    - A `source` URL for each value, and `verifiedAt` (null until the operator verifies).
  - **`loadtest/stand/budget.mjs`** exports:
    - `initLedger(path, stand)`: refuses if `fixedReservation` is above the cap, then writes atomically with mode 0600.
    - `readLedger(path)`.
    - `fixedReservation(stand, pricing)`: the sum of
      - (RDS class-hour + ALB hour + LCU allowance + `endpointCount × azCount` endpoint-hours + DNS Firewall + **`appMaxTasks` × (app vCPU and GB hour) + `appMaxTasks` × Container Insights**) × `lifetimeHours`;
      - storage after a reap × (`finalCleanupHours` + 12);
      - `postFinalAllowanceUsd`;
      - `teardownAllowanceUsd`.
    - `estimateAttempt(kind, params, stand, pricing)`:
      - one-off kinds (`migrate`, `seed`, `indexes`, `inventory`) take `{tasks, maxSeconds}` and cost tasks × one-off size × (`maxSeconds` + 30 + `startupSeconds`) plus logs;
      - `tier` takes `{plan, shards, startDelaySeconds, maxSeconds}` and covers generator tasks × size × (`startDelaySeconds` + `maxSeconds` + 30 + `startupSeconds`), plus the request-based LCU and logs, plus API calls. It has **no app-capacity part**.
    - `reserveWithinCap(path, pricing, entry, capUsd = 60)`: `entry` is `{id, kind, tier?, config?, attempt, estimateUsd, startedAt}`. If allowed, it saves the entry with status `reserved` atomically before returning `{allowed, reservedUsd, remainingUsd}`. If refused, it saves nothing.
    - `settle(path, id, {status, measuredUsd?})`, with status `done`, `breach`, `interrupted`, `crashed` or `failed`.
    - `notRunReason(tier)` returns `Not run: budget cap reached after <tier>`.
  - Invalid numbers throw `TypeError`. If `verifiedAt` is null, it throws "Verify pricing.json first".
- **Files:** `loadtest/stand/budget.mjs`, `infra/loadtest/pricing.json`, `loadtest/stand/budget.test.mjs`
- **Depends:** none
- **Criteria:** 21, 22, 30
- **Tests:**
  - `fixedReservation` scales linearly with `appMaxTasks × lifetimeHours`.
  - Missed teardown: maximum app tasks for the whole lifetime, stopped at expiry, plus storage until the backup final cleanup, stays within the fixed reservation.
  - A tier estimate does not change when `appMaxTasks` changes.
  - `initLedger` refuses a fixed reservation above the cap.
  - `reserveWithinCap` allows exactly $60.00 and refuses $60.01. The entry is in the file before the call returns, and a refused entry is not saved.
  - Each of the five kinds has a positive estimate that includes the 30 s kill-after.
  - A `crashed` entry still counts.
  - Bad inputs throw and an unverified price file throws.

### runner-collect
- **Goal:** AWS access, verification of every serving task, digest-bound effective configuration and evidence (plan: Collect).
  - **`loadtest/stand/aws.mjs`**: `aws(args, {json = true, secret = []})` runs `execFile`, rejects with a single-line message, redacts secrets, and accepts a test runner through `setRunner(fn)`.
  - **`loadtest/stand/collect.mjs`** exports:
    - `verifyConfig({outputs, imagesJson, tuningFile, config, timeoutSeconds = 900, pollSeconds = 15})`
      1. **Expected values**
         - The `config` entry must exist in `imagesJson`.
         - The SHA-256 of the current `tuningFile` must equal `tuningSha256`, otherwise a mismatch on `tuning`.
         - The expected values are `proxyDigest`, `nginx`, `nginxSha256` and `pool`.
      2. **Convergence.** Poll `ecs describe-services` until:
         - there is exactly one deployment;
         - its `rolloutState` is `COMPLETED`;
         - `runningCount == desiredCount`;
         - `pendingCount == 0`.

         At timeout it returns `ok:false` with a `convergence` mismatch.
      3. **Every serving task**: `ecs list-tasks --service-name <svc> --desired-status RUNNING` with paging, then `describe-tasks`. Each task must:
         - have `taskDefinitionArn` equal to the deployment's;
         - have a `proxy` container whose `imageDigest` equals `proxyDigest`;
         - have a task definition (`describe-task-definition`, cached) whose `POOL_*` and `EB_TUNING_CONFIG` equal `pool` and `config`;
         - have a first line in `logs get-log-events --log-group-name /eb-loadtest/app --log-stream-name pgbouncer/pgbouncer/<taskId> --start-from-head` matching `eb-loadtest pool config=` and parsing to exactly `config` and `pool`. A missing line is a mismatch.
      4. Returns `{ok, effective: {config, proxyDigest, nginx, nginxSha256, pool, tasks: [{taskId, proxyDigest, pool, loggedPool}], verified: ok}, mismatches: [{taskId?, field, expected, actual}]}`.
    - `collectTier({outputs, window: {start, holdStart, holdEnd, end}, dir, shardTaskArns, effective, indexInventory})`
      - CloudWatch `get-metric-data` (60 s) for the hold and full windows: RDS CPU and connections; ECS service RunningTaskCount, CPU and memory; generator per-task CPU, memory and network; ALB counts, 4xx/5xx and response time; SQS.
      - PgBouncer `stats:` peak wait and transactions per second.
      - Widget PNGs to `dir/images/`.
      - X-Ray JSON to `dir/traces/`.
      - Configuration snapshot: describe calls, `images.json`, `effective` (it throws unless `verified` and `nginx`/`nginxSha256`/`pool`/`proxyDigest` are present), `indexInventory` (it throws if missing) and overrides.
      - Returns `{infra: {dbCpuPeak, dbConnPeak, ecsTasksPeak, pgbouncerWaitUsPeak, generator: [...], intervalSeconds}, configSnapshot, images, traces}`.
- **Files:** `loadtest/stand/aws.mjs`, `loadtest/stand/collect.mjs`, `loadtest/stand/collect.test.mjs`
- **Depends:** none
- **Criteria:** 24, 25, 26, 30
- **Tests:** with a stubbed runner, `verifyConfig`:
  - passes for a settled deployment with three matching tasks and returns `effective.nginx` and `nginxSha256` from the digest-bound record;
  - fails with two deployments (Before and After mixed);
  - fails when `rolloutState` is `IN_PROGRESS` until timeout;
  - fails when one task has an old proxy digest;
  - fails when one task has a different task definition;
  - fails when one task's pgbouncer log has no startup line;
  - fails when one logged pool value differs;
  - fails when the tuning file was edited after the build.

  `collectTier`:
  - windows and peaks are correct;
  - PNGs are written;
  - the snapshot requires a verified `effective` with nginx values and an inventory;
  - single-line rejection with secrets redacted.

### runner-summarize
- **Goal:** Aggregate classification from the data (plan: Summarize).
  - **`loadtest/stand/summarize.mjs`** exports `summarizeK6(files, window, origin)`, returning `{protocol: {samples, rps, p50, p95, p99, errorPct, dropped, sessionErrorPct, coverage}, vitals: {lcp, fcp, inp: {p95, n}}, journeyErrorPct, shardsComplete}`.
    - Streams gzipped JSON from all shards and keeps `scenario=protocol` within `[holdStart, holdEnd)`, with inclusive percentiles.
    - `dropped` sums `dropped_iterations`. `coverage` is actual starts divided by planned starts.
    - Vitals use `url=<origin>/feed`, and `n=0` gives `p95: null`.
  - **`classify(summary)`** returns `'breach'` when any of these holds, otherwise `'ok'`. It does not depend on the k6 exit code.
    - error % ≥ 5;
    - p95 ≥ 2,000 ms;
    - dropped > 0;
    - session errors ≥ 5%;
    - journey errors ≥ 5%;
    - LCP ≥ 4,000, FCP ≥ 3,000 or INP ≥ 500 when `n > 0`.
  - **`saturated(infra, appMaxTasks)`**: DB CPU ≥ 90, peak tasks ≥ the maximum, or wait > 100,000 µs. The constants are exported.
  - **`tuningTarget(results)`**: the first tier in order that is a breach or saturated, otherwise null.
- **Files:** `loadtest/stand/summarize.mjs`, `loadtest/stand/summarize.test.mjs`
- **Depends:** none
- **Criteria:** 20, 24, 27, 34, 30
- **Tests:**
  - A throttled fixture with 40% 429s across the full hold window gives complete metrics and a breach.
  - Window filtering and inclusive percentiles.
  - Zero vitals give `n: 0` and `p95: null`.
  - The boundary of every rule.
  - `tuningTarget` picks the first offending tier and returns null when there is none.

### runner-report
- **Goal:** Render only from complete, verified artifacts (plan: Report).
  - **`loadtest/stand/report.mjs`** exports `render(results, {tiersConfig, run, inventories})`, returning `{table, configTable, beforeAfterTable, limitations, cost}`.
    - **Seven-row table**: the existing `REPORT.md` columns. Cells hold measured values, `no samples (0)`, or `Not run: budget cap reached after <tier>` linked to the last real tier's section.
    - **Configuration table** per tier: commit, digests, sizes, min/max/peak tasks, DB class, **effective nginx values and `nginxSha256` and proxy digest from `configSnapshot.effective`**, effective pool values, the number of verified tasks, index names from `indexInventory`, seed count, shards and generator sizes, overrides, attempts.
    - **Before/After table**: the target tier's before and after metrics. For each key, `effective.nginx` and `effective.pool` values are compared between the before and after results, and every changed key is listed as `key: before → after (stand only)`. Index differences between the before inventory and `after-indexes` are listed as "stand only". Each has a line recommending a separate production Issue.
    - **Limitations**: no third-party calls or egress, with collection failing fast; stand-only tuning; production DB class; autoscaling lag; coverage below 100%; Spot interruptions; final cleanup deletes the data.
    - **Cost**: measured per attempt and the reconciled total. It throws above 60.
    - Throws `Incomplete artifacts for <tier>: <field>` when:
      - the metrics are missing;
      - `configSnapshot.indexInventory` is missing;
      - `configSnapshot.effective` is missing, unverified, or lacks `nginx`, `nginxSha256`, `pool` or `proxyDigest`;
      - for Before/After, either side's effective configuration or the `after-indexes` inventory is missing.

      It never prints `Pending`.
  - **`publish(results, run)`** copies PNGs to `loadtest/evidence/<run>/<tier>/` and returns links relative to `docs/load-testing/` (`../../loadtest/evidence/...`).
- **Files:** `loadtest/stand/report.mjs`, `loadtest/stand/report.test.mjs`
- **Depends:** runner-summarize
- **Criteria:** 33, 34, 35, 36, 37, 38, 30
- **Tests:**
  - All three cell kinds render.
  - With before `app_rate 10r/s`, `app_burst 60`, `default_pool_size 8` and after `50r/s`, `200`, `20`, the Before/After table shows exactly those three changes marked "stand only", plus the index difference.
  - The configuration table shows the nginx values and hash.
  - A missing `effective.nginx`, an unverified `effective`, a missing inventory, or a missing `after-indexes` inventory each throw.
  - The output never contains `Pending`.
  - A total above 60 throws.
  - `publish` writes only under `loadtest/evidence/` and links resolve.

### runner-cli
- **Goal:** The runner, with every launch reserved and exact one-off commands (plan: Runner). It reads `terraform -chdir=infra/loadtest output -json`, and its private state lives in `loadtest/private/stand/`.
  - **`oneoffCommand(kind, maxSeconds, args)`**
    - `maxSeconds` must be an integer between 60 and 14,400, otherwise it throws `RangeError("maxSeconds must be an integer from 60 to 14400")`.
    - Returns `[String(maxSeconds), "python", "-B", "-m", module, ...fixed, ...args]`:
      - `migrate` → `discover.migrate`;
      - `seed` → `loadtest.stand.seed`;
      - `indexes` → `loadtest.stand.seed --apply-indexes`;
      - `inventory` → `loadtest.stand.seed --inventory`.
    - `args` allows only `--offset <int>`, `--count <int>`, `--browser <int>`, `--bucket <name>`, `--run <id>` and `--label <[A-Za-z0-9_-]+>`. Anything else throws.
    - Default timeouts: migrate 900, seed 2,400, indexes 1,800, inventory 300.
  - **`launch(kind, params)`**, the only caller of `ecs run-task`:
    1. `estimateAttempt`, using the same `maxSeconds`.
    2. `reserveWithinCap`. A refusal throws `BudgetRefused`.
    3. `run-task`: one-off tasks get `overrides.containerOverrides[0] = {name: kind, command: oneoffCommand(...)}`; tier shards get environment overrides including `MAX_SECONDS`, which must be an integer.
    4. Wait for the task to stop.
    5. `settle`.

    A tier launch reserves once for all its shard tasks before the first `run-task`. Reruns reserve again.
  - **Commands**
    - `init`: `initLedger` from the `stand_config` output.
    - `plan [--tier T]`: offline. Shards are `ceil(protocolVus / VUS_PER_SHARD)`, with `VUS_PER_SHARD` defaulting to 2,000 and capped by `generatorMaxTasks − 1`. Prints the fixed reservation and every attempt estimate (migrate, seed, 7 × (inventory + tier), indexes, inventory, tuning tier) with the total against $60.
    - `seed`
      1. Launch `migrate`.
      2. Launch the parallel `seed` tasks for 13,200 sessions and 8 browser accounts.
      3. Merge the fragments in memory.
      4. Write the slices to `s3://<b>/<run>/tokens/<tier>/<shard>.json`, with browser accounts only in the browser slice.
      5. Upload the suite (`hybrid.js`, `protocol.js`, `browser.js`, `lib/`, `tiers.json`) to `s3://<b>/<run>/suite/`.
    - `tier <T> [--config before|after]`
      1. Exit 4 if the stand has expired.
      2. `verifyConfig` with `tuning/<config>.json`. If it is not ok, print the mismatches (no secrets) and exit 6 **before any launch**.
      3. Launch `inventory` with the label `<T>-<config>`.
      4. Launch the tier: N protocol shards and 1 browser task with a common `START_AT` (now + 180 s), `BASE_URL=<alb_url>`, `TLS_INSECURE=1`, `EARLY_ABORT=0` and `MAX_SECONDS`.
      5. A Spot interruption gives one rerun through `launch`. A late start beyond 30 s marks the tier coverage-degraded.
      6. Download, then `summarizeK6`, `collectTier` with `effective` and the inventory, and `classify`. Continue on a breach.
      7. Write the result.

      On `BudgetRefused`, write `not_run` for this tier and every later one and exit 3.
    - `all [--config before]`: the tiers in order.
    - `tune`: prints the steps for `tuningTarget`. With `--confirm-applied`:
      1. `verifyConfig('after')`, exiting 6 on failure;
      2. launch `indexes`;
      3. launch `inventory` with the label `after-indexes`;
      4. run `tier <target> --config after`.
    - `report [--publish]`, `ledger [--measured <id>:<usd>]`, and `reap`, which invokes `reaper_function` with `{"mode":"reap","reason":"runner"}`.
  - On an unhandled error or SIGINT, mark open reservations `crashed` and invoke `reap`.
  - Exit codes: 0, 2 usage, 3 budget, 4 expired, 5 AWS failure (partial results kept), 6 configuration not verified. It never prints tokens or passwords.
- **Files:** `loadtest/stand/run.mjs`, `loadtest/stand/run.test.mjs`
- **Depends:** suite-sharding, runner-budget, runner-collect, runner-summarize, runner-report
- **Criteria:** 18, 19, 20, 21, 27, 28, 30
- **Tests:** with stubbed exec and AWS:
  - **Exact command:** `oneoffCommand('inventory', 300, ['--label', '1K-before', '--bucket', 'b', '--run', 'r'])` deep-equals `["300","python","-B","-m","loadtest.stand.seed","--inventory","--label","1K-before","--bucket","b","--run","r"]`. The other three kinds are checked the same way.
  - The values 59, 14,401, `"300"`, 1.5 and an unknown flag each throw.
  - The stubbed `run-task` gets the same array as `containerOverrides[0].command`, and the reserved estimate covers `maxSeconds + 30 + startupSeconds`.
  - For every kind, the ledger holds a `reserved` entry before `run-task`.
  - `all` runs the tiers in order, with shards sharing `START_AT` and `EARLY_ABORT=0`.
  - A breach with complete data continues to the next tier.
  - A refusal gives `not_run` for the tier and every later one, and exit 3.
  - **A `verifyConfig` mismatch gives exit 6, and `run-task` is never called.**
  - Expiry gives exit 4, and a crash marks the reservation `crashed` and calls `reap`.
  - `tune --confirm-applied` runs, in order: verify, `indexes`, `inventory` with `after-indexes`, then the tier with `after`.

### operator-docs
- **Goal:** The checklist and the report method.
  - **`infra/loadtest/README.md`**: the ordered checklist, each step with its exact command and expected output:
    1. Check the account and region with `aws sts get-caller-identity` and `eu-central-1`.
    2. Check the Fargate On-Demand and Spot vCPU quotas and request increases sized from `run.mjs plan`.
    3. Activate the `Stand` cost allocation tag at least 24 h before.
    4. Verify `pricing.json` and set `verifiedAt`.
    5. Run `run.mjs plan`: the total, including maximum app capacity for the whole lifetime, must be at most $60. Otherwise lower `app_max_tasks` or `stand_lifetime_hours`.
    6. **Phase 1**: `terraform init` and `apply -var deploy_compute=false -var budget_alert_email=...`. Confirm `registry` and `stand_config` (`expiresAt`, `finalCleanupAt`) and the SNS email subscription.
    7. Run `run.mjs init`.
    8. **Phase 2**: `images/build.sh --commit <sha> --config before`. The expected output includes the in-image nginx hash check.
    9. **Phase 3**: `apply -var deploy_compute=true -var-file=loadtest/private/stand/images.auto.tfvars.json -var-file=loadtest/private/stand/tuning.auto.tfvars.json`.
    10. Run `run.mjs seed`.
    11. Rehearse on 1K with a small `ARRIVAL_RATE`.
    12. Run `run.mjs all`. It waits for the deployment to settle and checks every serving task before each tier.
    13. Take the manual X-Ray trace-map and trace screenshots for each tier into `loadtest/evidence/<run>/<tier>/`.
    14. Run the tuning cycle:
        1. edit `tuning/after.json` (nginx and pool);
        2. run `build.sh --config after`;
        3. run the phase-3 apply with both newly written var-files;
        4. run `run.mjs tune --confirm-applied`.
    15. Finish before `expiresAt`. After `finalCleanupAt` the data is deleted automatically.
    16. Run `teardown.sh`, which must exit 0.
    17. At least 24 h later, reconcile with Cost Explorer for the stand tag and record it with `ledger --measured`.
    18. Run `report --publish`, paste the fragments and hand back the artifacts.
    - It also documents what the reaper and final cleanup do and the rule that no value is invented.
  - **`loadtest/README.md`**: a cloud stand section with `SHARD`, `ROLE`, `TLS_INSECURE` and `EARLY_ABORT`, and a link to the checklist. The local instructions stay unchanged.
  - **`docs/load-testing/REPORT.md`**
    - A "Cloud stand (#287)" section with the method: sharding, hold windows, breach and saturation rules, verification of every serving task and the digest-bound nginx configuration, the index inventory, the worst-case ledger, reap and final cleanup, Not-run rules, the tuning cycle.
    - The limitations.
    - Headed slots for configuration, screenshots (links under `loadtest/evidence/`), Before/After and cost.
    - The seven cloud rows stay `Pending` with no measured values. The local sections stay unchanged.
- **Files:** `infra/loadtest/README.md`, `loadtest/README.md`, `docs/load-testing/REPORT.md`
- **Depends:** tf-compute, stand-lifecycle, stand-images, stand-seed, runner-cli
- **Criteria:** 31, 32, 35, 37
- **Tests:** none. Review checks that every step has a command and its expected output, that the phase and tuning order is right, and that `REPORT.md` contains no measured cloud values.
