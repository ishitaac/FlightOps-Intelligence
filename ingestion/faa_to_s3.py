import os

import boto3
import requests
from datetime import datetime, timezone

os.makedirs("data", exist_ok=True)


URL = "https://nasstatus.faa.gov/api/airport-status-information"

BUCKET = "olenaglod-flightops-bronze"
# Sandbox on my Mac. GitHub sets PREFIX to "bronze"
PREFIX = os.environ.get("PREFIX", "sandbox/olena")

# The moment we take the photo, in UTC, like 20261227T213000Z
now = datetime.now(timezone.utc)
stamp = now.strftime("%Y%m%dT%H%M%SZ")
# The day, like 2026-12-27
day = now.strftime("%Y-%m-%d")

# Ask the FAA for the current status, and give up after 30 seconds
response = requests.get(URL, timeout=30)
print("Status code:", response.status_code,
      "Size in bytes:", len(response.content))

# Stop with an error if the FAA didn't answer properly
response.raise_for_status()

# Make sure this is really FAA data, not an error page
if "AIRPORT_STATUS_INFORMATION" not in response.text:
    raise ValueError("AIRPORT_STATUS_INFORMATION is absent")

# Save the photo, with its time in the file name
path = f"data/faa_nas_{stamp}.xml"
with open(path, "wb") as f:
    f.write(response.content)
print(f"Saved {path}")

# Upload the photo to S3
s3_key = f"{PREFIX}/faa_nas/dt={day}/faa_nas_{stamp}.xml"
s3 = boto3.client("s3")
s3.upload_file(path, BUCKET, s3_key)
print(f"Uploaded to s3://{BUCKET}/{s3_key}")
