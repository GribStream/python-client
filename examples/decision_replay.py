"""How much does an assumed publication delay change a day-ahead backtest?"""

import csv
import math
from datetime import timedelta
from pathlib import Path
from statistics import mean

from _utils import parse_utc

DEADLINE = parse_utc("2026-12-10T20:00:00Z")
TARGETS = [parse_utc(f"2026-12-11T{h:02}:00:00Z") for h in range(0, 24, 3)]


def snapshot(rows, lag_minutes):
    """Use one initialization for all eight targets. Fail on partial coverage."""
    if lag_minutes < 0:
        raise ValueError("Publication delay must be nonnegative")
    cutoff = DEADLINE - timedelta(minutes=lag_minutes)
    eligible = {}
    for row in rows:
        run = parse_utc(row["forecasted_at"])
        valid = parse_utc(row["forecasted_time"])
        if run > cutoff or valid not in TARGETS:
            continue
        values = eligible.setdefault(run, {})
        if valid in values:
            raise ValueError(f"Duplicate forecast for {run} and {valid}")
        speed = math.hypot(float(row["u10_ms"]), float(row["v10_ms"]))
        if not math.isfinite(speed):
            raise ValueError(f"Invalid wind speed at {valid}")
        values[valid] = speed
    if not eligible:
        raise ValueError("No eligible forecast in this sample")
    run = max(eligible)
    if len(eligible[run]) != len(TARGETS):
        raise ValueError(f"Incomplete forecast at {run}")
    return run, eligible[run]


def main():
    with Path(__file__).with_name("montevideo-wind.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    fast, a = snapshot(rows, 90)
    slow, b = snapshot(rows, 150)
    print(f"December 11 UTC | 90 min ({fast:%H}Z) | 150 min ({slow:%H}Z) | difference in m/s")
    for t in TARGETS:
        print(f"       {t:%H}           {a[t]:5.2f}          {b[t]:5.2f}            {a[t]-b[t]:+.2f}")
    difference = mean(abs(a[t] - b[t]) for t in TARGETS)
    print(f"Mean absolute change over {len(TARGETS)} targets: {difference:.2f} m/s")


if __name__ == "__main__":
    main()
