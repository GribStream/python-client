# Weather data examples

Install the client from the repository root with `python -m pip install .`. Run commands from that directory. The wind replay, payload builder and public catalog example work without a token. Other examples submit forecast requests using `GRIBSTREAM_API_KEY` and consume credits.

## Compare four forecasts for one hour

A wind operator wants to see how the outlook changed ahead of midnight UTC near Montevideo. Compare the **same valid time** across runs. Comparing the same lead time would move the target by six hours on every run.

```console
$ python examples/wind_revisions.py
GFS 10 m wind near Montevideo, valid 2026-12-11T00:00:00Z
00 UTC   6.78 m/s  ##############
06 UTC   7.88 m/s  ################
12 UTC   8.47 m/s  #################
18 UTC   8.91 m/s  ##################
Change from first to last run: +2.13 m/s
```

The [public sample](https://gribstream.com/ai/montevideo-wind.csv) contains NOAA GFS runs initialized on December 10, 2026 at a grid point near Montevideo (35° S, 56.25° W). The script computes speed from the two horizontal wind components with `math.hypot`. It rejects duplicate or missing runs for the target. These are 10 m forecasts. Estimating power requires hub-height winds and a turbine power curve.

Run `python examples/wind_revisions.py --live` to fetch archived runs at leads from 6 to 24 hours. To adapt the example, change the point, run times and target together and make sure the lead window includes the target for every run. The [AI guide](https://gribstream.com/ai#revisions) shows the companion chart.

## Replay a forecast decision

Run `python examples/as_of_backtest.py`. For Houston temperatures valid from 12 UTC on April 4, 2026 until midnight, it excludes all runs initialized after 00 UTC on April 4. Check the `forecasted_at` and `lead_hours` columns. If a decision was made at 00 UTC and you assume a three-hour publication delay, move the cutoff to 21 UTC on April 3. Label that delay as an assumption. Real availability depends on the file and ingestion history.

## Compare ensemble members

Run `python examples/ensemble_members.py`. Both bounds select the same GEFS initialization. For each valid time, compare the four requested members and check the number available before computing a spread. This subset illustrates differences among members. It cannot establish a calibrated event probability. Omitting `members` selects just the first member.

## Explore the API

| Script | What to look for |
| --- | --- |
| [catalog_discovery.py](catalog_discovery.py) | Public model names and ECMWF IFS selectors |
| [payload_builder.py](payload_builder.py) | Offline request body and shell command |
| [timeseries_rows.py](timeseries_rows.py) | Temperature rows sorted by valid time |
| [runs_forecast_aging.py](runs_forecast_aging.py) | Run time versus lead time |
| [selector_lookup_to_query.py](selector_lookup_to_query.py) | Copy a catalog selector into a query |
| [shared_parameter_timeseries.py](shared_parameter_timeseries.py) | Resolve wind speed to native components and an expression |
| [multimodel_shared_compare.py](multimodel_shared_compare.py) | Compare GFS and IFS temperatures in Celsius |
| [grid_filter.py](grid_filter.py) | Filter a grid with a server-side expression |
| [json_response.py](json_response.py) | Parse JSON |
| [ndjson_stream.py](ndjson_stream.py) | Process rows incrementally |

For native grid coordinates pass `include_metadata=["native_coordinate"]` to `timeseries` or `runs` where supported. Compare `native_lat` and `native_lon` with the requested point when interpreting differences between models.
