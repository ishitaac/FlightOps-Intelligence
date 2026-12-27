#!/usr/bin/env python3
"""Download BTS On-Time Performance data and land it in S3 (bronze).

What it does, for each month
  1. Downloads the monthly zip from the BTS site.
  2. Streams the CSV out of the zip, removes the trailing comma BTS puts on every
     line (it creates an empty extra column), and gzips it.
  3. Uploads it to s3://<bucket>/bronze/bts/year=YYYY/month=MM/ (or, with
     --dry-run, saves it locally so you can upload it by hand in the S3 console).
  Months already in S3 are skipped (use --force to upload again).
  Months BTS has not published yet (HTTP 404) are reported and skipped.

Usage
  One month:   python bts_to_s3.py --year 2026 --month 8 --bucket <bucket>
  A range:     python bts_to_s3.py --start 2024-01 --end 2026-08 --bucket <bucket>
  No AWS yet:  python bts_to_s3.py --start 2024-01 --end 2024-03 --dry-run
  Last 5 months: python bts_to_s3.py --recent --force --bucket <bucket>

AWS credentials come from the normal AWS chain (AWS_PROFILE, environment
variables or SSO). Never put keys in this file or in the repo.
"""
import argparse
import gzip
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

URL = (
    "https://transtats.bts.gov/PREZIP/"
    "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip"
)


def parse_ym(text: str) -> tuple[int, int]:
    try:
        year, month = text.split("-")
        year, month = int(year), int(month)
        if not 1 <= month <= 12:
            raise ValueError
        return year, month
    except ValueError:
        sys.exit(f"Bad month '{text}'. Use YYYY-MM, for example 2026-08.")


def month_range(start: tuple[int, int], end: tuple[int, int]):
    year, month = start
    while (year, month) <= end:
        yield year, month
        month += 1
        if month == 13:
            year, month = year + 1, 1


def recent_range():
    today = date.today()
    start_year = today.year
    start_month = today.month - 4

    # In January to April this lands below 1, so step back into last year
    if start_month < 1:
        start_month = start_month + 12
        start_year = start_year - 1

    return (start_year, start_month), (today.year, today.month)


def download(year: int, month: int, dest: Path) -> None:
    # month is NOT zero-padded in the BTS file name
    url = URL.format(year=year, month=month)
    print(f"Downloading {url}")
    req = urllib.request.Request(
        url, headers={"User-Agent": "flightops-intelligence/0.1"})
    with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    print(f"  saved {dest.stat().st_size / 1e6:.1f} MB")


def clean_to_gzip(zip_path: Path, out_path: Path) -> int:
    """Stream the CSV from the zip into a gzipped CSV. Returns the data-row count."""
    rows = 0
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if not names:
            sys.exit("No CSV found inside the zip.")
        with zf.open(names[0]) as src, gzip.open(out_path, "wb") as dst:
            header = src.readline().rstrip(b"\r\n")
            strip_trailing = header.endswith(b",")
            dst.write((header[:-1] if strip_trailing else header) + b"\n")
            for line in src:
                body = line.rstrip(b"\r\n")
                if strip_trailing and body.endswith(b","):
                    body = body[:-1]
                dst.write(body + b"\n")
                rows += 1
    print(
        f"  cleaned {rows:,} rows (trailing comma removed: {strip_trailing})")
    return rows


def s3_client(profile: str | None):
    try:
        import boto3
    except ImportError:
        sys.exit("boto3 is not installed. Run: pip install boto3")
    return boto3.Session(profile_name=profile).client("s3")


def already_in_s3(s3, bucket: str, key: str) -> bool:
    resp = s3.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1)
    return resp.get("KeyCount", 0) > 0


def process_month(year: int, month: int, args, s3) -> str:
    name = f"bts_ontime_{year}_{month:02d}.csv.gz"
    key = f"{args.prefix}/year={year}/month={month:02d}/{name}"
    print(f"\n=== {year}-{month:02d} ===")

    if args.dry_run:
        # Saved under the same folder layout as S3, so you can drag the top folder into the bucket.
        local_path = Path(args.out_dir) / key
        if local_path.exists() and not args.force:
            print(f"  {local_path} already exists, skipping")
            return "skipped"
    elif not args.force and already_in_s3(s3, args.bucket, key):
        print(f"  s3://{args.bucket}/{key} already exists, skipping")
        return "skipped"

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "bts.zip"
        try:
            download(year, month, zip_path)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                print("  not published by BTS yet (404), skipping")
                return "missing"
            raise
        if args.dry_run:
            out_path = Path(args.out_dir) / key
            out_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            out_path = Path(tmp) / name
        clean_to_gzip(zip_path, out_path)
        if args.dry_run:
            top = Path(args.out_dir) / args.prefix.split("/")[0]
            print(f"  dry run: saved {out_path}")
            print(
                f"  (to upload by hand, drag the folder '{top}' into the bucket's top level)")
        else:
            print(f"  uploading to s3://{args.bucket}/{key}")
            s3.upload_file(str(out_path), args.bucket, key)
            print("  done")
    return "loaded"


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--year", type=int, help="single month: year")
    p.add_argument("--month", type=int, choices=range(1, 13),
                   help="single month: month (1-12)")
    p.add_argument("--start", help="range start, YYYY-MM")
    p.add_argument("--end", help="range end, YYYY-MM (inclusive)")
    p.add_argument("--recent", action="store_true",
                   help="the last 5 calendar months, for the monthly run")
    p.add_argument("--bucket", help="S3 bucket (required unless --dry-run)")
    p.add_argument("--prefix", default="bronze/bts")
    p.add_argument("--profile", default=None,
                   help="AWS CLI profile name (optional)")
    p.add_argument("--dry-run", action="store_true",
                   help="save cleaned files locally, skip the upload")
    p.add_argument("--out-dir", default="out",
                   help="where --dry-run saves files (same folder layout as S3)")
    p.add_argument("--force", action="store_true",
                   help="process months even if they already exist")
    args = p.parse_args()

    single = args.year is not None or args.month is not None
    ranged = args.start is not None or args.end is not None
    if [single, ranged, args.recent].count(True) != 1:
        p.error("use one of: --year and --month, --start and --end, or --recent")
    if args.recent:
        start, end = recent_range()
        months = list(month_range(start, end))
    elif single:
        if args.year is None or args.month is None:
            p.error("--year and --month go together")
        months = [(args.year, args.month)]
    else:
        if not (args.start and args.end):
            p.error("--start and --end go together")
        start, end = parse_ym(args.start), parse_ym(args.end)
        if start > end:
            p.error("--start must not be after --end")
        months = list(month_range(start, end))

    if not args.dry_run and not args.bucket:
        p.error("--bucket is required unless --dry-run is set")

    s3 = None if args.dry_run else s3_client(args.profile)
    results: dict[str, list[str]] = {
        "loaded": [], "skipped": [], "missing": []}
    for year, month in months:
        results[process_month(year, month, args, s3)].append(
            f"{year}-{month:02d}")

    print("\nSummary")
    for status, items in results.items():
        print(f"  {status}: {len(items)} {', '.join(items)}")


if __name__ == "__main__":
    main()
