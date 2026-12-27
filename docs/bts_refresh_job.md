# BTS Refresh Job

Downloads the newest months of BTS On-Time Performance data to S3 from GitHub, without using anyone's laptop.

This page covers the download to S3. For loading the files into Snowflake, see [BTS_data_ingestion_guide.md](BTS_data_ingestion_guide.md).

| Item | Value |
|---|---|
| Script | `ingestion/bts_to_s3.py` |
| Workflow | `.github/workflows/bts_refresh.yml`, manual button only for now |
| Source | BTS monthly zip files at `transtats.bts.gov/PREZIP/` |
| Target | `s3://olenaglod-flightops-bronze/bronze/bts/year=YYYY/month=MM/bts_ontime_YYYY_MM.csv.gz` |

> **Before you press the button:** the workflow replaces files that are already in S3. If a replaced month is already in Snowflake, the next `COPY INTO` loads it again and duplicates its rows. Until we agree on a fix, run it only for months that are not in `BTS_ONTIME_RAW` yet.

## Why a monthly job, not a poller

BTS publishes one complete file per month, about two months late, and keeps the old ones. A missed run loses nothing, because the same month can be downloaded later.

## Which months it downloads

| Option | Months |
|---|---|
| `--year 2026 --month 8` | One month |
| `--start 2026-01 --end 2026-08` | A range |
| `--recent` | The last 5 calendar months, including this one |

`--recent` covers about the 3 newest published months, because BTS runs about two months behind. Months that are not published yet are reported and skipped.

Months already in S3 are also skipped, unless you add `--force`. The workflow always uses `--force`, so that BTS corrections reach us.

## Run it on your computer

```bash
pip install -r ingestion/requirements.txt

# Try it without AWS: files are saved in out/
python ingestion/bts_to_s3.py --recent --dry-run

# Upload to your sandbox
python ingestion/bts_to_s3.py --recent --bucket olenaglod-flightops-bronze --prefix sandbox/<name>/bts
```

## Run it on GitHub

1. Go to **Actions > BTS monthly refresh > Run workflow**, on branch `main`. The AWS role `github-flightops-poller` trusts only `main`.
2. Enter a first and a last month, such as `2026-09` and `2026-10`. If both are empty, it uses `--recent`.
3. Read the summary at the end of the log. It lists the loaded, skipped and missing months.

## Check the result

The log prints the row count of each month. After loading, the count in Snowflake should match. Reference counts from December 27, 2026 (BTS can revise a month later):

| Month | Rows |
|---|---|
| 2026-08 | 608,389 |
| 2026-09 | 570,266 |
| 2026-10 | 623,037 |

## Next

- [ ] Agree how to reload a month without duplicate rows (for example, delete that month and then load it)
- [ ] First run on GitHub, for 2026-09 to 2026-10
- [ ] Turn on the monthly schedule. It is ready in the workflow file, but commented out (the 20th of each month, 15:00 UTC).
