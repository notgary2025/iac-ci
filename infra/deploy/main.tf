provider "aws" {
  region = var.aws_region
}

# ref 4353245 - iac-ci remote executor consistency naming
locals {
  executor_remote_role_name = "${var.project_name}-executor-remote"
}

module "ecr" {
  source       = "./modules/ecr"
  project_name = var.project_name
  tags         = var.tags
}

module "hub_setup" {
  source             = "../modules/hub-setup"
  role_prefix        = var.project_name
  target_account_ids = var.target_account_ids
  state_bucket_arn   = var.state_bucket_arn
  lock_table_arn     = var.lock_table_arn
}

module "run_folder" {
  source                  = "./modules/run_folder"
  project_name            = var.project_name
  ecr_image_uri           = "${module.ecr.repository_url}:${var.image_tag}"
  kms_key_arn             = var.kms_key_arn
  package_bucket_name     = var.package_bucket_name
  package_bucket_arn      = var.package_bucket_arn
  tmp_bucket_name         = var.tmp_bucket_name
  tmp_bucket_arn          = var.tmp_bucket_arn
  done_bucket_name        = var.done_bucket_name
  done_bucket_arn         = var.done_bucket_arn
  engine_init_lambda_arn  = var.engine_init_lambda_arn
  engine_init_lambda_name = var.engine_init_lambda_name
  tags                    = var.tags
}

module "iac_ci" {
  source        = "./modules/iac_ci"
  project_name  = var.project_name
  ecr_image_uri = "${module.ecr.repository_url}:${var.image_tag}"
  tags          = var.tags

  engine_init_lambda_name      = var.engine_init_lambda_name
  engine_init_lambda_arn       = var.engine_init_lambda_arn
  tmp_bucket_name              = var.tmp_bucket_name
  tmp_bucket_arn               = var.tmp_bucket_arn
  done_bucket_arn              = var.done_bucket_arn
  run_folder_state_machine_arn = module.run_folder.state_machine_arn
  assume_role_arns             = [module.hub_setup.executor_local_role_arn]
}
