UI: none

### Approach

The stand lives in a new Terraform root, `infra/loadtest/`, in `eu-central-1`. It has no internet route and is deployed in three phases:

1. **Foundation**: `deploy_compute=false`. Creates the network, ECR, database, queue, bucket, budget, reaper, schedules and the `stand_config` output.
2. **Publish**: `infra/loadtest/images/build.sh` builds the same-commit production images and the derived images for one tuning configuration. It checks the configuration inside the built image, pushes, and writes the digest and tuning var-files and a digest-bound record of the configuration.
3. **Compute**: `deploy_compute=true` with both var-files.

A Node 22 runner under `loadtest/stand/` works from the operator's machine through the AWS CLI:
- it saves a budget reservation within the $60 cap before every task it launches;
- before each tier it waits for the deployment to settle and checks every serving task's configuration, then records the index inventory;
- it runs sharded k6 on Fargate Spot, collects evidence and renders report fragments.

A reaper Lambda in the stand limits cost no matter what the runner or operator does:
- at expiry it stops hourly charges;
- at final cleanup, well before AWS would restart a stopped RDS on day 7, it deletes everything left that costs money.

`docs/load-testing/REPORT.md` gets the method. Measured cells stay `Pending` until the owner supplies artifacts, so the PR uses `Refs #287`.

#### Stand (`infra/loadtest/`)

##### State and providers

- Backend: the existing state bucket with key `loadtest/terraform.tfstate`. No reads of other roots.
- Providers: `aws` 6.75.0, `archive` 2.7.1, plus pinned `tls`, `random` and `time`.
- `default_tags`: `Project=earsburning`, `Issue=287`, `Stage=loadtest`, `Stand=eb-loadtest`.

##### Variables and phase gate

| Variable | Default | Rule |
| --- | --- | --- |
| `deploy_compute` | false | — |
| Seven `*_digest` variables | null | Must match `^sha256:[a-f0-9]{64}$` when set. A cross-variable validation rejects `deploy_compute=true` while any is null. |
| `tuning_config` | `before` | One of `before` or `after` |
| `pool_max_client_conn`, `pool_default_size`, `pool_reserve_size`, `pool_min_size` | 100 / 8 / 0 / 0 (production) | Validated bounds |
| `vpc_cidr` | `172.20.0.0/16` | Inside `172.16.0.0/12` |
| `app_min_tasks`, `app_max_tasks` | — | Maximum at most 60 |
| App task and container sizes | Production values | — |
| `generator_max_tasks` | — | Validated maximum |
| Protocol, browser and one-off sizes | 4096/8192, 2048/8192, 512/1024 | — |
| `db_instance_class` | `db.t4g.micro` | — |
| `budget_usd` | 60 | At most 60 |
| `budget_alert_email` | — | — |
| `stand_lifetime_hours` | 8 | At most 24 |
| `final_cleanup_hours` | 24 | At most 48 |

Output `stand_config`:

```js
{ createdAt, expiresAt, finalCleanupAt, lifetimeHours, finalCleanupHours, appMinTasks, appMaxTasks,
  generatorMaxTasks, dbInstanceClass, azCount, endpointCount,
  sizes: { appTaskCpu, appTaskMemory, protocolCpu, protocolMemory, browserCpu, browserMemory, oneoffCpu, oneoffMemory } }
```

##### Foundation

**Network**
- A VPC and two private subnets, with no internet gateway or NAT.
- Interface endpoints `ecr.api`, `ecr.dkr`, `logs`, `monitoring`, `xray`, `sqs`, `secretsmanager` and `sts`, plus an S3 gateway endpoint.
- A DNS Firewall that allows `*.amazonaws.com` and internal names and answers NXDOMAIN for everything else.
- Security groups `app`, `alb`, `generator`, `oneoff`, `db` and `endpoints`. `db` ingress on 5432 only from `app` and `oneoff`.

**Data**
- RDS PostgreSQL 17 `eb-loadtest` with `ca_cert_identifier=rds-ca-rsa2048-g1`, private, encrypted, no deletion protection, final snapshot skipped, backup retention 0.
- Secret `eb-loadtest/db` with recovery window 0.
- An SQS queue.
- A bucket with SSE-S3, public access blocked and `force_destroy`. The bucket is not versioned, but cleanup still handles versions.

**Registry**
- ECR repositories `eb-loadtest/*` with `force_delete`.
- `time_static` for `created_at`. `expires_at` and `final_cleanup_at` are derived from it.

##### Lifecycle

**Budget**
- `aws_budgets_budget` named `eb-loadtest`, limit `budget_usd`, filtered by `user:Stand$eb-loadtest`.
- Email alerts at 50%, 80% and 100% actual spend and at 100% forecast. The 100% actual and forecast alerts also go to the SNS topic `eb-loadtest-reaper`.

**Reaper Lambda** (Python 3.13, outside the VPC, idempotent; a missing resource counts as success).
- **`reap` mode**, triggered by `expiry`, `budget` or `runner`. It:
  1. sets the app scalable target to min 0 and max 0, and the desired count to 0;
  2. stops every task in the cluster;
  3. deletes the stand ALB;
  4. deletes the interface endpoints;
  5. stops RDS.
- **`final` mode** runs every `reap` action, then:
  1. deletes RDS with `SkipFinalSnapshot` and `DeleteAutomatedBackups`, and any manual snapshots `eb-loadtest*`;
  2. force-deletes the secret;
  3. empties the bucket by paging `ListObjectVersions` and deleting every version and delete marker in batches of 1,000;
  4. deletes all images in the stand ECR repositories;
  5. deletes the `/eb-loadtest/*` log groups, except the reaper's own;
  6. deletes the `eb-loadtest` budget.
- **S3 permissions**: `s3:ListBucket` and `s3:ListBucketVersions` on the bucket ARN, and `s3:DeleteObject` and `s3:DeleteObjectVersion` on `<bucket ARN>/*`.

**Triggers**
- An `aws_scheduler_schedule` at `expires_at` with `{"mode":"reap","reason":"expiry"}`.
- Two final schedules with `{"mode":"final","reason":"final"}`: one at `final_cleanup_at = expires_at + final_cleanup_hours`, and a backup 12 h later.
- Each schedule has a retry policy of 24 h maximum event age and 185 attempts.
- The latest final run happens no later than 84 h after creation, before AWS restarts a stopped RDS on day 7.
- The SNS subscription triggers a budget reap.
- The runner can call `reap`.

**Teardown**
- `teardown.sh` empties the bucket, including every version, if it exists. It then runs `terraform destroy -auto-approve -var deploy_compute=false` with any var-files present, which tolerates resources already removed, and runs `check_teardown.sh`.
- `check_teardown.sh` checks the tagging API and runs explicit checks, retries once, and exits 1 if anything remains.

##### Compute

**Cluster**: ECS `eb-loadtest` with Container Insights, created even when `deploy_compute=false`.

**App task**: production topology and authentication, tagged `TuningConfig=<tuning_config>`.

| Container | Environment | Secrets |
| --- | --- | --- |
| `app` | `--sources hn`. `EB_DATABASE_URL=postgresql://discover@127.0.0.1:6432/discover?sslmode=disable`, `EB_MANAGED_SCHEMA=1`, `QUEUE_URL`, OTel | `PGPASSWORD` |
| `worker` | `-m discover.worker`, `EB_COLLECTION_SOURCES=hn` | `PGPASSWORD` |
| `pgbouncer` | Derived image. `DB_HOST`, `POOL_*` from `pool_*`, `EB_TUNING_CONFIG` | `PGPASSWORD` |
| `proxy-init`, `proxy` | Derived proxy image | none |
| ADOT | Config from `infra/pilot/observability.tf` | none |

- `PGPASSWORD` is only ever passed as an ECS secret.
- No environment variable or secret name matches `OPENROUTER|MONID|RESEND|EB_MODEL`.
- The pgbouncer log stream prefix is `pgbouncer`, so each task's stream is `pgbouncer/pgbouncer/<taskId>`.

**Service**
- An internal ALB with HTTPS using a self-signed certificate imported into ACM.
- Autoscaling as in `infra/pilot/app_scaling.tf`.
- A deployment circuit breaker without rollback, so a failed rollout stays visible as not converged.

**Generator**: `protocol` and `browser` task definitions on `FARGATE_SPOT`, with no DB secret.
1. `fetch` copies the suite and token slice from S3.
2. `k6` uses `sh -ec`. The script:
   - rejects a non-numeric `MAX_SECONDS` or `START_AT` with exit 64;
   - sleeps until `START_AT`;
   - runs `timeout --signal=TERM --kill-after=30s "$MAX_SECONDS" k6 run ...`;
   - writes the exit code.
3. `upload` copies the results to S3.

**One-off tasks** in security group `oneoff`, each with the `PGPASSWORD` secret and `DB_HOST`. The command is exec form with no shell:

```text
entryPoint = ["timeout", "--signal=TERM", "--kill-after=30s"]
command    = ["3600", "python", "-B", "-m", "<module>", <args...>]
```

The command is the default. The runner always overrides `command` with `oneoffCommand(kind, maxSeconds, args)`.

| Task | Image | Module and arguments |
| --- | --- | --- |
| `migrate` | app | `discover.migrate`, direct `verify-full` URL |
| `seed` | seed | `loadtest.stand.seed` |
| `indexes` | seed | `loadtest.stand.seed --apply-indexes` |
| `inventory` | seed | `loadtest.stand.seed --inventory` |

**Observability**: log groups `/eb-loadtest/*` with 1-day retention and the `eb-loadtest` dashboard.

#### Images and tuning (`infra/loadtest/images/build.sh`)

**Tuning files**: `tuning/before.json` and `tuning/after.json` share one shape:

```js
{ nginx: { app_rate, app_burst, auth_rate, auth_burst, worker_connections, marker },
  pool:  { max_client_conn, default_pool_size, reserve_pool_size, min_pool_size } }
```

`before.json` holds the production values, with `marker:true`.

**Steps** — `--commit <sha> --config before|after [--from-release <r>]`:
1. Requires the phase-1 output `registry`.
2. `git archive` the commit.
3. Build or copy `app`, `proxy` and `pgbouncer`.
4. Render `nginx.conf` from the `nginx` section and compute its SHA-256.
5. Build proxy-stand with `LABEL eb.loadtest.nginx.sha256=<sha>`, then confirm it:
   - read `/etc/nginx/nginx.conf` out of the built image with `docker run --rm --entrypoint cat <image>`;
   - its SHA-256 must equal the rendered one, or the build aborts;
   - `nginx -t` must pass.
6. Build pgbouncer-stand and the seed image.
7. Mirror k6, aws-cli and ADOT, and confirm that `timeout` exists in the k6 and Python images.
8. Push, read the pushed digests, and write:
   - `loadtest/private/stand/images.auto.tfvars.json` with the digests;
   - `loadtest/private/stand/tuning.auto.tfvars.json` with `tuning_config` and the `pool_*` values;
   - `loadtest/private/stand/images.json`:

     ```js
     { commit, configs: { <config>: { digests, proxyDigest, nginx, nginxSha256, pool, tuningSha256 } } }
     ```

     `tuningSha256` is the hash of the tuning file. The entries are merged across configurations.
9. Print the phase-3 apply command with both var-files.

**Stand PgBouncer**: renders the production config with `POOL_*` values and logs one non-secret startup line, `eb-loadtest pool config=<c> max_client_conn=… default_pool_size=… reserve_pool_size=… min_pool_size=…`.

#### Suite (`loadtest/`)

**`lib/plan.js`**
- Optional `SHARD=i/n`, `ROLE=protocol|browser|hybrid` and `EARLY_ABORT=0|1`.
- `tlsInsecure` from `TLS_INSECURE=1`, allowed only when `tlsInsecureAllowed(origin)`.
- Protocol starts split exactly across shards, and the per-shard values follow.
- Without the new variables, the output is unchanged.

**`lib/options.js`** (new, pure) exports:

```js
protocolScenario(load)
protocolThresholds(load)        // abortOnFail = load.abortOnFail
browserScenario(load)
browserThresholds(origin)
entryOptions(load, origin, summaryTrendStats)  // scenarios and thresholds for load.role, plus insecureSkipTLSVerify: load.tlsInsecure
preflightFlags(role)
```

**Entry points**
- `protocol.js` and `browser.js` take their options from it.
- `hybrid.js` exports `options = entryOptions(...)` and calls `preflight` with the role flags.
- `browser.js` sets `ignoreHTTPSErrors` and clicks `a[href="/login"]`.
- `runtime.js` checks tokens per shard and requires browser credentials only for the browser role.

#### Budget ledger (`loadtest/stand/budget.mjs`)

**Ledger file**: `loadtest/private/stand/ledger.json`, written atomically with mode 0600:

```js
{ stand: <stand_config>, entries: [{ id, kind, tier?, config?, attempt, status, estimateUsd, measuredUsd?, startedAt, endedAt? }] }
```

`run.mjs init` creates it from `stand_config`.

**Fixed reservation**: `fixedReservation(stand, pricing)` reserves the worst case independently of autoscaling. It is the sum of:
- hourly fixed costs × `lifetimeHours`, covering:
  - the RDS class;
  - the ALB with an LCU allowance;
  - endpoints × AZs;
  - the DNS Firewall;
  - **`appMaxTasks`** × app task size;
  - Container Insights for `appMaxTasks`;
- storage after a reap × (`finalCleanupHours` + 12 h): stopped RDS storage, S3, ECR, logs, secret, budget;
- `pricing.postFinalAllowanceUsd`;
- `pricing.teardownAllowanceUsd`.

The reaper stops every app task at expiry, so app capacity can never exceed this whatever autoscaling does.

**Attempt estimates**: `estimateAttempt(kind, params, stand, pricing)`.

| Kind | Estimate |
| --- | --- |
| `migrate`, `seed`, `indexes`, `inventory` | Tasks × one-off size × (`maxSeconds` + 30 s kill-after + `startupSeconds`), plus logs |
| `tier` | Generator tasks × size × (`startDelaySeconds` + `maxSeconds` + 30 + `startupSeconds`), plus request-based ALB LCU and logs from `plan`, plus metric, image and X-Ray API calls. No app capacity, because the fixed reservation already covers it. |

**Reserving**: `reserveWithinCap(path, pricing, entry, capUsd = 60)`.
- Reads the ledger and computes `ceil_cents(fixed + Σ(measured ?? estimate) + new)`.
- If that is within the cap, it saves the entry as `reserved` before returning. Otherwise nothing is saved.

Other functions: `settle`, `notRunReason`, `readLedger` and `initLedger`. `initLedger` refuses if the fixed reservation alone exceeds the cap.

Invalid numbers throw, and an unverified price file throws.

**Hard-cap argument**
- App capacity is reserved at its maximum for the whole lifetime and stops at expiry.
- Every task launch is reserved at a ceiling enforced by `timeout` with kill-after.
- Storage after expiry ends at final cleanup, before an RDS restart.
- So total spend stays at or below the reserved amount, which is at most $60.

#### Runner (`loadtest/stand/run.mjs`)

**`oneoffCommand(kind, maxSeconds, args)`**
- Validates `maxSeconds` as an integer between 60 and 14,400. Anything else throws `RangeError`.
- Returns `[String(maxSeconds), "python", "-B", "-m", module(kind), ...args]`, where `migrate` maps to `discover.migrate` and the other kinds to `loadtest.stand.seed`, with `--apply-indexes` or `--inventory` added.
- `args` must be strings from a fixed allowlist of flags with validated values.

**Launches**: a single `launch(kind, params)` handles every task:
1. Builds the estimate.
2. Calls `reserveWithinCap`. A refusal raises `BudgetRefused`.
3. Calls `ecs run-task` with `containerOverrides[].command = oneoffCommand(...)` for one-off tasks, or the generator environment for tiers.
4. Waits for the task to stop and settles the entry.

No other code path calls `run-task`.

**Commands**

| Command | What it does |
| --- | --- |
| `init` | Creates the ledger from `stand_config`. |
| `plan [--tier T]` | Offline. Prints the campaign total against $60. |
| `seed` | Launches `migrate`, then parallel `seed` tasks. Merges the fragments, writes slices and uploads the suite. |
| `tier <T> [--config before\|after]` | Runs one tier, described below. |
| `all [--config before]` | Runs 1K → 100K and continues after a breach. |
| `tune [--confirm-applied]` | The tuning cycle, described below. |
| `report [--publish]` | Renders the report fragments. |
| `ledger [--measured <id>:<usd>]` | Shows and reconciles the budget. |
| `reap` | Invokes the reaper. |

**`tier` steps**
1. Exit 4 if the stand has expired.
2. `verifyConfig(config)` must return verified, otherwise exit 6.
3. Launch `inventory` with the label `<tier>-<config>`.
4. Launch the tier: shards with a common `START_AT` and `EARLY_ABORT=0`.
5. A Spot interruption gives one rerun.
6. Download, then summarize, collect and classify.
7. Write the result.

On a budget refusal, the tier and every later one get `not_run`, and the command exits 3.

**`tune`**
- Prints the steps: edit `tuning/after.json`, run `build.sh --config after`, then the phase-3 apply with both var-files.
- With `--confirm-applied`:
  1. `verifyConfig('after')`;
  2. launch `indexes`;
  3. launch `inventory` with the label `after-indexes`;
  4. run the target tier with `after`.

**Crash handling**: on an unhandled error or SIGINT with open reservations, mark them `crashed` and invoke `reap`.

**Exit codes**: 0, 2 usage, 3 budget, 4 expired, 5 AWS failure, 6 configuration not verified.

#### Collect (`collect.mjs`)

**`verifyConfig({ outputs, imagesJson, tuningFile, config, timeoutSeconds = 900 })`**

1. **Expected configuration**
   - Read `images.json`'s entry for `config`.
   - Require the SHA-256 of the current `tuning/<config>.json` to equal the recorded `tuningSha256`. A tuning file edited after the build is a mismatch.
   - The expected values are `proxyDigest`, `nginx`, `nginxSha256` and `pool` from that entry.
2. **Convergence.** Poll `describe-services` until, or fail at timeout:
   - there is exactly one deployment;
   - its `rolloutState` is `COMPLETED`;
   - `runningCount == desiredCount`;
   - `pendingCount == 0`.
3. **Every serving task**: `list-tasks --service-name --desired-status RUNNING`, then `describe-tasks`. Each task must:
   - run the service's task definition ARN;
   - report a proxy container `imageDigest` equal to `proxyDigest`;
   - have a task definition whose `POOL_*` and `EB_TUNING_CONFIG` equal the expected `pool` and `config`;
   - have a log stream `pgbouncer/pgbouncer/<taskId>` whose first `eb-loadtest pool config=` line, read with `get-log-events --start-from-head`, has exactly the expected values.
4. **Result**:

   ```js
   { ok, effective: { config, proxyDigest, nginx, nginxSha256, pool, tasks: [{ taskId, proxyDigest, pool, loggedPool }], verified: ok },
     mismatches: [{ taskId?, field, expected, actual }] }
   ```

**`collectTier`** gathers CloudWatch metrics, PgBouncer stats, widget PNGs and X-Ray JSON. The configuration snapshot includes `effective` (required, verified) and `indexInventory` (required).

#### Seed and inventory (`seed.py`)

Connection URL: `postgresql://discover@$DB_HOST:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem`. The password reaches libpq only through `PGPASSWORD`, which ECS injects as a secret.

| Mode | Behavior |
| --- | --- |
| Seed | Sharded, mode 0600, upload to S3, no tokens printed. |
| `--apply-indexes` | Runs `indexes.sql`, which only contains `CREATE INDEX IF NOT EXISTS`. |
| `--inventory --label <l>` | Reads `pg_indexes` for schema `public`, sorted, and writes it to `s3://<b>/<run>/inventory/<l>.json`. |

#### Summarize, classify, report

**Summarize** (unchanged)
- Merges all shards and keeps the hold window.
- Computes inclusive percentiles, RPS, error %, dropped, session errors, coverage, vitals with `n`, and journey errors.

**`classify`**, **`saturated`** and **`tuningTarget`**: unchanged. Classification uses the data, not the exit code.

**Report**
- `render` requires for each run tier:
  - `configSnapshot.indexInventory`;
  - `configSnapshot.effective` with `verified: true` and `nginx`, `nginxSha256`, `pool` and `proxyDigest` present.
- The configuration table shows the effective nginx and pool values.
- The Before/After table compares `effective.nginx` and `effective.pool` between the before and after results, and the inventory differences between the before inventory and `after-indexes`. Each difference is marked "stand only".
- The rest is as before:
  - cell values are measured values, "no samples (0)" or "Not run…" with a link;
  - limitations and cost, throwing above 60;
  - incomplete artifacts throw;
  - `publish` writes to `loadtest/evidence/`.

### Files

| Path | Why |
| --- | --- |
| `infra/loadtest/versions.tf`, `variables.tf`, `network.tf`, `data.tf`, `registry.tf` | Foundation, phase gate, `stand_config` |
| `infra/loadtest/budget.tf`, `reaper.tf`, `reaper/reaper.py`, `teardown.sh`, `check_teardown.sh` | Budget, reap and final cleanup, teardown |
| `infra/loadtest/app.tf`, `observability.tf`, `generator.tf`, `outputs.tf` | Compute and one-off tasks |
| `infra/loadtest/images/*`, `infra/loadtest/tuning/*.json` | Images, in-image verification, digest-bound records |
| `infra/loadtest/pricing.json` | Price ceilings and allowances |
| `infra/loadtest/README.md` | Checklist |
| `infra/loadtest/tests/*` | Offline tests |
| `loadtest/lib/plan.js`, `lib/options.js`, `lib/runtime.js`, `protocol.js`, `browser.js`, `hybrid.js` | Sharding, roles, TLS, early abort |
| `loadtest/stand/*` | Runner, ledger, collect, summarize, report, seed, indexes, inventory |
| `loadtest/README.md`, `docs/load-testing/REPORT.md` | Documentation |

### Risks and edge cases

- **Production nginx limits** produce 429s. The hold window completes and the tier is a breach with data.
- **Autoscaling lag** and **`db.t4g.micro` saturation** are real results.
- **The fixed reservation at `appMaxTasks`** for the whole lifetime is conservative. If it plus the campaign exceeds $60, `init` or `plan` refuses, and the operator lowers `app_max_tasks` or `stand_lifetime_hours`.
- **A deployment that never settles** (failed rollout, circuit breaker) times out `verifyConfig` and blocks the tier with exit 6.
- **New tasks started by autoscaling during a tier** run the same verified task definition and digest. The snapshot records the verified set taken at launch time.
- **A Spot interruption** gets one rerun, reserved separately.
- **Final cleanup removes the data.** The checklist keeps the run within the stand's lifetime.
- **Scheduler failure** is covered by the retry policy and the backup schedule.
- **The ALB name and target groups** are recreated if a phase-3 apply runs after a reap.
- **Index creation without `CONCURRENTLY`** runs outside load windows.
- **`timeout`** must exist in both images. `build.sh` checks this.
- **No third-party calls, fast-failing collection, the self-signed key and tagging-index lag** are handled as before.

### Verification by criterion

| Criteria | How it is verified |
| --- | --- |
| 1, 2, 3, 8, 14 | `foundation.tftest.hcl` and `fmt`/`validate`. |
| 4 | `compute.tftest.hcl` (secret-only `PGPASSWORD`, generator has none) and `foundation.tftest.hcl` (`db` ingress). |
| 5, 6, 7, 12 | `compute.tftest.hcl`, including the exact one-off `entryPoint` and `command` and the generator's numeric validation. |
| 9, 10 | `test_images.py`, including the digest-bound record and the hash check. |
| 11 | `foundation.tftest.hcl`. |
| 13, 29 | `test_seed.py`. |
| 15 | `lifecycle.tftest.hcl`, including the reaper's S3 version permissions. |
| 16, 17 | `test_teardown.py`. `test_reaper.py` covers a missed teardown, including versioned objects and delete markers. |
| 21, 22 | `budget.test.mjs`, with worst-case app capacity in the fixed reservation. `run.test.mjs`, with a reservation before every `run-task` and exact one-off arguments. |
| 18, 19, 20 | `run.test.mjs`, `plan.test.mjs` and `options.test.mjs`. |
| 23 | `plan.test.mjs`. |
| 24–26 | `collect.test.mjs`, covering convergence, per-task verification and the digest-bound nginx values. |
| 27, 28, 34 | `summarize.test.mjs` and `run.test.mjs`. |
| 30 | All Node and Python tests run offline. |
| 31, 32 | Review. |
| 33, 35–38 | `report.test.mjs`, including nginx and pool Before/After from `effective`. |
