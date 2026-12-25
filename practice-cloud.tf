# This file connects Terraform to your practice copy of Amazon's cloud.
# It is already right. You never need to change it.

terraform {
  required_version = ">= 1.9.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region                      = "us-east-2"
  access_key                  = "practice"
  secret_key                  = "practice"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  skip_region_validation      = true
  s3_use_path_style           = true

  endpoints {
    ec2 = "http://localhost:5000"
    s3  = "http://localhost:5000"
    sts = "http://localhost:5000"
  }
}
