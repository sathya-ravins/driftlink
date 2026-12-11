# One table for links, click events and counts (docs/architecture.md).
# AWS owned key rather than a CMK: the table holds URLs people chose to shorten and
# anonymous counts, no personal data, and a CMK costs more than the table (ADR 0005).
resource "aws_dynamodb_table" "links" { # nosemgrep: terraform.aws.security.aws-dynamodb-table-unencrypted.aws-dynamodb-table-unencrypted
  name         = "${var.project}-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  # NEW_IMAGE is all the consumers read; old images would double the stream size.
  stream_enabled   = true
  stream_view_type = "NEW_IMAGE"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  attribute {
    name = "open_hour"
    type = "S"
  }

  # Sparse: only open-hour count items carry open_hour.
  global_secondary_index {
    name            = "open-hours"
    projection_type = "ALL"
    key_schema {
      attribute_name = "open_hour"
      key_type       = "HASH"
    }
  }

  # Click events delete themselves a day after the click.
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }
}
