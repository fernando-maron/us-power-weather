# 4. S3 and Athena on the raw JSON, built with Terraform, applied by hand

Status: accepted (2026-12-27), done in round 5.

## Context

Round 5 adds a cloud target. The question is how much of the pipeline moves there
and how it is built, with 12 days left before the project is shown.

## Options

**What goes to the cloud**
1. Everything: ingest, dbt and the dashboard run in AWS.
2. **Only bronze (the raw JSON) in S3, with Athena as a second engine over it.**
   Staging and gold stay in DuckDB on the PC.
3. Also port the dbt staging models to Athena. The JSON is nested, so the SQL
   needs a rewrite, and it would cost days.

**How it is built**
1. Click it together in the console. Nothing is recorded and nothing can be rebuilt.
2. **Terraform**: one file set describes the setup, and `terraform destroy` removes it.

**How it is deployed**
1. GitHub applies Terraform after each merge (CD). It needs a cloud login stored
   in GitHub, and the infrastructure rarely changes.
2. **`terraform apply` by hand, after reading the plan.**

## Decision

Option 2, Terraform and a manual apply.

- `terraform/main.tf`: a private bucket for bronze (public access blocked, encrypted).
  `terraform/athena.tf`: a second bucket for query results (deleted after 7 days), a
  Glue database, and an Athena workgroup that cancels any query scanning more than
  1 GB. Every resource is tagged `project = us-power-weather`.
- The two Athena tables (`athena/create_tables.sql`) only describe the files. Each
  bronze file is one line of JSON, which Athena reads as one record, so the files
  needed no change. Counts per area match the local files.
- Everything is in `us-east-2`. The account's organization has a service control
  policy that denies `us-east-1`.
- The project logs in as a limited IAM user (S3, Athena and Glue). Its key lives in
  `~/.aws/credentials` and never in the repo or in GitHub.
- `make s3-sync` copies new bronze files to S3. It only adds files.

## Consequences

- The cloud side is real but small: raw files and SQL over them. The cleaned
  tables (staging, gold) exist only in DuckDB. Running the dbt models on Athena is not done.
- The S3 copy is as fresh as the last `make s3-sync`. The Airflow DAGs do not
  sync, because that would put the AWS key inside a container.
- No pipeline can change AWS, so a bad merge cannot either. The cost is a manual step.
- Planned, if time allows: a CI check that only runs `terraform plan` and shows the
  result on each pull request. It needs read access to AWS, so how to give it that
  without a stored key is still to be decided.
- Planned for after the dashboard: run Airflow on an always-on machine with an
  IAM role, which needs no stored key at all.
- The IAM policies are the broad managed ones. Replacing them with one custom
  policy limited to this project's resources is still to do.
