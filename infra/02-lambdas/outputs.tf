output "lambda_arns" {
  description = "Map of Lambda function name to ARN"
  value = {
    for k, v in aws_lambda_function.functions : k => v.arn
  }
}

output "lambda_invoke_arns" {
  description = "Map of Lambda function name to invoke ARN"
  value = {
    for k, v in aws_lambda_function.functions : k => v.invoke_arn
  }
}

output "trigger_stepf_invoke_arn" {
  value = aws_lambda_function.functions["trigger-stepf"].invoke_arn
}

output "trigger_stepf_function_name" {
  value = aws_lambda_function.functions["trigger-stepf"].function_name
}
