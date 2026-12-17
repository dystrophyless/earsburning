# Disposable pilot preview for #62

Use a trusted checkout with Python 3.11+, boto3 and awscrt, the earsburning AWS
profile in Frankfurt and gh authenticated as the platform owner. Review the
exact commit and its pilot files first. Fetch the commit locally. Run
`python infra/dev/preview.py PR_NUMBER --reviewed-sha FULL_SHA` in the foreground.
Only pilot/index.html, pilot.py and public_app.py run from that revision.
The runner never executes candidate code locally. The Telegram process and
other services are outside this preview. Use synthetic data only.

One stack owns a dedicated VPC, a public t3.micro with standard credits,
temporary SQLite storage and the dev A record. Only HTTP and HTTPS are open.
The VM has no instance role. A 1 Mbit/s outbound limit bounds normal egress
to roughly 450 MB over one hour. No NAT gateway or load balancer is created.
The experiment allows one launch within the $5 budget. This is not a billing cap.

The process checks HTTPS and the SHA before publishing to GitHub dev, monitors
for 30 minutes and deletes the stack on exit. The guest schedules termination
after an hour. Keep the operator online. If interrupted, inspect the stack ID
and events in eu-central-1, delete only the matching earsburning-dev-62 stack,
verify DELETE_COMPLETE, check that the dev record is gone and mark the
corresponding deployment inactive. Guest shutdown alone leaves DNS behind.
Confirm https://earsburning.app/healthz returns 200. Never retry an uncertain
write until reconciling the stack and GitHub deployment.
