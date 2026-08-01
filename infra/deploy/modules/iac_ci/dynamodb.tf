# iac-ci-settings: per-repo configuration
resource "aws_dynamodb_table" "settings" {
  name         = "${var.project_name}-settings"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "trigger_id"

  attribute {
    name = "trigger_id"
    type = "S"
  }

  tags = merge(var.tags, {
    Name = "${var.project_name}-settings"
  })
}

# iac-ci-confirmations: pending apply/destroy confirmations
resource "aws_dynamodb_table" "confirmations" {
  name         = "${var.project_name}-confirmations"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "confirmation_id"

  attribute {
    name = "confirmation_id"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  tags = merge(var.tags, {
    Name = "${var.project_name}-confirmations"
  })
}

resource "aws_dynamodb_table" "locks" {
  name         = "${var.project_name}-locks"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"
  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
  tags = merge(var.tags, { Name = "${var.project_name}-locks" })
}
