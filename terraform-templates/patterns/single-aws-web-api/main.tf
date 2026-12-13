# Allowlisted Pattern: single-aws-web-api (Review only — no deployment)

resource "aws_cloudwatch_log_group" "api_logs" {
  name              = "/apprunner/${var.project_slug}"
  retention_in_days = 30
}

resource "aws_s3_bucket" "object_store" {
  bucket = "${var.project_slug}-assets-review"
}

resource "aws_s3_bucket_public_access_block" "object_store_block" {
  bucket                  = aws_s3_bucket.object_store.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "object_store_sse" {
  bucket = aws_s3_bucket.object_store.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_secretsmanager_secret" "db_connection" {
  name = "${var.project_slug}-db-secret"
}

resource "aws_db_instance" "postgres" {
  identifier                  = "${var.project_slug}-postgres"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = "db.t4g.small"
  allocated_storage           = var.db_allocated_storage_gb
  storage_encrypted           = true
  publicly_accessible         = false
  skip_final_snapshot         = true
  username                    = "app_admin"
  manage_master_user_password = true
}

resource "aws_iam_role" "apprunner_access" {
  name = "${var.project_slug}-apprunner-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "tasks.apprunner.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_apprunner_service" "api" {
  service_name = "${var.project_slug}-api"

  source_configuration {
    auto_deployments_enabled = false
    image_repository {
      image_identifier      = "public.ecr.aws/docker/library/node:22-alpine"
      image_repository_type = "ECR_PUBLIC"
      image_configuration {
        port = "8080"
      }
    }
  }

  instance_configuration {
    instance_role_arn = aws_iam_role.apprunner_access.arn
    cpu               = "1024"
    memory            = "2048"
  }
}
