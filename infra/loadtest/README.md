# Cloud load-test stand

Issue #287. This root builds an isolated AWS stand in `eu-central-1`, runs the seven load tiers against the production image of one commit, and tears everything down. It has its own state, no internet route and a hard $60 budget for the stand and all its runs.

Run every command from the repository root in a Bash shell with Terraform 1.11+, Node 22, Python 3.13, Docker and the AWS CLI v2. Private files go under `loadtest/private/stand/`, which Git ignores. Never commit a session manifest, a credential, a ledger or a raw log.

The stand must finish inside its lifetime (`stand_lifetime_hours`, default 8). Plan the whole run, steps 7 to 16, for one sitting.

## Phases

| Phase | Terraform | What exists afterwards |
| --- | --- | --- |
| 1 Foundation | `deploy_compute=false` | Network, ECR, database, queue, bucket, budget, reaper, schedules, `stand_config` |
| 2 Publish | none | The seven images pushed by digest and two var-files |
| 3 Compute | `deploy_compute=true` with both var-files | Cluster service, load balancer, task definitions and the dashboard |

## Checklist

Do the steps in order. Stop at the first step whose output differs from the expected one.

1. **Check the account and region.**

   ```sh
   aws sts get-caller-identity
   aws configure get region
   ```

   Expected: the `Account` is the one you mean to spend in, and the region is `eu-central-1`. If the region differs, `export AWS_REGION=eu-central-1 AWS_DEFAULT_REGION=eu-central-1`. Do not continue on another account.

2. **Check the Fargate quotas and request increases.** Take the task counts from `app_max_tasks` and `generator_max_tasks` (defaults 6 and 16, or the values you will pass in step 6) and the sizes in `variables.tf`.

   ```sh
   aws service-quotas list-service-quotas --service-code fargate --region eu-central-1 \
     --query "Quotas[?contains(QuotaName, 'vCPU')].[QuotaName,Value]" --output table
   ```

   Expected: a row for On-Demand vCPU and a row for Spot vCPU. Each value must cover the maximum concurrent vCPU: the app at `app_max_tasks` plus the one-off tasks for On-Demand, and the generator shards plus the browser task for Spot. If a value is too low, request an increase:

   ```sh
   aws service-quotas request-service-quota-increase --service-code fargate \
     --quota-code <quota-code> --desired-value <vcpu>
   ```

   Expected: `RequestedQuota.Status` is `PENDING` or `CASE_OPENED`. Wait for approval before step 6.

3. **Activate the `Stand` cost allocation tag at least 24 hours before the run.** The budget filters on it.

   ```sh
   aws ce update-cost-allocation-tags-status --cost-allocation-tags-status TagKey=Stand,Status=Active
   aws ce list-cost-allocation-tags --tag-keys Stand
   ```

   Expected: the first command returns `Errors: []`. The second shows `Status: Active`. AWS needs a resource to carry the tag before it lists the key, so if the key is not found yet, activate it in the Billing console after step 6 and expect the budget to track spend only from the activation time. Keep the 24-hour margin when you can.

4. **Verify `pricing.json`.** Compare each rate with its `source` URL and each usage allowance with the stand you will deploy. Then set `verifiedAt` to the verification date.

   ```sh
   node -e "const p=require('./infra/loadtest/pricing.json'); console.log(p.verifiedAt)"
   ```

   Expected: an ISO date, not `null`. Every runner command refuses to work while it is `null`.

5. **Plan the budget.** The plan reads `stand_config` from the phase-1 outputs, so run it after the first apply of step 6 and before step 7. It makes no AWS call and needs no network.

   ```sh
   node loadtest/stand/run.mjs plan
   ```

   Expected: `Fixed reservation: $…`, one line per task and tier, and `Total: $… of $60`. The total includes the plan line `rehearsal 1K at arrival rate 0.1` (pass `--arrival-rate <n>` to `plan` if you use a different rate in step 11) and the maximum app capacity for the whole lifetime. It must be at most $60, and the command exits 3 otherwise. If it is over, lower `app_max_tasks` or `stand_lifetime_hours`, repeat the phase-1 apply with the new `-var` values and plan again. Do not continue over $60.

6. **Phase 1: apply the foundation.**

   ```sh
   terraform -chdir=infra/loadtest init -backend-config="bucket=$STATE_BUCKET"
   terraform -chdir=infra/loadtest apply -var deploy_compute=false -var budget_alert_email=<operator email>
   terraform -chdir=infra/loadtest output registry
   terraform -chdir=infra/loadtest output stand_config
   ```

   `STATE_BUCKET` is the existing Terraform state bucket. Expected: `Apply complete`; `registry` lists the repositories `eb-loadtest/*`; `stand_config` shows `expiresAt` and `finalCleanupAt`. Run step 5 now. If it asks for lower limits, repeat this apply with `-var app_max_tasks=…` or `-var stand_lifetime_hours=…`, and keep the same values in step 9.

   AWS emails a subscription confirmation for the budget topic. Open it and confirm. Expected: the subscription page says `Subscription confirmed`. Without it the budget alert reaper never fires.

7. **Create the ledger and run id.**

   ```sh
   node loadtest/stand/run.mjs init
   ```

   Expected: `Ledger created for <run>`. It refuses when the fixed reservation alone exceeds $60. Keep the run id: it names the evidence folder.

8. **Phase 2: build and publish the Before images.** Use the commit of the production release under test.

   ```sh
   bash infra/loadtest/images/build.sh --commit <sha> --config before
   ```

   Expected: the nginx configuration read from the built image matches the rendered one (the build aborts with `nginx config in image does not match render` otherwise), `nginx -t` passes, `timeout` is found in the k6 and Python images, and one `<key><TAB>sha256:…` line prints per image. It ends with `Images published for before. Phase 3:` and the apply command. It writes `images.auto.tfvars.json`, `tuning.auto.tfvars.json` and `images.json` under `loadtest/private/stand/`. Add `--from-release <12 hex>` to copy the production images of a release instead of building them.

9. **Phase 3: apply the compute.**

   ```sh
   terraform -chdir=infra/loadtest apply -var deploy_compute=true \
     -var budget_alert_email=<operator email> \
     -var-file=../../loadtest/private/stand/images.auto.tfvars.json \
     -var-file=../../loadtest/private/stand/tuning.auto.tfvars.json
   ```

   Keep the same extra `-var` values as in step 6. Expected: `Apply complete`, and `terraform output alb_url` prints an `https://…elb.amazonaws.com` URL. A tag or a missing digest fails planning with a validation error.

10. **Migrate and seed.**

    ```sh
    node loadtest/stand/run.mjs seed
    ```

    Expected: the migration task and the parallel seed tasks stop with exit code 0, then `Seed complete; suite uploaded`. The session manifest stays in the private results bucket and under `loadtest/private/stand/`. It prints no token.

11. **Rehearse on the 1K tier with a small arrival rate.** `--arrival-rate` is the session arrival rate in sessions per second. It accepts a decimal from 1/60 (about 0.017) to 1000. An out-of-range or non-numeric value exits 2 without reserving or launching anything. It sets `ARRIVAL_RATE` on every protocol shard only, so the browser task is unaffected, and the runner records it as `arrivalRateOverride` in the result.

    ```sh
    node loadtest/stand/run.mjs tier 1K --arrival-rate 0.1
    ```

    Expected: `1K (before): ok` or `1K (before): breach`. Either one proves the path. A refusal exits 3, and a configuration mismatch exits 6 without launching anything. Check that the result file under `loadtest/private/stand/results/` has `arrivalRateOverride` set, and that the stand dashboard (`terraform output dashboard`) and the X-Ray trace map show data. The rehearsal is one reserved attempt that the `plan` total from step 5 already includes. A rehearsal is not a measurement of the tier. Step 12 overwrites the rehearsal's `1K-before.json` result, and the 1K row of the report comes from that full-rate run, which has no override.

12. **Run all tiers.**

    ```sh
    node loadtest/stand/run.mjs all
    ```

    Expected: one line per tier in the order 1K, 5K, 10K, 25K, 50K, 75K, 100K, each `ok`, `breach` or `saturated`. Before every tier the runner waits for the deployment to settle and checks the configuration of every serving task. It continues after a breach. If the next tier would exceed $60 it exits 3 and records that tier and every later one as `Not run: budget cap reached after <tier>`. Exit 4 means the stand expired.

13. **Take the manual screenshots for each tier.** The AWS API gives the dashboard images, and the runner exports them. Capture the rest by hand while the tier's data is still there, in the CloudWatch and X-Ray consoles of the stand account. For each tier save these PNG files into `loadtest/evidence/<run>/<tier>/`:

    - `trace-map.png`: the X-Ray service map over the hold window;
    - `traces.png`: the X-Ray trace list sorted by response time over the same window;
    - `dashboard.png`: the `eb-loadtest` dashboard over the hold window, when the exported image is missing.

    Expected: each file is a real PNG with the UTC range visible. Keep the stage boundaries from the result file. Do not edit or crop out the time range.

14. **Run the tuning cycle once.** The tuning target is the first tier that breached or saturated.

    ```sh
    node loadtest/stand/run.mjs tune
    ```

    Expected: `Tuning target: <tier>` and three numbered steps, or `No tuning target…` when nothing breached. Then:

    1. Edit `infra/loadtest/tuning/after.json` (the `nginx` and `pool` sections).
    2. Build the After images: `bash infra/loadtest/images/build.sh --commit <sha> --config after`. Expected: the same checks as step 8, and a printed phase-3 command.
    3. Run the phase-3 apply with both newly written var-files, as in step 9. Expected: `Apply complete` and a rolling deployment.
    4. Run `node loadtest/stand/run.mjs tune --confirm-applied`. Expected: it verifies the After configuration (exit 6 if it differs), applies the stand-only indexes, records the inventory `after-indexes`, then reruns the target tier with `after`. Running the index script twice causes no error.

    Take the manual screenshots of step 13 again for the After run. They are saved with the `after-` prefix when published.

15. **Finish before `expiresAt`.** At `expiresAt` the reaper stops the app tasks, deletes the load balancer and the interface endpoints and stops the database. After `finalCleanupAt` it deletes all data. Download everything you need first:

    ```sh
    node loadtest/stand/run.mjs report --publish
    ```

    Expected: `Report fragments written to loadtest/private/stand/report`, then one link per published image under `loadtest/evidence/<run>/`. It throws when a result is incomplete. Save the whole `loadtest/private/stand/` folder for the hand-back.

16. **Tear down.**

    ```sh
    export TF_VAR_budget_alert_email=<operator email>
    bash infra/loadtest/teardown.sh
    ```

    Expected: the bucket is emptied including every version, `Destroy complete`, and the post-teardown check lists nothing and exits 0. A non-zero exit lists the resources that still carry the `Stand` tag. Fix them or rerun the script. Do not stop at a non-zero exit.

17. **Reconcile the cost, at least 24 hours later.** In Cost Explorer filter by the tag `Stand = eb-loadtest` for the run dates and record each attempt's measured cost:

    ```sh
    node loadtest/stand/run.mjs ledger
    node loadtest/stand/run.mjs ledger --measured <entry id>:<usd>
    ```

    Expected: the first command lists each entry with `(estimate)` until you settle it, and ends with `Fixed … + attempts … = … of 60`. The second accepts a non-negative amount for a known entry id. The run is complete when no entry is marked `(estimate)` and the total is at most $60. Billing data can lag, so repeat the check if the amounts are not final. Teardown removes the ledger's source stand, but the ledger file stays on your machine.

18. **Publish and hand back.**

    ```sh
    node loadtest/stand/run.mjs report --publish
    ```

    Open the fragments in `loadtest/private/stand/report/`, paste them into the matching slots of `docs/load-testing/REPORT.md` (see its "Cloud stand (#287)" section), commit the PNG files under `loadtest/evidence/<run>/`, and hand back the run id, the ledger and the results folder. Replace a `Pending` cell only with a measured value or a "Not run" text from the fragments.

## What the reaper does

A Lambda function outside the VPC limits cost whatever the runner or operator does. Every action is safe to repeat, and a missing resource counts as done.

- **Expiry (`reap`)** at `expiresAt`, from the budget alert at 100% or from `run.mjs reap`: scales the app to zero, stops every task in the cluster, deletes the load balancer and the interface endpoints and stops the database.
- **Final cleanup (`final`)** at `finalCleanupAt`, with a backup schedule 12 hours later: runs every `reap` action, deletes the database without a final snapshot, removes the secret, empties the bucket including all versions and delete markers, deletes the images and the `/eb-loadtest/*` log groups except its own, and deletes the budget. It runs well before AWS restarts a stopped database on day 7.

A phase-3 apply after a reap recreates the load balancer and the target groups. The data may already be gone after final cleanup, so do not plan a second session after `finalCleanupAt`.

## Rules for values

No value is invented. A metric, a screenshot, a trace or a cost comes from a real artifact of this run or stays out of the report. A vital with no samples reads `no samples` with its count. A tier the budget did not allow reads `Not run: budget cap reached after <tier>` with a link to the last real result.

## Offline checks

```sh
terraform -chdir=infra/loadtest fmt -check -recursive
terraform -chdir=infra/loadtest init -backend=false
terraform -chdir=infra/loadtest validate
terraform -chdir=infra/loadtest test
python -B -m unittest discover -s infra/loadtest/tests
```

These need no AWS credentials.
