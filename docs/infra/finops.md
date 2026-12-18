# Pilot monthly cost estimate

Estimates in USD for `eu-central-1` use the rates in [pilot operations](pilot.md), 730 hours in a month and no credits or tax. These are modeled recurring costs. The peak assumes CPU target tracking sustains its configured ceiling of three tasks with no deployment overlap.

| Item | Idle baseline, one task | Sustained peak, three tasks | Basis |
| --- | ---: | ---: | --- |
| Fargate compute | $10.36 | $31.08 | $10.36 per task-month at 0.25 vCPU and 0.5 GB, including the collector within that allocation |
| ALB hourly charge | $19.71 | $19.71 | One ALB across two subnets |
| Public IPv4 | $10.95 | $18.25 | $3.65 per address-month, assuming two ALB addresses and one per task |
| Route 53 hosted zones | $1.00 | $1.00 | One public zone and one private zone |
| **Subtotal before metered usage** | **$42.02** | **$70.04** | **$28.02 difference for two additional full-month tasks** |

For a load test lasting **H** hours at three tasks, with one task for the rest of the month, the recurring subtotal is **$42.02 + $28.02 × H / 730**. Four hours at the cap is about **$42.17** before metered usage. Count the actual extra task-hours, including scale-in time, for the bill. Rolling deployments can temporarily add tasks and addresses beyond the steady-state counts.

## Production app with PostgreSQL (#189)

The earsburning app shares the pilot ALB, zones and cluster. Its fixed additions, in USD per month at one task:

| Item | Monthly | Basis |
| --- | ---: | --- |
| RDS PostgreSQL db.t4g.micro, single AZ | about $12.4 | 730 instance-hours |
| RDS gp3 storage, 20 GB | about $2.3 | Backups up to the database size are included |
| Fargate task, 0.25 vCPU and 0.5 GB | $10.36 | App and proxy containers in one task |
| Public IPv4 for the task | $3.65 | One address per task |
| Secrets Manager | $0.40 | One database secret, plus $0.40 per optional key |
| **App subtotal before metered usage** | **about $29** | Combined with the pilot baseline about $71 |

Metered extras: log ingestion in `/earsburning/app`, ECR storage, backup storage beyond 20 GB and ALB capacity units for app traffic.

Add the following usage to either scenario. Traffic volume and build activity were unspecified, so the subtotal excludes these charges.

| Meter | What to budget or measure |
| --- | --- |
| ALB capacity units and transfer | LCU-hours and outbound GB. Record ALB usage during the test, since connection and byte volume can raise this even if task count stays flat. |
| DNS and discovery | Billable Route 53 query volume and Cloud Map registration and discovery usage. |
| DynamoDB | On-demand read and write request units, table storage and point-in-time recovery. Include health reads even at idle and event requests at peak. |
| CloudWatch | Log ingestion and retained GB, plus custom metrics. Pilot logs have 14-day retention. |
| Build and storage | CodeBuild minutes, retained ECR images, and S3 storage and requests for source and state. |

## Cost controls

- Keep one on-demand task for the live baseline. The checked-in service uses `launch_type = "FARGATE"` and target tracking at 60% CPU with a range of one to three tasks. Confirm it scales in after a test. A reviewed temporary cap of one avoids up to $28.02/month in sustained scale-out compute and address costs, with less headroom. The ALB, zones and data services keep accruing their own charges.
- Consider Fargate Spot for interruptible test or burst tasks through a reviewed ECS capacity provider change. Keep the baseline on demand and budget for interruptions and replacement availability. Spot can reduce the compute portion only, and the estimate assumes no Spot discount.
- Before a test, record an idle cost and usage window. Afterward compare task-hours and the metered use above in Cost Explorer or the billing export. Use the pilot tags where supported and reconcile shared usage by resource or usage type. Check actual rates before using these figures for financial planning.
