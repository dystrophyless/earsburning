History: describes the retired AWS setup. Current guide: [server.md](server.md).

# Discover PostgreSQL point-in-time restore drill

Run from the repository root in Bash with AWS CLI v2, jq, Python 3 and the initialized production Terraform backend. Use a temporary operator session with permission to run the migration task, read its logs, and restore and delete a temporary RDS instance. Wait until the latest restorable timestamp is more than a minute after the production migration. Keep aggregate counts and task identifiers in the private drill record.

## Create a temporary restore

```bash
set -euo pipefail
export AWS_DEFAULT_REGION=eu-central-1
SOURCE=earsburning-app
TARGET="earsburning-app-drill-$(date -u +%Y%m%d%H%M%S)"
STARTED=$(date -u +%FT%TZ)

DB=$(aws rds describe-db-instances --db-instance-identifier "$SOURCE" --output json)
LATEST=$(jq -er '.DBInstances[0].LatestRestorableTime' <<< "$DB")
RESTORE_TIME=$(python3 -c 'from datetime import datetime, timedelta; import sys; print((datetime.fromisoformat(sys.argv[1]) - timedelta(minutes=1)).isoformat())' "$LATEST")
SUBNET_GROUP=$(jq -er '.DBInstances[0].DBSubnetGroup.DBSubnetGroupName' <<< "$DB")
DB_SG=$(jq -er '.DBInstances[0].VpcSecurityGroups[0].VpcSecurityGroupId' <<< "$DB")
PROD_ENDPOINT=$(jq -er '.DBInstances[0].Endpoint.Address' <<< "$DB")

aws rds restore-db-instance-to-point-in-time \
  --source-db-instance-identifier "$SOURCE" --target-db-instance-identifier "$TARGET" \
  --restore-time "$RESTORE_TIME" --db-instance-class db.t4g.micro \
  --db-subnet-group-name "$SUBNET_GROUP" --vpc-security-group-ids "$DB_SG" \
  --no-publicly-accessible --no-multi-az --no-deletion-protection \
  --ca-certificate-identifier rds-ca-rsa2048-g1 --tags Key=Purpose,Value=restore-drill
aws rds wait db-instance-available --db-instance-identifier "$TARGET"
RESTORED_ENDPOINT=$(aws rds describe-db-instances --db-instance-identifier "$TARGET" \
  --query 'DBInstances[0].Endpoint.Address' --output text)
test "$RESTORED_ENDPOINT" != "$PROD_ENDPOINT"
```

If the waiter times out, inspect the temporary instance and resume waiting if RDS is still restoring. Record the chosen restore timestamp and elapsed time from `STARTED` through verification. If a database password rotation occurred between the recovery point and the drill, use a recovery point after rotation or supply the historical credential through an approved Secrets Manager path.

## Compare row counts

Use the existing migration task definition to run a read-only query over verified TLS from the app subnets. Its execution role injects the database credentials. The task logs only the aggregate count. The cutoff is five minutes before the restore point to keep sign-ups near the recovery boundary out of both counts.

```bash
CLUSTER=earsburning-pilot
MIGRATE_ARN=$(terraform -chdir=infra/pilot output -raw app_migration_task_arn)
NETWORK=$(terraform -chdir=infra/pilot output -json app_task_network)
CUTOFF=$(python3 -c 'from datetime import datetime; import sys; print(int(datetime.fromisoformat(sys.argv[1]).timestamp()) - 300)' "$RESTORE_TIME")
CHECK=$(cat <<'PY'
import os
import psycopg

with psycopg.connect(os.environ["EB_DATABASE_URL"], connect_timeout=10) as db:
    db.execute("SET TRANSACTION READ ONLY")
    count = db.execute("SELECT count(*) FROM users WHERE created < %s", (int(os.environ["CUTOFF"]),)).fetchone()[0]
    print(count)
PY
)

count_users() {
  local endpoint="$1" overrides run task result
  overrides=$(jq -cn --arg url "postgresql://discover@$endpoint:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem" \
    --arg cutoff "$CUTOFF" --arg code "$CHECK" \
    '{containerOverrides:[{name:"migrate",command:["-c",$code],environment:[
      {name:"EB_DATABASE_URL",value:$url},{name:"CUTOFF",value:$cutoff}]}]}') || return 1
  run=$(aws ecs run-task --cluster "$CLUSTER" --launch-type FARGATE --task-definition "$MIGRATE_ARN" \
    --network-configuration "$NETWORK" --overrides "$overrides" --output json) || return 1
  task=$(jq -er 'select((.failures | length) == 0 and (.tasks | length) == 1) | .tasks[0].taskArn' <<< "$run") || return 1
  aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$task" || return 1
  result=$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$task" --output json) || return 1
  jq -e '(.failures | length) == 0 and
         ([.tasks[].containers[] | select(.name == "migrate") | .exitCode] == [0])' <<< "$result" >&2 || return 1
  aws logs get-log-events --log-group-name /earsburning/app --log-stream-name "ecs/migrate/${task##*/}" \
    --output json | jq -er '[.events[].message | select(test("^[0-9]+$"))] | select(length == 1) | .[0]'
}

EXPECTED=$(count_users "$PROD_ENDPOINT")
ACTUAL=$(count_users "$RESTORED_ENDPOINT")
printf 'Users before cutoff: source=%s restore=%s\n' "$EXPECTED" "$ACTUAL"
test "$EXPECTED" = "$ACTUAL"
date -u +%FT%TZ
```

Record the equality and both counts. If both are zero, record the empty-data limitation and repeat once a known disposable signup predates the cutoff. If logs have not arrived, read the task stream again before repeating the query. Investigate failures and record them before cleanup.

## Delete the temporary instance

Run after checks, including after a failed comparison. If the shell exited, set `TARGET` to the exact temporary identifier recorded during creation.

```bash
export AWS_DEFAULT_REGION=eu-central-1
[[ "$TARGET" =~ ^earsburning-app-drill-[0-9]{14}$ ]] &&
  aws rds delete-db-instance --db-instance-identifier "$TARGET" \
    --skip-final-snapshot --delete-automated-backups &&
  aws rds wait db-instance-deleted --db-instance-identifier "$TARGET"
```

## Results

| Drill date (UTC) | Restore point (UTC) | Elapsed to verification | Users before cutoff (source / restore) | Temporary instance deleted | Status |
| --- | --- | --- | --- | --- | --- |
| 2026-12-18 | 16:49:12 | Exact duration pending | 3 / 3 | Yes at 17:18:54 UTC | Cutoff check passed |

RDS reported a restore from the production instance at 17:03:20 UTC and deletion at 17:18:54 UTC for the temporary instance ending in 202612181656. Both ECS checks exited 0 and reported `USERS_BEFORE_CUTOFF 3`. The snapshots had 146 and 142 post scores respectively. The cutoff check verifies users only. The original request timestamp and exact verification duration were not captured.

See the [RDS restore command reference](https://docs.aws.amazon.com/cli/latest/reference/rds/restore-db-instance-to-point-in-time.html) and [ECS stopped-task error guide](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/stopped-task-errors.html).
