-- Run ONCE by the account admin (ACCOUNTADMIN). Connects Snowflake to the S3 bronze bucket.
USE ROLE ACCOUNTADMIN;

CREATE STORAGE INTEGRATION IF NOT EXISTS flightops_s3_int
TYPE = EXTERNAL_STAGE
STORAGE_PROVIDER = 'S3'
ENABLED = TRUE
STORAGE_AWS_ROLE_ARN = 'arn:aws:iam::092620892035:role/snowflake-flightops-role'
STORAGE_ALLOWED_LOCATIONS = ('s3://olenaglod-flightops-bronze/bronze/');

-- Let the project role use the integration
GRANT USAGE ON INTEGRATION flightops_s3_int TO ROLE FLIGHTOPS_ENGINEER;

-- Copy STORAGE_AWS_IAM_USER_ARN and STORAGE_AWS_EXTERNAL_ID into the AWS role trust policy
DESC INTEGRATION flightops_s3_int;
