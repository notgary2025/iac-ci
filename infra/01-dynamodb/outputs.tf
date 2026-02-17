output "settings_table_name" {
  value = aws_dynamodb_table.settings.name
}

output "settings_table_arn" {
  value = aws_dynamodb_table.settings.arn
}

output "confirmations_table_name" {
  value = aws_dynamodb_table.confirmations.name
}

output "confirmations_table_arn" {
  value = aws_dynamodb_table.confirmations.arn
}
