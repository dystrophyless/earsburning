locals {
  generator_shapes = {
    protocol = { cpu = var.protocol_cpu, memory = var.protocol_memory }
    browser  = { cpu = var.browser_cpu, memory = var.browser_memory }
  }
  work_volume      = [{ sourceVolume = "work", containerPath = "/work" }]
  generator_script = <<-SH
    invalid() {
      printf '%s\n' 64 > /work/exit_code
      exit 64
    }
    case "$${MAX_SECONDS:-}" in ''|*[!0-9]*) invalid ;; esac
    case "$${START_AT:-}" in ''|*[!0-9]*) invalid ;; esac
    MAX_SECONDS=$(printf '%s' "$MAX_SECONDS" | sed 's/^0*//')
    START_AT=$(printf '%s' "$START_AT" | sed 's/^0*//')
    START_AT=$${START_AT:-0}
    [ "$MAX_SECONDS" -ge 60 ] 2>/dev/null && [ "$MAX_SECONDS" -le 14400 ] 2>/dev/null || invalid
    [ "$START_AT" -ge 0 ] 2>/dev/null || invalid
    now=$(date +%s)
    if [ "$START_AT" -gt "$now" ]; then
      sleep "$((START_AT - now))"
    fi
    # An unset ARRIVAL_RATE selects the existing tier model's rate.
    if [ -z "$ARRIVAL_RATE" ]; then
      unset ARRIVAL_RATE
    fi
    status=0
    timeout --signal=TERM --kill-after=30s "$MAX_SECONDS" k6 run --out json=/work/metrics.json.gz --summary-export /work/summary.json hybrid.js || status=$?
    printf '%s\n' "$status" > /work/exit_code
    exit "$status"
  SH
  oneoff_modules = {
    migrate   = ["discover.migrate"]
    seed      = ["loadtest.stand.seed"]
    indexes   = ["loadtest.stand.seed", "--apply-indexes"]
    inventory = ["loadtest.stand.seed", "--inventory"]
  }
}

resource "aws_iam_role" "generator_exec" {
  count              = var.deploy_compute ? 1 : 0
  name               = "eb-loadtest-generator-exec"
  assume_role_policy = local.ecs_trust
}

resource "aws_iam_role_policy" "generator_exec" {
  count = var.deploy_compute ? 1 : 0
  role  = aws_iam_role.generator_exec[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = local.ecs_log_actions, Resource = "${aws_cloudwatch_log_group.compute["generator"].arn}:*" },
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = local.ecr_pull_actions, Resource = [
        for key in ["awscli", "k6"] : aws_ecr_repository.stand[key].arn
      ] },
    ]
  })
}

resource "aws_iam_role" "generator_task" {
  count              = var.deploy_compute ? 1 : 0
  name               = "eb-loadtest-generator-task"
  assume_role_policy = local.ecs_trust
}

resource "aws_iam_role_policy" "generator_task" {
  count = var.deploy_compute ? 1 : 0
  role  = aws_iam_role.generator_task[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = local.results_bucket_arn },
      { Effect = "Allow", Action = ["s3:GetObject"], Resource = [
        "${local.results_bucket_arn}/*/suite/*", "${local.results_bucket_arn}/*/tokens/*"
      ] },
      { Effect = "Allow", Action = ["s3:PutObject", "s3:AbortMultipartUpload"], Resource = "${local.results_bucket_arn}/*/results/*" },
    ]
  })
}

resource "aws_ecs_task_definition" "generator" {
  for_each                 = var.deploy_compute ? local.generator_shapes : {}
  family                   = "eb-loadtest-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = tostring(each.value.cpu)
  memory                   = tostring(each.value.memory)
  execution_role_arn       = aws_iam_role.generator_exec[0].arn
  task_role_arn            = aws_iam_role.generator_task[0].arn

  volume { name = "work" }

  container_definitions = jsonencode([
    {
      name       = "fetch"
      essential  = false
      image      = "${local.repo.awscli}@${var.awscli_digest}"
      user       = "0"
      entryPoint = ["/bin/sh", "-ec"]
      command = [<<-SH
        umask 077
        aws s3 cp "s3://$BUCKET/$RUN/suite/" /work/ --recursive --only-show-errors
        aws s3 cp "s3://$BUCKET/$TOKENS_KEY" /work/tokens.json --only-show-errors
        chown -R 12345:12345 /work
      SH
      ]
      environment      = [{ name = "BUCKET", value = local.results_bucket }]
      mountPoints      = local.work_volume
      logConfiguration = local.compute_logging.generator
    },
    {
      name             = "k6"
      essential        = false
      image            = "${local.repo.k6}@${var.k6_digest}"
      user             = "12345:12345"
      workingDirectory = "/work"
      entryPoint       = ["sh", "-ec"]
      command          = [local.generator_script]
      environment = [
        { name = "BASE_URL", value = "https://${aws_lb.app[0].dns_name}" },
        { name = "ROLE", value = each.key },
        { name = "TLS_INSECURE", value = "1" },
        { name = "EARLY_ABORT", value = "0" },
        { name = "TOKENS_FILE", value = "/work/tokens.json" },
        { name = "TIER", value = "1K" },
        { name = "SHARD", value = "1/1" },
        { name = "RAMP", value = "" },
        { name = "HOLD", value = "" },
        { name = "ARRIVAL_RATE", value = "" },
        { name = "PERSONA", value = "" },
      ]
      dependsOn        = [{ containerName = "fetch", condition = "SUCCESS" }]
      mountPoints      = local.work_volume
      logConfiguration = local.compute_logging.generator
    },
    {
      name       = "upload"
      essential  = true
      image      = "${local.repo.awscli}@${var.awscli_digest}"
      user       = "0"
      entryPoint = ["/bin/sh", "-ec"]
      command = [<<-SH
        test -f /work/exit_code
        aws s3 cp /work/ "s3://$BUCKET/$OUTPUT_PREFIX/" --recursive --only-show-errors \
          --exclude '*' --include 'metrics.json.gz' --include 'summary.json' --include 'exit_code'
      SH
      ]
      environment      = [{ name = "BUCKET", value = local.results_bucket }]
      dependsOn        = [{ containerName = "k6", condition = "COMPLETE" }]
      mountPoints      = local.work_volume
      logConfiguration = local.compute_logging.generator
    },
  ])

  depends_on = [
    aws_ecs_cluster_capacity_providers.stand, aws_cloudwatch_log_group.container_insights,
    aws_iam_role_policy.generator_exec, aws_iam_role_policy.generator_task,
  ]
}

resource "aws_iam_role" "oneoff_task" {
  count              = var.deploy_compute ? 1 : 0
  name               = "eb-loadtest-oneoff-task"
  assume_role_policy = local.ecs_trust
}

resource "aws_iam_role_policy" "oneoff_task" {
  count = var.deploy_compute ? 1 : 0
  role  = aws_iam_role.oneoff_task[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["s3:PutObject"]
      Resource = [
        "${local.results_bucket_arn}/*/seed/*",
        "${local.results_bucket_arn}/*/inventory/*",
      ]
    }]
  })
}

resource "aws_ecs_task_definition" "oneoff" {
  for_each                 = var.deploy_compute ? local.oneoff_modules : {}
  family                   = "eb-loadtest-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = tostring(var.oneoff_cpu)
  memory                   = tostring(var.oneoff_memory)
  execution_role_arn       = aws_iam_role.db_exec[0].arn
  task_role_arn            = each.key == "migrate" ? null : aws_iam_role.oneoff_task[0].arn

  container_definitions = jsonencode([{
    name       = each.key
    essential  = true
    image      = each.key == "migrate" ? local.app_image : "${local.repo.seed}@${var.seed_digest}"
    entryPoint = ["timeout", "--signal=TERM", "--kill-after=30s"]
    command    = concat(["3600", "python", "-B", "-m"], each.value)
    environment = concat([local.db_host], each.key == "migrate" ? [{
      name  = "EB_DATABASE_URL"
      value = "postgresql://discover@${local.db_address}:5432/discover?sslmode=verify-full&sslrootcert=/etc/ssl/rds-ca.pem"
    }] : [])
    secrets          = local.db_secret
    logConfiguration = local.compute_logging.oneoff
  }])

  depends_on = [aws_iam_role_policy.db_exec, aws_iam_role_policy.oneoff_task, aws_secretsmanager_secret_version.db]
}
