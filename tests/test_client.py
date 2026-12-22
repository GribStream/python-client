"""Exercise the real requests transport with a local HTTP fixture. No API key required."""

import datetime as dt
import gzip
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from gribstream import CSV, JSON, NDJSON, GribStreamApiError, GribStreamClient


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.last = (self.path, self.headers, None)
        self.reply(JSON, b'[{"code":"gfs"}]')

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.last = (self.path, self.headers, data)
        if self.path.endswith("/busy/runs"):
            self.reply(JSON, b'{"error":"limit"}', status=429)
        elif self.headers["Accept"] == NDJSON:
            self.reply(NDJSON, b'{"a":1}\n\n{"a":2}\n')
        elif self.headers["Accept"] == JSON:
            self.reply(JSON, b'[{"a":1}]')
        else:
            self.reply(CSV, gzip.compress(b'a,b\r\n1,"two, three"\r\n'), compressed=True)

    def reply(self, content_type, body, status=200, compressed=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if status == 429:
            self.send_header("Retry-After", "4")
        if compressed:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = HTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.http.server_close)
        thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.http.shutdown)

    def setUp(self):
        self.client = GribStreamClient("fixture", base_url=f"http://127.0.0.1:{self.http.server_port}", retries=0)
        self.client.session.trust_env = False
        self.addCleanup(self.client.close)
        self.point = dict(coordinates=[self.client.coordinate(29.76, -95.37)],
                          variables=[self.client.variable("TMP", "2 m above ground", alias="temp_k")])
        self.t = "2026-04-04T00:00:00Z"

    def test_catalog_filters_without_bearer(self):
        result = self.client.list_datasets(
            code=["gfs", "hrrr"], provider="NOAA", is_ensemble=False, tag=["a", "b"],
            region={"minLat": -10, "maxLat": 0, "minLon": 175, "maxLon": -175},
            shared_parameter="temperature_2m", sort_by="resolution", limit=5,
            forecast_time=dt.datetime.fromisoformat("2026-04-04T02:00:00+02:00"),
        )
        self.assertEqual(result, [{"code": "gfs"}])
        path, headers, _ = self.http.last
        self.assertNotIn("Authorization", headers)
        self.assertEqual(urlsplit(path).path, "/api/v2/catalog/datasets")
        self.assertEqual(parse_qs(urlsplit(path).query), {
            "code": ["gfs,hrrr"], "provider": ["NOAA"], "is_ensemble": ["false"], "tag": ["a,b"],
            "minLat": ["-10"], "maxLat": ["0"], "minLon": ["175"], "maxLon": ["-175"],
            "shared_parameter": ["temperature_2m"], "sort_by": ["resolution"],
            "limit": ["5"], "forecast_time": [self.t],
        })

    def test_bad_region(self):
        with self.assertRaisesRegex(ValueError, "minLat"):
            self.client.list_datasets(region={"minLat": 0})

    def test_valid_time_and_cutoff(self):
        rows = self.client.timeseries("gfs", times_list=[self.t], as_of="2026-04-03T12:00:00Z",
                                      include_metadata=["native_coordinate"], **self.point)
        path, headers, body = self.http.last
        self.assertEqual(path, "/api/v2/gfs/timeseries")
        self.assertEqual(headers["Authorization"], "Bearer fixture")
        self.assertEqual(body, dict(self.point, timesList=[self.t], asOf="2026-04-03T12:00:00Z",
                                    includeMetadata=["native_coordinate"]))
        self.assertEqual(rows, [{"a": "1", "b": "two, three"}])

    def test_single_run(self):
        rows = self.client.runs("gefsatmos", forecasted_from=self.t, forecasted_until=self.t,
                                min_lead_time=dt.timedelta(hours=3), members=[0, 1],
                                include_metadata=["index_updated_at"], accept=JSON, **self.point)
        path, headers, body = self.http.last
        self.assertEqual(path, "/api/v2/gefsatmos/runs")
        self.assertEqual(headers["Accept"], JSON)
        self.assertEqual(rows, [{"a": 1}])
        self.assertEqual(body, dict(self.point, forecastedFrom=self.t, forecastedUntil=self.t,
                                    minLeadTime="3h", members=[0, 1], includeMetadata=["index_updated_at"]))

    def test_invalid_payloads(self):
        for args in [dict(times_list=[]), dict(from_time=self.t),
                     dict(times_list=[self.t], from_time=self.t),
                     dict(times_list=[self.t], include_metadata="native_coordinate")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.client.build_timeseries_payload(**args, **self.point)

    def test_stream_csv(self):
        self.assertEqual(list(self.client.query("gfs", "runs", {}, stream=True)),
                         [{"a": "1", "b": "two, three"}])

    def test_ndjson(self):
        for stream in [False, True]:
            self.assertEqual(list(self.client.query("gfs", "runs", {}, accept=NDJSON, stream=stream)),
                             [{"a": 1}, {"a": 2}])

    def test_retry_after(self):
        with self.assertRaises(GribStreamApiError) as error:
            self.client.query("busy", "runs", {}, stream=True)
        self.assertEqual(error.exception.status_code, 429)
        self.assertIn("Retry-After: 4s", str(error.exception))

    def test_token_selection(self):
        for key, token, explicit, expected in [
            ("", " token ", None, "token"),
            ("  ", "token", None, "token"),
            ("key", "", None, "key"),
            ("key", "token", None, "key"),
            ("key", "token", "explicit", "explicit"),
            ("key", "token", "", None),
        ]:
            env = {"GRIBSTREAM_API_KEY": key, "GRIBSTREAM_API_TOKEN": token}
            with self.subTest(key=key, token=token, explicit=explicit), patch.dict(os.environ, env):
                with GribStreamClient(api_key=explicit) as client:
                    self.assertEqual(client.api_key, expected)

    def test_missing_token(self):
        with patch.dict(os.environ, {"GRIBSTREAM_API_KEY": "", "GRIBSTREAM_API_TOKEN": ""}), GribStreamClient() as client:
            with self.assertRaisesRegex(ValueError, "GRIBSTREAM_API_KEY"):
                client.query("gfs", "runs", {})
