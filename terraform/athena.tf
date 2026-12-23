# Athena runs SQL on the files in S3. It needs three things from us:
#   1. a place to write its query results (a second bucket, below)
#   2. a database: a name that groups our tables (Glue is AWS's table catalog)
#   3. a workgroup: the rules for our queries, and where their results go

# ---- 1. Where Athena writes query results ----

resource "aws_s3_bucket" "athena_results" {
  bucket = "us-power-weather-athena-results-${random_id.suffix.hex}"
}

resource "aws_s3_bucket_public_access_block" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Query results are throwaway files: delete them after 7 days.
resource "aws_s3_bucket_lifecycle_configuration" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  rule {
    id     = "delete-old-results"
    status = "Enabled"

    filter {}

    expiration {
      days = 7
    }
  }
}

# ---- 2. The database ----

resource "aws_glue_catalog_database" "main" {
  name = "us_power_weather"
}

# ---- 3. The workgroup ----

resource "aws_athena_workgroup" "main" {
  name = "us-power-weather"

  # Lets "terraform destroy" delete the workgroup even if it has saved queries.
  force_destroy = true

  configuration {
    # Every query in this workgroup writes its results to our bucket.
    enforce_workgroup_configuration = true

    # A safety net for the bill: a query that would scan more than 1 GB is cancelled.
    # Our data is about 65 MB, so a normal query never gets near this.
    bytes_scanned_cutoff_per_query = 1073741824

    result_configuration {
      output_location = "s3://${aws_s3_bucket.athena_results.bucket}/results/"
    }
  }
}

output "athena_workgroup" {
  value = aws_athena_workgroup.main.name
}

output "glue_database" {
  value = aws_glue_catalog_database.main.name
}
