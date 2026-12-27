from datetime import datetime, timezone

import requests

URL = "https://nasstatus.faa.gov/api/airport-status-information"

# The moment we take the photo, in UTC, like 20261227T213000Z
now = datetime.now(timezone.utc)
stamp = now.strftime("%Y%m%dT%H%M%SZ")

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

# Peek at the first 500 characters
print(response.text[:500])
