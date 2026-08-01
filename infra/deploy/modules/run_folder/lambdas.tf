locals {
  handlers = {
    "prepare-and-submit" = "src.services.run_folder.prepare_and_submit.handler"
    "poll-done"          = "src.services.run_folder.poll_done.handler"
    "collect"            = "src.services.run_folder.collect.handler"
  }
}
resource "aws_lambda_function" "this" {
  for_each      = local.handlers
  function_name = "${var.project_name}-run-folder-${each.key}"
  role          = aws_iam_role.lambda[each.key].arn
  package_type  = "Image"
  image_uri     = var.ecr_image_uri
  timeout       = 900
  image_config { command = [each.value] }
  environment { variables = { PACKAGE_BUCKET_NAME = var.package_bucket_name, TMP_BUCKET_NAME = var.tmp_bucket_name, DONE_BUCKET_NAME = var.done_bucket_name, KMS_KEY_ARN = var.kms_key_arn, ENGINE_INIT_LAMBDA_NAME = var.engine_init_lambda_name } }
}

resource "aws_cloudwatch_log_group" "functions" {
  for_each          = local.handlers
  name              = "/aws/lambda/${var.project_name}-run-folder-${each.key}"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}
