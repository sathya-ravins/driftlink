# Five functions from one package. Each gets its own role with only the table
# actions its code calls.

locals {
  functions = {
    api = {
      handler = "driftlink.api.handler"
      timeout = 5
      memory  = 256
      actions = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query"]
    }
    aggregate = {
      handler = "driftlink.clicks.aggregate_handler"
      timeout = 30
      memory  = 128
      actions = ["dynamodb:UpdateItem"]
    }
    publish = {
      handler = "driftlink.clicks.publish_handler"
      timeout = 300
      memory  = 128
      actions = ["dynamodb:Query", "dynamodb:UpdateItem", "dynamodb:DeleteItem"]
    }
    baseline = {
      handler = "driftlink.drift.baseline_handler"
      timeout = 60
      memory  = 256
      actions = ["dynamodb:UpdateItem"]
    }
    drift = {
      handler = "driftlink.drift.drift_handler"
      timeout = 900
      memory  = 256
      actions = ["dynamodb:Scan", "dynamodb:UpdateItem"]
    }
  }
}

data "archive_file" "package" {
  type        = "zip"
  source_dir  = var.lambda_package_dir
  output_path = "${path.module}/.build/driftlink.zip"
  excludes    = ["**/__pycache__/**"]
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "function" {
  for_each           = local.functions
  name               = "${var.project}-${var.environment}-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

# Encrypted with the CloudWatch Logs service key (ADR 0005).
resource "aws_cloudwatch_log_group" "function" { # nosemgrep: terraform.aws.security.aws-cloudwatch-log-group-unencrypted.aws-cloudwatch-log-group-unencrypted
  for_each          = local.functions
  name              = "/aws/lambda/${var.project}-${var.environment}-${each.key}"
  retention_in_days = 14
}

data "aws_iam_policy_document" "function" {
  for_each = local.functions

  statement {
    actions = each.value.actions
    # The table and its index; the publish job queries open-hours.
    resources = [aws_dynamodb_table.links.arn, "${aws_dynamodb_table.links.arn}/index/*"]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.function[each.key].arn}:*"]
  }

  # Stream consumers need to read the stream; the rest do not.
  dynamic "statement" {
    for_each = contains(["aggregate", "baseline"], each.key) ? [1] : []
    content {
      actions = [
        "dynamodb:DescribeStream",
        "dynamodb:GetRecords",
        "dynamodb:GetShardIterator",
        "dynamodb:ListStreams",
      ]
      resources = [aws_dynamodb_table.links.stream_arn]
    }
  }
}

resource "aws_iam_role_policy" "function" {
  for_each = local.functions
  name     = each.key
  role     = aws_iam_role.function[each.key].id
  policy   = data.aws_iam_policy_document.function[each.key].json
}

# Environment holds settings only, no secrets, so the default Lambda key is enough.
resource "aws_lambda_function" "function" {
  for_each         = local.functions
  function_name    = "${var.project}-${var.environment}-${each.key}"
  role             = aws_iam_role.function[each.key].arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = each.value.handler
  filename         = data.archive_file.package.output_path
  source_code_hash = data.archive_file.package.output_base64sha256
  memory_size      = each.value.memory
  timeout          = each.value.timeout

  environment { # nosemgrep: terraform.aws.security.aws-lambda-environment-unencrypted.aws-lambda-environment-unencrypted
    variables = {
      TABLE_NAME           = aws_dynamodb_table.links.name
      PUBLIC_BASE_URL      = local.public_base_url
      PRIVACY_EPSILON      = tostring(var.privacy_epsilon)
      DRIFT_THRESHOLD_BITS = tostring(var.drift_threshold_bits)
    }
  }

  tracing_config {
    mode = "Active"
  }

  depends_on = [aws_cloudwatch_log_group.function, aws_iam_role_policy.function]
}
