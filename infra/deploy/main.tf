provider "aws" {
  region = var.aws_region
}

module "ecr" {
  source       = "./modules/ecr"
  project_name = var.project_name
  tags         = var.tags
}

module "iac_ci" {
  source        = "./modules/iac_ci"
  project_name  = var.project_name
  ecr_image_uri = "${module.ecr.repository_url}:${var.image_tag}"
  tags          = var.tags
}
