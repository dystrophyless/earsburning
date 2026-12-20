locals {
  db_address         = aws_db_instance.stand.address
  db_id              = aws_db_instance.stand.identifier
  db_arn             = aws_db_instance.stand.arn
  db_secret_arn      = aws_secretsmanager_secret.db.arn
  queue_url          = aws_sqs_queue.stand.url
  queue_arn          = aws_sqs_queue.stand.arn
  results_bucket     = aws_s3_bucket.results.bucket
  results_bucket_arn = aws_s3_bucket.results.arn
}

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "aws_db_subnet_group" "stand" {
  name       = "eb-loadtest"
  subnet_ids = local.subnets
}

resource "aws_db_instance" "stand" {
  identifier              = "eb-loadtest"
  engine                  = "postgres"
  engine_version          = "17"
  instance_class          = var.db_instance_class
  allocated_storage       = 20
  storage_type            = "gp3"
  db_name                 = "discover"
  username                = "discover"
  password                = random_password.db.result
  ca_cert_identifier      = "rds-ca-rsa2048-g1"
  port                    = 5432
  db_subnet_group_name    = aws_db_subnet_group.stand.name
  vpc_security_group_ids  = [local.sg.db]
  publicly_accessible     = false
  storage_encrypted       = true
  deletion_protection     = false
  skip_final_snapshot     = true
  backup_retention_period = 0
}

resource "aws_secretsmanager_secret" "db" {
  name                    = "eb-loadtest/db"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "db" {
  secret_id     = aws_secretsmanager_secret.db.id
  secret_string = random_password.db.result
}

resource "aws_sqs_queue" "stand" {
  name                    = "eb-loadtest"
  sqs_managed_sse_enabled = true
}

resource "random_id" "results" {
  byte_length = 8
}

resource "aws_s3_bucket" "results" {
  bucket        = "eb-loadtest-results-${random_id.results.hex}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "results" {
  bucket                  = aws_s3_bucket.results.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "results" {
  bucket = aws_s3_bucket.results.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
