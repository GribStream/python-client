"""Offline integration checks for the optional dlt and DuckDB example."""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
try:
    import gfs_revisions as gfs
except ModuleNotFoundError as exc:
    if exc.name not in {"dlt", "duckdb"}:
        raise
    raise unittest.SkipTest("Install dlt[duckdb] to test the GFS pipeline") from exc


class RevisionsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(directory.name)

    def test_repeat_load_keeps_both_crossings(self):
        with redirect_stdout(io.StringIO()) as output:
            gfs.main([])
            gfs.main([])
        self.assertEqual(output.getvalue().count("12 GFS runs"), 2)
        with gfs.duckdb.connect("gfs_revisions.duckdb", read_only=True) as db:
            rows = db.execute(gfs.CROSSINGS, ["noaa", *gfs.DENVER]).fetchall()
        self.assertEqual(
            [(gfs.utc(run), round(a, 2), round(b, 2)) for run, a, b in rows],
            [("2022-12-20T18:00:00Z", 0.40, -3.43), ("2022-12-21T00:00:00Z", -3.43, 5.50)],
        )

    @patch("gfs_revisions.time.sleep", new=lambda delay: None)
    @patch("gribstream.GribStreamClient.runs")
    @patch.dict(os.environ, GRIBSTREAM_API_TOKEN="test-only")
    def test_live_comparison_and_custom_target_share_one_table(self, runs):
        def response(dataset, *, times_list, min_lead_time, max_lead_time, coordinates, variables):
            self.assertEqual(dataset, "gfs")
            self.assertEqual(min_lead_time, max_lead_time)
            self.assertEqual(variables[0]["alias"], "t2m")
            return [dict(coordinates[0], forecasted_at=times_list[0], forecasted_time=valid,
                         t2m=round(next(temperatures) + 273.15, 4))]

        runs.side_effect = response
        valid = gfs.utc(gfs.DENVER[2])
        temperatures = iter(gfs.NOAA_C)
        with redirect_stdout(io.StringIO()) as output:
            gfs.main(["--live"])
        self.assertIn("12 pairs", output.getvalue())

        valid = "2022-12-22T17:00:00Z"
        temperatures = iter([1.0] * 12)
        with redirect_stdout(io.StringIO()) as output:
            gfs.main(["--live", "--lat", "42.25", "--lon", "-71", "--valid", valid])
        self.assertIn("No freezing crossings", output.getvalue())
        self.assertNotIn("12 pairs", output.getvalue())
        self.assertEqual(runs.call_count, 24)
        self.assertEqual(runs.call_args_list[12].kwargs["times_list"], ["2022-12-19T18:00:00Z"])
        self.assertEqual(runs.call_args_list[12].kwargs["min_lead_time"], "71h")
        self.assertEqual(runs.call_args.kwargs["times_list"], ["2022-12-22T12:00:00Z"])
        self.assertEqual(runs.call_args.kwargs["min_lead_time"], "5h")
        # Change one part of the key at a time, then reload the same series.
        for lat, valid in [(43, valid), (43, "2022-12-23T17:00:00Z"), (43, "2022-12-23T17:00:00Z")]:
            temperatures = iter([1.0] * 12)
            with redirect_stdout(io.StringIO()):
                gfs.main(["--live", "--lat", str(lat), "--lon", "-71", "--valid", valid])
        with gfs.duckdb.connect("gfs_revisions.duckdb", read_only=True) as db:
            counts = db.execute("""
                SELECT count(*) FROM weather.revisions GROUP BY source, lat, lon, valid_utc
            """).fetchall()
            self.assertEqual(counts, [(12,)] * 5)

    def test_reject_bad_responses(self):
        lat, lon, valid = gfs.DENVER
        run, lead = next(gfs.cycles(valid))
        row = dict(lat=lat, lon=lon, forecasted_at=gfs.utc(run), forecasted_time=gfs.utc(valid), t2m=273.15)
        for rows in ([], [row, row], [dict(row, t2m="NaN")], [dict(row, lat=0)],
                     [dict(row, forecasted_at=gfs.utc(valid))], [dict(row, forecasted_time=gfs.utc(run))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                client = Mock()
                client.runs.return_value = rows
                gfs.fetch(client, gfs.DENVER, run, lead)

    @patch.dict(os.environ, GRIBSTREAM_API_TOKEN="test-only")
    @patch("gribstream.GribStreamClient")
    def test_invalid_arguments_never_make_requests(self, client):
        with patch.dict(os.environ, GRIBSTREAM_API_TOKEN=""), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            gfs.main(["--live"])
        for args in (["--lat", "42"], ["--live", "--lat", "nan"],
                     ["--live", "--valid", "2022-12-22T00:30:00Z"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                gfs.main(args)
        client.assert_not_called()
