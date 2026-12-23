# One private S3 bucket for the bronze files (the raw JSON from the APIs).
#
# Terraform reads this file and makes AWS match it:
#   terraform plan     show what would change (changes nothing)
#   terraform apply    make the changes
#   terraform destroy  delete everything this file created

terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}

provider "aws" {
  # us-east-1 is blocked by a rule of the AWS Organization this account belongs to
  # (a service control policy: "explicit deny"). us-east-2 is allowed.
  region = "us-east-2"

  # Every resource gets this tag, so the bill and the console can be filtered by project.
  default_tags {
    tags = {
      project = "us-power-weather"
    }
  }
}

# S3 bucket names are shared by all AWS accounts, so ours needs a unique ending.
resource "random_id" "suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "bronze" {
  bucket = "us-power-weather-bronze-${random_id.suffix.hex}"
}

# Nobody can make this bucket or its files public, even by mistake.
resource "aws_s3_bucket_public_access_block" "bronze" {
  bucket = aws_s3_bucket.bronze.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Files are encrypted at rest.
resource "aws_s3_bucket_server_side_encryption_configuration" "bronze" {
  bucket = aws_s3_bucket.bronze.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

output "bronze_bucket" {
  value = aws_s3_bucket.bronze.bucket
}
