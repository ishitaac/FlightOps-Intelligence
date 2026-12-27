# FAA NAS Status Poller

Collects the FAA's live airport status every 15 minutes and saves each answer, unchanged, to S3.

| Item | Value |
|---|---|
| Script | `ingestion/faa_to_s3.py` |
| Schedule | `.github/workflows/faa_poller.yml`, at minutes 7, 22, 37 and 52 of every hour |
| Source | `https://nasstatus.faa.gov/api/airport-status-information` (XML, no key needed) |
| Target | `s3://olenaglod-flightops-bronze/bronze/faa_nas/dt=YYYY-MM-DD/faa_nas_<UTC time>.xml` |
| Owner | Olena |

## Why a poller

The feed only shows what is true right now. It has no history, so a status we don't save is gone from the feed. Saving it every 15 minutes builds our own history. A missed run leaves a gap that cannot be backfilled from this feed.

## What the script does

1. Takes the current time in UTC. It is used for the folder and the file name.
2. Downloads the feed, with a 30-second timeout.
3. Stops with an error if the FAA does not answer properly, or if the answer does not contain `AIRPORT_STATUS_INFORMATION` (for example, a maintenance page).
4. Saves the XML in the local `data/` folder.
5. Uploads the same file to S3. Every file has its own time in the name, so nothing is overwritten.

## What is in the data

| Section (`Delay_type` / `Name`) | Content | Main fields |
|---|---|---|
| Ground Stop Programs | Flights to an airport are held at their origin until the stop ends | `ARPT`, `Reason`, `End_Time` |
| Ground Delay Programs | Flights to an airport are held at their origin and given later departure times | `ARPT`, `Reason`, `Avg`, `Max` |
| Airspace Flow Programs | Delays for flights crossing a busy area | `CTL_Element`, `Reason`, start and end times, `Avg` |
| General Arrival/Departure Delay Info | Current delays at an airport | `ARPT`, `Reason`, type, `Min`, `Max`, `Trend` |
| Airport Closures | Closures and restrictions | `ARPT`, `Reason`, `Start`, `Reopen` |

Good to know when loading this into Snowflake:

- **A section with nothing active is missing from the file.** For example, no Ground Stop Programs section means no ground stops at that moment, not an error.
- **Delays are text**, such as `2 hours and 5 minutes`. They need converting to minutes in silver.
- **Ground stop end times are in local time**, such as `4:30 pm MST`, while most other times are UTC. Convert them in silver.
- **`Update_Time` is the FAA's own time (GMT).** The time in our file name is when we asked. Keep both.
- **Closures include partial ones**, such as "closed to non-scheduled general aviation". Read `Reason` before counting an airport as closed.
- **The same event appears in many files**, because it is still active at the next poll. Don't count rows as separate events.

## Run it on your computer

```bash
pip install -r ingestion/requirements.txt
python ingestion/faa_to_s3.py
```

You need AWS credentials for the bucket. By default the file goes to `sandbox/olena/`. To use your own sandbox:

```bash
PREFIX=sandbox/<name> python ingestion/faa_to_s3.py
```

Only the GitHub workflow should write to `bronze/`. It sets `PREFIX=bronze`.

## Run it on GitHub

- The schedule runs only from `main`, and the AWS role `github-flightops-poller` trusts only `main`. No AWS keys are stored in GitHub.
- To start a run by hand: **Actions > FAA status poller > Run workflow**, on branch `main`.
- To check it: look for green runs in **Actions**, and for new files in today's `bronze/faa_nas/dt=.../` folder.

## If something goes wrong

| What you see | Likely cause |
|---|---|
| `AIRPORT_STATUS_INFORMATION is absent` | The FAA sent something other than the feed. Usually temporary, so check the next run. |
| `HTTPError` or a timeout | The FAA site is down or slow. The next run tries again. |
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` | The workflow ran from a branch other than `main`. |
| `AccessDenied` on upload | `PREFIX` is not `bronze`, or the role's policy does not allow that path. |
| Runs are late or missing | GitHub can delay or drop scheduled runs when it is busy. |
| Runs stopped completely | GitHub turns off schedules in public repos after 60 days without activity. Turn it on again in **Actions**. |

## Next

- [ ] Check the first run on GitHub
- [ ] Bronze table and `COPY INTO` for the XML files
- [ ] Silver: one row per airport, program and poll time, with delays in minutes
