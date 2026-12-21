"""Estimate solar output or wind power from a single GFS run.

Run with 'solar' or 'wind'. Add --live to fetch the same fields with API credits.
"""

import argparse
import csv
import math
from datetime import timedelta
from pathlib import Path
from statistics import mean

from gribstream import GribStreamClient

from _utils import parse_utc, require_api_key

RUN = "2026-06-21T12:00:00Z"
HOURS = range(1, 13)


def fetch(site):
    require_api_key()
    with GribStreamClient() as client:
        if site == "solar":
            point = client.coordinate(39.75, -105)
            fields = [client.variable("DSWRF", "surface", info="", alias="mean_wm2")]
        else:
            point = client.coordinate(59, 0)
            fields = [
                client.variable("UGRD", "100 m above ground", info="", alias="u100_ms"),
                client.variable("VGRD", "100 m above ground", info="", alias="v100_ms"),
            ]
        return client.runs(
            dataset="gfs",
            times_list=[RUN],
            coordinates=[point],
            variables=fields,
            min_lead_time="1h",
            max_lead_time="12h",
        )


def hourly(rows, *fields):
    """Require a complete single run before differencing or taking averages."""
    run = parse_utc(RUN)
    by_time = {}
    for row in rows:
        valid = parse_utc(row["forecasted_time"])
        if parse_utc(row["forecasted_at"]) != run or valid in by_time:
            raise ValueError(f"Unexpected run or duplicate hour at {valid}")
        values = tuple(float(row[field]) for field in fields)
        if not all(map(math.isfinite, values)):
            raise ValueError(f"Invalid {fields} at {valid}")
        by_time[valid] = values
    expected = [run + timedelta(hours=h) for h in HOURS]
    if set(by_time) != set(expected):
        raise ValueError("Expected leads 1 through 12 with no gaps")
    return [by_time[t] for t in expected]


def sunlight(rows):
    """Undo GFS's growing average over each six-hour block."""
    previous_total = 0.0
    for lead, (average,) in enumerate(hourly(rows, "mean_wm2"), start=1):
        hours = (lead - 1) % 6 + 1
        total = hours * average  # Wh/m² since the start of this block
        yield total - previous_total
        previous_total = 0.0 if hours == 6 else total


def solar_kwh(wh_m2):
    # Horizontal 6 kW array, 80% performance ratio, 4 kW inverter, one hour.
    return min(4.0, 6 * 0.8 * max(0, wh_m2) / 1000)


def turbine_mw(speed):
    """Illustrative 3 MW turbine with cut-in, rated and cut-out speeds in m/s."""
    if speed < 3 or speed >= 25:
        return 0.0
    if speed >= 12:
        return 3.0
    return 3 * (speed**3 - 3**3) / (12**3 - 3**3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", choices=["solar", "wind"])
    parser.add_argument("--live", action="store_true", help="Query the archive using API credits")
    args = parser.parse_args()
    if args.live:
        rows = fetch(args.site)
    else:
        filename = "denver-solar.csv" if args.site == "solar" else "north-sea-wind.csv"
        with Path(__file__).with_name(filename).open(newline="") as f:
            rows = list(csv.DictReader(f))

    if args.site == "solar":
        energy = list(sunlight(rows))
        print("Denver | lead | Wh/m² | estimated AC kWh")
        for lead, value in zip(HOURS, energy):
            print(f"         +{lead:02}   {value:6.1f}   {solar_kwh(value):.2f}")
        print(f"12 hours: {sum(energy):.1f} Wh/m², {sum(map(solar_kwh, energy)):.2f} kWh AC")
    else:
        speeds = [math.hypot(u, v) for u, v in hourly(rows, "u100_ms", "v100_ms")]
        print("North Sea | lead | 100 m wind (m/s) | turbine MW")
        for lead, speed in zip(HOURS, speeds):
            print(f"            +{lead:02}         {speed:.2f}            {turbine_mw(speed):.3f}")
        print(f"Mean power across 12 samples: {mean(map(turbine_mw, speeds)):.3f} MW")
        print(f"Power at the mean speed ({mean(speeds):.2f} m/s): {turbine_mw(mean(speeds)):.3f} MW")


if __name__ == "__main__":
    main()
