# Stream consumers filter on the item key, so each function is only invoked
# for the items it handles.

resource "aws_lambda_event_source_mapping" "aggregate" {
  event_source_arn                   = aws_dynamodb_table.links.stream_arn
  function_name                      = aws_lambda_function.function["aggregate"].arn
  starting_position                  = "LATEST"
  batch_size                         = 100
  maximum_batching_window_in_seconds = 10
  maximum_retry_attempts             = 3

  filter_criteria {
    filter {
      pattern = jsonencode({
        eventName = ["INSERT"]
        dynamodb  = { NewImage = { pk = { S = [{ prefix = "CLICK#" }] } } }
      })
    }
  }
}

resource "aws_lambda_event_source_mapping" "baseline" {
  event_source_arn       = aws_dynamodb_table.links.stream_arn
  function_name          = aws_lambda_function.function["baseline"].arn
  starting_position      = "LATEST"
  batch_size             = 10
  maximum_retry_attempts = 2

  filter_criteria {
    filter {
      pattern = jsonencode({
        eventName = ["INSERT"]
        dynamodb  = { NewImage = { sk = { S = ["META"] } } }
      })
    }
  }
}

data "aws_iam_policy_document" "scheduler_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "${var.project}-${var.environment}-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_assume.json
}

data "aws_iam_policy_document" "scheduler" {
  statement {
    actions = ["lambda:InvokeFunction"]
    resources = [
      aws_lambda_function.function["publish"].arn,
      aws_lambda_function.function["drift"].arn,
    ]
  }
}

resource "aws_iam_role_policy" "scheduler" {
  name   = "invoke-jobs"
  role   = aws_iam_role.scheduler.id
  policy = data.aws_iam_policy_document.scheduler.json
}

# Five past the hour, so the stream has delivered the last clicks of the hour.
resource "aws_scheduler_schedule" "publish" {
  name                = "${var.project}-${var.environment}-publish"
  schedule_expression = "cron(5 * * * ? *)"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.function["publish"].arn
    role_arn = aws_iam_role.scheduler.arn
  }
}

resource "aws_scheduler_schedule" "drift" {
  name                = "${var.project}-${var.environment}-drift"
  schedule_expression = "cron(30 4 * * ? *)"

  flexible_time_window {
    mode                      = "FLEXIBLE"
    maximum_window_in_minutes = 60
  }

  target {
    arn      = aws_lambda_function.function["drift"].arn
    role_arn = aws_iam_role.scheduler.arn
  }
}
