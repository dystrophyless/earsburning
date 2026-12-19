## Goal

The Platform, SRE & Load Lead needs to know how the production build of earsburning behaves at 1K, 5K, 10K, 25K, 50K, 75K and 100K users. They also need to know what changes when the PgBouncer pool, database indexes and nginx limits are tuned. Today `docs/load-testing/REPORT.md` holds only modeled targets and `Pending` cloud cells. The only real measurements are local SQLite runs that stopped at 5K.

This track delivers three things:
- An isolated, reproducible AWS test stand in `infra/loadtest/`. It runs the production image of a chosen commit on PostgreSQL through PgBouncer, with ECS Fargate autoscaling and ADOT telemetry. A k6 browser and protocol generator runs on ECS Fargate Spot in the same VPC. The stand has a hard $60 budget and is removed with one command.
- One runner that drives all seven tiers with hybrid Chromium and protocol load. It collects k6, CloudWatch, RDS and ECS evidence, exports screenshots, and supports one Before/After tuning cycle.
- An exact operator checklist for the steps only the owner can perform.

After the owner's real AWS run, every one of the seven report rows holds measured values or the budget-cap note, and the report holds real screenshots and a Before/After table. No value is invented.

## Acceptance criteria

**Stand**
- [ ] `infra/loadtest/` is a standalone Terraform root with its own state and backend configuration. It reads no state or outputs from other roots and creates no resources outside the stand.
- [ ] `terraform fmt -check` and `terraform validate` pass for `infra/loadtest/` offline, with no AWS credentials.
- [ ] The stand creates its own VPC with an address range inside `172.16.0.0/12`. App, PgBouncer, database and generator run in private subnets of that VPC.
- [ ] The app and worker containers reach the database only through the local PgBouncer sidecar, as in production. Every database client gets its password only as an ECS secret from Secrets Manager, never as a plain environment value or file in the repository. The database accepts connections only from the app task security group and from a separate one-off security group for migration, seeding and indexes. The generator holds no database credential and has no route or rule to the database.
- [ ] The app runs on ECS Fargate with autoscaling. Variables set minimum and maximum task counts, and the maximum is a hard upper bound.
- [ ] An ADOT collector exports app traces and metrics to AWS-native backends inside the stand. Traces of requests and database calls can be viewed during a run.
- [ ] The load generator runs as ECS Fargate Spot tasks in the same VPC. It executes the existing k6 browser and protocol suite with Chromium.
- [ ] The app tasks use the production app image of one commit, pinned by digest. Planning with a tag or with no digest fails with a clear error.
- [ ] Derived proxy and PgBouncer images build from the production images of the same commit. They override only nginx rate-limit and connection settings and the PgBouncer pool settings, from files in `infra/loadtest/`. In the Before configuration these override values equal the production values.
- [ ] The test-stand marker the suite requires is present on the stand's landing page only because stand configuration enables it. The production images and production configuration are unchanged.
- [ ] App, PgBouncer and database tasks have no route to the internet. Only private AWS service endpoints needed for images, logs, metrics, traces and secrets are reachable.
- [ ] No OpenRouter, Monid or Resend key, secret or secret reference is defined in or passed to the stand. A static check fails if one is added.
- [ ] Synthetic seed data runs as a one-off step on the stand database. It covers verified accounts with confirmed profiles and populated feeds, with at least as many distinct protocol sessions and browser accounts as the 100K tier needs. The session manifest stays in private stand storage and is never committed.
- [ ] Every stand resource carries a common stand tag. A static check fails if a taggable resource lacks it.
- [ ] An AWS Budget limited to the stand tag has a $60 limit, with alerts at several thresholds sent to an operator-supplied destination.
- [ ] One documented command destroys the whole stand, including the database without a final snapshot, log groups, images in stand repositories and private storage.
- [ ] A post-teardown check lists the remaining resources with the stand tag. It exits non-zero if any remain.

**Runner**
- [ ] One command runs the tiers 1K, 5K, 10K, 25K, 50K, 75K and 100K in that order. Each tier uses the arrival rate, VU allocation, durations and persona weights of the existing tier model.
- [ ] Each tier runs Chromium browser VUs and protocol VUs together on the same schedule.
- [ ] A tier that breaches the error or latency thresholds is recorded as a breach. The runner then continues with the next tier.
- [ ] Before each tier the runner adds prior measured or reserved stand spend to that tier's estimate. It refuses to start the tier if the total exceeds $60. The tier and every later tier are then recorded as "Not run: budget cap reached after <tier>", with a link to the last real result.
- [ ] An offline test shows the runner refuses a tier whose estimate exceeds the remaining budget. It also shows that prior spend or estimates below zero, missing or not numeric are rejected.
- [ ] The runner rejects the production domain and its subdomains as a target, and rejects a target without the test-stand marker, as the existing suite does.
- [ ] For each tier the runner stores in a private results location:
  - the k6 JSON time series and console summary;
  - the UTC stage boundaries;
  - RDS CPU and connection counts;
  - ECS running task count, CPU and memory;
  - PgBouncer pool usage;
  - load balancer request and error counts;
  - generator CPU, memory and network;
  - dropped iterations;
  - the sampling interval.
- [ ] For each tier the runner records a configuration snapshot:
  - commit and image digests;
  - task sizes;
  - minimum, maximum and peak replicas;
  - database instance class;
  - PgBouncer pool settings;
  - nginx limits;
  - indexes present;
  - seed volume;
  - generator task count and size;
  - every environment override.
- [ ] For each tier the runner exports PNG images of the CloudWatch dashboard for the hold window and of the trace view, where an AWS API allows it. The checklist names each image that must be captured manually.
- [ ] The runner flags the first tier that breaches a threshold or shows saturation as the tuning target.
- [ ] One tuning cycle reruns the tuning-target tier unchanged except for the tuned PgBouncer pool, stand-only indexes and nginx limits. It produces a Before/After comparison from the same metric set.
- [ ] A SQL script applies the tuning indexes to the stand database only. Running it twice causes no error and no duplicate index.
- [ ] Offline tests of the planning, budget and report logic pass without AWS credentials or a network.

**Operator checklist and report**
- [ ] An operator checklist lists every owner step in order:
  - check the AWS account and region;
  - check the Fargate vCPU and Spot quotas and request an increase when needed;
  - set the budget alert destination;
  - apply the stand;
  - build the derived images;
  - seed the database;
  - rehearse with a small arrival override;
  - run all tiers;
  - run the tuning cycle;
  - reconcile the measured cost;
  - tear down and confirm the post-teardown check.
  For each step the checklist gives the exact command and the expected output.
- [ ] Until the owner supplies real run artifacts, the report shows no measured value for a cloud tier. Track D does not mark the report as complete.
- [ ] After the owner's run, each of the seven rows in `docs/load-testing/REPORT.md` shows one of the following, and no row says `Pending`:
  - measured values for achieved RPS, API p50/p95/p99, LCP/FCP/INP p95 with sample counts, API errors, peak database CPU and connections, peak ECS running task count and measured cost;
  - "Not run: budget cap reached after <tier>" with a link to the last real result.
- [ ] A vital with no samples is reported as "no samples" with the sample count. It is never filled with an estimate.
- [ ] The report states the configuration used for each tier and links real screenshots of OpenTelemetry traces and CloudWatch metrics under load.
- [ ] The report contains a separate Before/After table for the tuning-target tier. Each change in it is marked "stand only" and recommended for a separate Issue that carries it to production.
- [ ] The report states the limitations:
  - no third-party calls;
  - no internet egress;
  - stand-only proxy, pool and index changes;
  - the share of load the generator really delivered when it saturated or dropped starts.
- [ ] The report includes the reconciled total stand cost, which is no more than $60.

## Out of scope

- Applying the stand, running the load, approving production deploys and taking manual screenshots. The owner performs these and track D waits for the real artifacts.
- Any change to the application code, the production images and their nginx and PgBouncer configuration, production migrations, or the `infra/pilot`, `infra/standing`, `infra/cicd` and other existing roots.
- Moving the tuned settings or indexes to production. The report recommends this as separate Issues.
- A sandbox or mock mode for OpenRouter, Monid or Resend, and measurement of third-party API latency.
- Edits to `docs/HANDOFF.md`. A later track syncs it.
- More than one tuning cycle, and Before/After runs on tiers other than the tuning target.
- Load against the production domain or production data.
- Removing the existing local SQLite sections of the report. They stay as history.

## Constraints

- File boundaries are strict. Track D changes only `loadtest/**`, `infra/loadtest/**` and `docs/load-testing/REPORT.md`.
- No metric, screenshot, trace, log, user, cost or test result may be fabricated. Each value comes from a real artifact or stays out of the table.
- The stand budget is a hard $60 for the stand and all its runs. The AWS Budget enforces it and the runner refuses to start over it. Capacity limits and the stand lifetime are capped separately in Terraform variables. Runs are serial.
- The stand is isolated. It does not share state, networks, databases, secrets or images with production or DEV, except that it reads the production images of the same commit as a base.
- Data is synthetic only. Session manifests, credentials, raw logs and private run outputs stay out of Git, under ignored private paths or in private stand storage with restricted access.
- The stand uses no internet egress and no third-party keys. The app falls back to its built-in offline behavior, and the report states this.
- Before, the proxy and pool overrides equal the production values. After, every change differs from production only in the tuned settings and is labeled "stand only".
- The stand VPC address range stays inside `172.16.0.0/12`, so nginx sees the generator tasks' real IPs.
- The existing tier model, persona weights and thresholds stay authoritative. Any per-run override is recorded.
- The existing suite and Terraform conventions stay in use: pinned k6 1.4.0 with browser, Node 22, POSIX shell, current Terraform and provider versions in the repository, and resource tagging.
- Repository text uses role names only and stays in English.
