# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GribStream
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Keep 12 GFS forecasts for one hour in DuckDB. Tested on Python 3.12.

    python -m pip install "dlt[duckdb]==1.34.0" "duckdb==2.0.1" "gribstream==0.2.0"
    python gfs_revisions.py
    python gfs_revisions.py --live
    python gfs_revisions.py --live --lat 42.25 --lon -71 --valid 2022-12-22T17:00:00Z

The default uses embedded NOAA data. Each --live run makes up to 12 metered
requests using GRIBSTREAM_API_TOKEN. See https://gribstream.com/quickstart
"""
import argparse
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("RUNTIME__DLTHUB_TELEMETRY", "false")

import dlt
import duckdb

DENVER = (39.75, -105.0, datetime(2022, 12, 22, tzinfo=timezone.utc))
# NOAA/NCEP GFS 0.25 degree GRIB2, 2 m TMP, leads 72h to 6h. Extraction:
# https://github.com/GribStream/python-client/blob/main/notebooks/gfs-denver-revisions.ipynb
NOAA_C = (3.80970703, 6.42228516, 6.50023438, 5.76777344, 3.49802734,
          4.66689453, 0.40388672, -3.42767578, 5.49714844, 5.84855469,
          6.41771484, 6.14255859)
KEY = ["source", "model", "lat", "lon", "variable", "run_utc", "valid_utc"]


def utc(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cycles(valid):
    """Twelve six-hourly GFS initializations strictly before the target."""
    latest_lead = valid.hour % 6 or 6
    for lead in range(latest_lead + 66, 0, -6):
        yield valid - timedelta(hours=lead), lead


def fetch(client, target, run, lead):
    lat, lon, valid = target
    rows = client.runs(
        "gfs", times_list=[utc(run)], min_lead_time=f"{lead}h",
        max_lead_time=f"{lead}h", coordinates=[{"lat": lat, "lon": lon}],
        variables=[{"name": "TMP", "level": "2 m above ground",
                    "info": "", "alias": "t2m"}],
    )
    if len(rows) != 1:
        raise ValueError(f"Expected one row for {utc(run)}, got {len(rows)}")
    point = rows[0]
    if (point["forecasted_at"], point["forecasted_time"], float(point["lat"]),
            float(point["lon"])) != (utc(run), utc(valid), lat, lon):
        raise ValueError(f"Unexpected coordinates or times for {utc(run)}")
    value = float(point["t2m"]) - 273.15
    if not math.isfinite(value):
        raise ValueError(f"Missing temperature for {utc(run)}")
    return value


def revisions(target, client=None):
    lat, lon, valid = target
    for i, (run, lead) in enumerate(cycles(valid)):
        fields = dict(model="gfs", variable="t2m", lat=lat, lon=lon,
                      run_utc=run, valid_utc=valid, lead_hours=lead)
        if target == DENVER:
            yield dict(fields, source="noaa", temp_c=NOAA_C[i])
        if client is not None:
            if i:
                time.sleep(0.35)
            yield dict(fields, source="gribstream", temp_c=fetch(client, target, run, lead))


CROSSINGS = """
WITH ordered AS (
    SELECT run_utc, temp_c, lag(temp_c) OVER (ORDER BY run_utc) AS previous_c
    FROM weather.revisions
    WHERE source = ? AND lat = ? AND lon = ? AND valid_utc = ?
      AND model = 'gfs' AND variable = 't2m'
)
SELECT run_utc, previous_c, temp_c FROM ordered
WHERE (previous_c < 0) <> (temp_c < 0)
ORDER BY run_utc
"""
COMPARE = """
SELECT count(*), max(abs(a.temp_c - b.temp_c))
FROM weather.revisions a JOIN weather.revisions b
USING (model, lat, lon, variable, run_utc, valid_utc)
WHERE a.source = 'noaa' AND b.source = 'gribstream'
  AND a.lat = ? AND a.lon = ? AND a.valid_utc = ?
  AND a.model = 'gfs' AND a.variable = 't2m'
"""


def load(target, client=None):
    # Validate the full set before staging anything in dlt.
    rows = list(revisions(target, client))
    path = Path("gfs_revisions.duckdb").resolve()
    pipeline = dlt.pipeline(
        pipeline_name="gfs_revisions", pipelines_dir=str(path.parent / ".gfs_revisions"),
        destination=dlt.destinations.duckdb(str(path)), dataset_name="weather",
    )
    pipeline.run(rows, table_name="revisions", primary_key=KEY, write_disposition="merge")
    source = "gribstream" if client is not None else "noaa"
    lat, lon, valid = target
    with duckdb.connect(str(path), read_only=True) as db:
        db.execute("SET TimeZone='UTC'")
        runs = db.execute("""
            SELECT run_utc FROM weather.revisions
            WHERE source = ? AND lat = ? AND lon = ? AND valid_utc = ?
              AND model = 'gfs' AND variable = 't2m' ORDER BY run_utc
        """, [source, *target]).fetchall()
        if runs != [(run,) for run, _ in cycles(valid)]:
            raise RuntimeError(f"Expected 12 distinct GFS runs for {utc(valid)}")
        print(f"{source} | {len(runs)} GFS runs at ({lat}, {lon}) for {utc(valid)}")
        changes = db.execute(CROSSINGS, [source, *target]).fetchall()
        if not changes:
            print("No freezing crossings between successive runs.")
        for run, previous, current in changes:
            print(f"{utc(run)}  {previous:+.2f} to {current:+.2f} °C")
        if target == DENVER and client is not None:
            pairs, error = db.execute(COMPARE, target).fetchone()
            if pairs != 12 or error is None or error > 0.01:
                raise ValueError(f"Check the comparison: {pairs} matches, max error {error}")
            print(f"{pairs} pairs. Largest absolute difference {error:.8f} °C")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--live", action="store_true", help="Use GribStream credits")
    parser.add_argument("--lat", type=float, default=DENVER[0])
    parser.add_argument("--lon", type=float, default=DENVER[1])
    parser.add_argument("--valid", default=utc(DENVER[2]),
                        help="Forecast hour in UTC, YYYY-MM-DDTHH:00:00Z")
    args = parser.parse_args(argv)
    try:
        valid = datetime.strptime(args.valid, "%Y-%m-%dT%H:00:00Z").replace(tzinfo=timezone.utc)
    except ValueError:
        parser.error("Use a full UTC hour, e.g. 2022-12-22T17:00:00Z.")
    if not (-90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        parser.error("Latitude must be in [-90, 90] and longitude in [-180, 180].")
    target = args.lat, args.lon, valid
    if not args.live:
        if target != DENVER:
            parser.error("The embedded data covers only the Denver example. Custom targets require --live.")
        load(target)
        return

    token = os.getenv("GRIBSTREAM_API_TOKEN", "").strip()
    if not token:
        parser.error("Set GRIBSTREAM_API_TOKEN or omit --live for the NOAA example.")
    from gribstream import GribStreamClient

    with GribStreamClient(api_key=token, retries=0) as client:
        load(target, client)


if __name__ == "__main__":
    main()
