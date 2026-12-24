# S3 → Snowflake Setup (Bronze Layer)

How raw data gets from AWS S3 into Snowflake for the FlightOps Intelligence project.

```
poller / backfill script
   → S3: s3://olenaglod-flightops-bronze/bronze/<source>/dt=YYYY-MM-DD/<file>
   → Snowflake stage FLIGHTOPS.BRONZE.S3_BRONZE_STAGE
   → COPY INTO FLIGHTOPS.BRONZE.<table>
   → dbt: SILVER (cleaned) → GOLD (marts)
```

**Why S3 first:** it is the safe raw copy (we can reload anything from it), storage is cheap, and batch loads let the Snowflake warehouse stay suspended.

---

## 1. AWS

| Item | Value |
|---|---|
| Account | `092620892035` |
| Region | `us-east-2` (Ohio) — same as Snowflake, so no transfer cost |
| Bucket | `olenaglod-flightops-bronze` |
| Public access | Blocked (all four settings) |

### Folder layout

```
bronze/<source>/dt=YYYY-MM-DD/<source>_<timestamp>.<json|xml|parquet>
bronze/<source>/dt=YYYY-MM-DD/<source>_<timestamp>.meta.json
bronze/test/            ← connection test files
sandbox/<name>/         ← personal experiments
```

Sources: `faa_nas`, `metar`, `opensky`, `bts`, `iem_metar`.

### IAM

| Name | Type | Purpose |
|---|---|---|
| `FlightOps-S3-ReadWrite` | Policy | Team read/write on the bucket only |
| `flightops-devs` | User group | Team members; has `FlightOps-S3-ReadWrite` |
| `FlightOps-Snowflake-Read` | Policy | Read-only on `bronze/*` (`GetObject`, `GetObjectVersion`, `ListBucket`, `GetBucketLocation`) |
| `snowflake-flightops-role` | Role | Snowflake assumes this role to read the bucket |
| `token.actions.githubusercontent.com` | OIDC provider | Lets GitHub Actions get short-lived AWS credentials |
| `FlightOps-GitHub-PutBronze` | Policy | Pollers write raw files to the bucket |
| `github-flightops-poller` | Role | GitHub Actions assumes this role; trusts only repo `ishitaac/FlightOps-Intelligence` |

`snowflake-flightops-role` trust policy trusts the Snowflake IAM user and requires the external ID from `DESC INTEGRATION` (see step 2). Values are not stored in this repo — get them from Snowflake if needed.

---

## 2. Snowflake

| Item | Value |
|---|---|
| Account | `WQXZDJC-PT98208` (AWS, `AWS_US_EAST_2`) |
| Database | `FLIGHTOPS` |
| Schemas | `BRONZE`, `SILVER`, `GOLD`, `DEV_OLENA`, `DEV_ISHITA` |
| Warehouse | `FLIGHTOPS_WH` (XSMALL, auto-suspend 60s, 100-credit resource monitor) |
| Roles | `FLIGHTOPS_ENGINEER` (build), `FLIGHTOPS_READER` (read gold) |
| Integration | `flightops_s3_int` |
| Stage | `FLIGHTOPS.BRONZE.S3_BRONZE_STAGE` → `s3://olenaglod-flightops-bronze/bronze/` |

Setup scripts, in order (`snowflake/`):

1. `00_setup.sql` — roles, warehouse, resource monitor
2. `01_database_schemas.sql` — database, schemas, reader grants
3. `02_users_grants.example.sql` — template for adding users (never commit real passwords)
4. `03_storage_integration.sql` — **ACCOUNTADMIN only**, run once
5. `04_stages.sql` — external stage (run as `FLIGHTOPS_ENGINEER`)

---

## 3. How the connection was made (order matters)

1. **AWS:** create `FlightOps-Snowflake-Read` policy and `snowflake-flightops-role` with a placeholder trust (this account, external ID `0000`).
2. **Snowflake (ACCOUNTADMIN):** run `03_storage_integration.sql`, then `DESC INTEGRATION flightops_s3_int;` and copy `STORAGE_AWS_IAM_USER_ARN` and `STORAGE_AWS_EXTERNAL_ID`.
3. **AWS:** edit the role's trust policy:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Principal": { "AWS": "<STORAGE_AWS_IAM_USER_ARN>" },
       "Action": "sts:AssumeRole",
       "Condition": { "StringEquals": { "sts:ExternalId": "<STORAGE_AWS_EXTERNAL_ID>" } }
     }]
   }
   ```
4. **Snowflake:** run `04_stages.sql`.
5. **Test:** upload a small file to `bronze/test/`, then:

   ```sql
   LIST @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE;
   ```
   ✅ Verified 2026-12-04 — `test_connection.csv` (132 bytes) listed.

> If the integration is ever recreated, Snowflake issues a **new** external ID — repeat step 3.

---

## 4. Troubleshooting

| Error | Cause / fix |
|---|---|
| `Insufficient privileges ... CREATE INTEGRATION` | Run `03_storage_integration.sql` as `ACCOUNTADMIN` (use **Run All**, not Run — Run executes only the statement under the cursor). |
| `Role 'ACCOUNTADMIN' is not assigned` | An admin must run `GRANT ROLE ACCOUNTADMIN TO USER <user>;`. Setting a default role alone is not enough. |
| `not authorized to perform sts:AssumeRole` | Trust policy ARN or external ID doesn't match `DESC INTEGRATION`. Recopy. |
| `Integration does not exist or not authorized` | Missing `GRANT USAGE ON INTEGRATION flightops_s3_int TO ROLE FLIGHTOPS_ENGINEER;` |

---

## 5. Security notes

- Never commit AWS access keys, passwords, or `.env` files.
- Pollers get write-only access (`s3:PutObject` on `bronze/*`) through GitHub Actions OIDC role `github-flightops-poller`, so no long-lived AWS keys exist.
- Use `ACCOUNTADMIN` only for setup; day-to-day work uses `FLIGHTOPS_ENGINEER`.
- Cost guards: AWS budget alert ($5/month) and Snowflake resource monitor (100 credits).

## 6. Next

- [x] GitHub OIDC provider + role `github-flightops-poller` (AWS side, 2026-12-17)
- [ ] GitHub Actions workflow for pollers
- [ ] Bronze tables + scheduled `COPY INTO`
- [ ] dbt silver/gold models
