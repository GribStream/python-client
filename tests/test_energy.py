import csv
import math
import sys
import unittest
from pathlib import Path
from statistics import mean

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(EXAMPLES))
from decision_replay import TARGETS, snapshot
from energy import hourly, solar_kwh, sunlight, turbine_mw


def sample(name):
    with (EXAMPLES / name).open(newline="") as f:
        return list(csv.DictReader(f))


class EnergyTests(unittest.TestCase):
    def test_window_reset_and_energy_balance(self):
        rows = sample("denver-solar.csv")
        values = list(sunlight(reversed(rows)))
        self.assertAlmostEqual(values[1], 305.06)
        self.assertAlmostEqual(values[6], 985.92)
        for start in (0, 6):
            total = 6 * float(rows[start + 5]["mean_wm2"])
            self.assertAlmostEqual(sum(values[start:start + 6]), total)
        estimates = list(map(solar_kwh, values))
        self.assertEqual(estimates.count(4.0), 3)
        self.assertAlmostEqual(sum(estimates), 27.59, places=2)

    def test_incomplete_or_mixed_solar_run(self):
        rows = sample("denver-solar.csv")
        for invalid in (rows[1:], rows + rows[:1],
                        [dict(rows[0], forecasted_at="2026-06-21T06:00:00Z")] + rows[1:],
                        [dict(rows[0], mean_wm2="nan")] + rows[1:]):
            with self.assertRaises(ValueError):
                list(sunlight(invalid))

    def test_power_curve(self):
        self.assertEqual([turbine_mw(v) for v in (2, 3, 12, 24, 25)], [0, 0, 3, 3, 0])
        rows = hourly(sample("north-sea-wind.csv"), "u100_ms", "v100_ms")
        speeds = [math.hypot(u, v) for u, v in rows]
        self.assertAlmostEqual(mean(map(turbine_mw, speeds)), 0.291, places=3)
        self.assertAlmostEqual(turbine_mw(mean(speeds)), 0.246, places=3)

    def test_backtest_boundary(self):
        rows = sample("montevideo-wind.csv")
        fast, a = snapshot(reversed(rows), 90)
        slow, b = snapshot(rows, 150)
        self.assertEqual((fast.hour, slow.hour), (18, 12))
        self.assertEqual(snapshot(rows, 120)[0], fast)
        self.assertEqual(snapshot(rows, 121)[0], slow)
        change = mean(abs(a[t] - b[t]) for t in TARGETS)
        self.assertAlmostEqual(change, 0.47, places=2)

    def test_backtest_cannot_silently_mix_runs(self):
        rows = sample("montevideo-wind.csv")
        for data, lag in ((rows[:-1], 90), (rows + rows[-1:], 90), (rows, 1500), (rows, -1)):
            with self.assertRaises(ValueError):
                snapshot(data, lag)
