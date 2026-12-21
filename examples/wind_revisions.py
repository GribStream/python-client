"""Compare GFS 10 m wind revisions near Montevideo for one valid hour.

Run offline by default. --live queries the four archived model runs using
the selected API key and consumes credits. See examples/README.md.
"""

import argparse
import csv
import math
from pathlib import Path

from gribstream import GribStreamClient

from _utils import parse_utc, require_api_key

VALID = "2026-12-11T00:00:00Z"
RUNS = [f"2026-12-10T{hour:02d}:00:00Z" for hour in (0, 6, 12, 18)]


def fetch():
    require_api_key()
    with GribStreamClient() as client:
        return client.runs(
            dataset="gfs",
            times_list=RUNS,
            coordinates=[client.coordinate(-35, -56.25)],
            variables=[
                client.variable("UGRD", "10 m above ground", info="", alias="u10_ms"),
                client.variable("VGRD", "10 m above ground", info="", alias="v10_ms"),
            ],
            min_lead_time="6h",
            max_lead_time="24h",
        )


def revisions(rows):
    speeds = {}
    target = parse_utc(VALID)
    for row in rows:
        if parse_utc(row["forecasted_time"]) != target:
            continue
        run = parse_utc(row["forecasted_at"])
        if run in speeds:
            raise ValueError(f"Duplicate wind forecast for {run}")
        speeds[run] = math.hypot(float(row["u10_ms"]), float(row["v10_ms"]))
    if set(speeds) != {parse_utc(t) for t in RUNS}:
        raise ValueError("Expected all four GFS runs for the target hour")
    return sorted(speeds.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use API credits to fetch archived runs")
    if parser.parse_args().live:
        series = revisions(fetch())
    else:
        with Path(__file__).with_name("montevideo-wind.csv").open(newline="") as f:
            series = revisions(csv.DictReader(f))

    print(f"GFS 10 m wind near Montevideo, valid {VALID}")
    for run, speed in series:
        print(f"{run:%H} UTC  {speed:5.2f} m/s  {'#' * round(speed * 2)}")
    print(f"Change from first to last run: {series[-1][1] - series[0][1]:+.2f} m/s")


if __name__ == "__main__":
    main()
