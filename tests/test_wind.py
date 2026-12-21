import csv
import sys
import unittest
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(EXAMPLES))
from wind_revisions import revisions


class WindTests(unittest.TestCase):
    def setUp(self):
        with (EXAMPLES / "montevideo-wind.csv").open(newline="") as f:
            self.rows = list(csv.DictReader(f))

    def test_common_target(self):
        series = revisions(reversed(self.rows))
        self.assertEqual([round(speed, 2) for _, speed in series], [6.78, 7.88, 8.47, 8.91])

    def test_incomplete_input(self):
        with self.assertRaisesRegex(ValueError, "four"):
            revisions(self.rows[1:])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            revisions(self.rows + self.rows[:1])
