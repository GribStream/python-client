# GribStream Python client

Retrieve weather forecasts for points or grids, compare archived model runs, and select ensemble members with the [GribStream API](https://gribstream.com/docs). The client supports Python 3.10+ and returns ordinary Python objects. Plotting packages are optional.

**How much can a forecast change in 18 hours?** Four GFS runs predicted 6.78, 7.88, 8.47 and 8.91 m/s for the same hour near Montevideo. [Reproduce the comparison offline](https://github.com/GribStream/python-client/tree/main/examples#compare-four-forecasts-for-one-hour) or run it against the archive.

## Try the forecasts in Google Colab

Open a notebook and choose **Runtime → Run all**. The three examples below include a small GFS sample and interactive controls. The default run needs no API key and uses no credits. Only the optional archive query uses GribStream credits.

| Experiment | Google Colab | Local command |
| --- | --- | --- |
| [Historical forecast backtesting](https://github.com/GribStream/python-client/tree/main/examples#backtest-a-day-ahead-decision) — which run could a 20 UTC decision use if delivery took an extra hour? | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/gfs-decision-backtest.ipynb) | `python examples/decision_replay.py` |
| [Solar generation](https://github.com/GribStream/python-client/tree/main/examples#solar-generation-in-denver) — when does a 4 kW inverter clip the output of a 6 kW array? | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/denver-solar-clipping.ipynb) | `python examples/energy.py solar` |
| [Offshore wind power](https://github.com/GribStream/python-client/tree/main/examples#wind-power-in-the-north-sea) — how much does averaging the wind before applying a turbine curve change the estimate? | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/north-sea-wind-power.ipynb) | `python examples/energy.py wind` |

### Wind power forecasts with windpowerlib

[How often should you sample a wind forecast?](notebooks/germany-wind.ipynb) · [Open in Colab](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/germany-wind.ipynb)

Compare hourly GFS wind with four samples a day for a 2.5 MW turbine. Try a second forecast run, switch between three German sites and compare AIFS, IFS and GFS at matching hours. The notebook includes both November 2026 snapshots. Only the optional archive check uses API credits.

### Solar power forecasts with pvlib

[AI vs. traditional weather models at ten German stations](notebooks/germany-solar.ipynb) · [Open in Colab](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/germany-solar.ipynb)

Compare ECMWF AIFS with six physics-based forecast products using November 2026 sunlight measurements. Change the station, forecast run or panel angle to see how the results change. The notebook includes the data and source licenses. Only the optional live queries require a GribStream token.

[Compare two ICON-EU forecasts for Freiburg](notebooks/icon-eu-solar.ipynb) · [Open in Colab](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/icon-eu-solar.ipynb)

Estimate hourly AC power for a 100 kW solar array. Convert DWD’s running radiation averages to hourly inputs for pvlib, then change the panel tilt and rerun the model. The sample is included. Only the optional API refresh uses credits.

### Read GFS directly from Amazon S3

[Compare 12 forecasts for the same hour near Denver](notebooks/gfs-denver-revisions.ipynb) · [Open in Colab](https://colab.research.google.com/github/GribStream/python-client/blob/main/notebooks/gfs-denver-revisions.ipynb)

Use NOAA’s GRIB2 indexes to read 11 MB from 6.39 GB of files and map the biggest change in the forecast near Denver. The notebook reads public data from AWS without credentials. An optional final cell checks the same points against the GribStream archive.

### Keep forecast revisions in DuckDB

Three consecutive GFS runs put the same Denver hour at **+0.40°C, −3.43°C and +5.50°C**. [Load the 12 runs with dlt and query both freezing crossings in DuckDB](https://github.com/GribStream/python-client/tree/main/examples#keep-forecast-revisions-in-duckdb). The sample runs offline. To repeat the analysis for another location and hour, use the optional GribStream archive query.

## Install

Install the [Python client from PyPI](https://pypi.org/project/gribstream/) with `python -m pip install gribstream`. To run the local scripts in the table above, install from the [source repository](https://github.com/GribStream/python-client).

```bash
git clone https://github.com/GribStream/python-client.git
cd python-client
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python examples/wind_revisions.py
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. For local development use `python -m pip install -e .`. The optional `python -m pip install -e '.[examples]'` adds the plotting dependencies for `skewtlogp.py`.

## Command line

Starting with version 0.2.0, `python -m pip install --upgrade gribstream` also installs the `gribstream` command. You can run it as `python -m gribstream` too.

Try these without a token. Both commands read public catalog data. The second prints the exact request body without fetching a forecast or using credits.

```bash
gribstream models --code gfs
gribstream forecast gfs --lat 40.7 --lon -74 --variable temperature --dry-run
```

For live data, set `GRIBSTREAM_API_TOKEN` to a [dashboard token](https://gribstream.com/app/dashboard). If you already use `GRIBSTREAM_API_KEY`, keep using it. It takes precedence when both are set.

```bash
gribstream quota
gribstream forecast gfs --lat 40.7 --lon -74 --variable temperature
gribstream forecast iconeu --lat 52 --lon 9 --variable wind_speed_10m --hours 6
```

Forecasts use [credits](https://gribstream.com/#pricing). The default window covers 24 hours starting at the next full UTC hour. The model determines which times are available. `temperature` means `temperature_2m` in kelvin. Other [shared parameters](https://gribstream.com/api/v2/catalog/shared-parameters) also work when the chosen dataset supports them.

Commands print JSON to standard output. Errors go to standard error with a nonzero exit code. Use `gribstream models` to list all datasets or `gribstream forecast --help` for options.

From 0.2.1, API requests identify the client and installed version in the HTTP
`User-Agent` header, for example `gribstream-python/0.2.1` or `gribstream-cli/0.2.1`.
GribStream uses this to measure adoption. The Python client respects a custom
`User-Agent` on a supplied `requests.Session`. There are no extra requests.

## Find a model without a token

Which NOAA datasets cover Houston and have a near-surface temperature field? Search the public catalog before constructing selectors by hand.

```python
from gribstream import GribStreamClient

with GribStreamClient() as client:
    candidates = client.list_datasets(
        provider="NOAA",
        region={"minLat": 29.7, "maxLat": 29.8, "minLon": -95.4, "maxLon": -95.3},
        shared_parameter="temperature_2m",
        sort_by="resolution",
        limit=5,
    )
    for dataset in candidates:
        field = dataset["discovery"]["parameter"]
        print(dataset["code"], field["match"], field["request"])
```

The results can include analyses as well as forecasts. Check coverage, units and the match details before comparing models. Add `forecast_time` with a UTC timestamp to filter by nominal horizon. A catalog match cannot establish that a particular file has arrived.

### Which model fits the question?

| Task | Where to start |
| --- | --- |
| Compare two global forecasts at the same lead time | [NOAA GFS](https://gribstream.com/models/gfs) and [ECMWF IFS](https://gribstream.com/models/ifsoper). Check the initialization times and unit conversions in [the comparison script](https://github.com/GribStream/python-client/blob/main/examples/multimodel_shared_compare.py). |
| Check a short-range forecast in the contiguous US | [HRRR](https://gribstream.com/models/hrrr) gives an individual model forecast. [NBM](https://gribstream.com/models/nbm) gives a blend. Keep both separate from observations. |
| Measure how much members disagree within a run | Select explicit [GEFS](https://gribstream.com/models/gefsatmos) members and align them by valid time in [the ensemble example](https://github.com/GribStream/python-client/blob/main/examples/ensemble_members.py). |
| Compare regional forecasts for a site in France | Check [ICON-EU](https://gribstream.com/models/iconeu) and [AROME France](https://gribstream.com/models/aromefrance) for coverage, overlapping lead times and the exact level you need. |

## Fetch six hours of GFS temperature

[Inspect the GFS temperature field in the request builder](https://gribstream.com/request-builder?dataset=gfs&variable=TMP&level=2+m+above+ground&info=). The link selects the field. The code below supplies Houston and the historical dates.

Create a token in the [dashboard](https://gribstream.com/app/dashboard) and set `GRIBSTREAM_API_TOKEN` in your environment. The existing `GRIBSTREAM_API_KEY` variable still works and takes precedence if both are set. An explicit `api_key=` overrides both. Forecast queries consume credits. Keep tokens out of source files and prompts.

```python
from gribstream import GribStreamClient

with GribStreamClient() as client:
    rows = client.timeseries(
        dataset="gfs",
        from_time="2026-04-04T00:00:00Z",
        until_time="2026-04-04T06:00:00Z",
        coordinates=[client.coordinate(29.7604, -95.3698, "Houston")],
        variables=[client.variable("TMP", "2 m above ground", info="", alias="temp_k")],
        min_lead_time="0h",
        max_lead_time="24h",
    )

for row in sorted(rows, key=lambda r: r["forecasted_time"]):
    print(row["forecasted_time"], round(float(row["temp_k"]) - 273.15, 1), "°C")
```

CSV is the default. Values in each row are strings. For JSON use `accept=gribstream.JSON`. For large tables use `stream=True` with CSV or `gribstream.NDJSON` and consume the iterator within the client context. With `raw=True` the caller owns the HTTP response and must close it. Set `GRIBSTREAM_BASE_URL` only for a trusted alternate deployment.

## Choose the time axis

| Question | Method | Time selection |
| --- | --- | --- |
| What was forecast for each hour? | `timeseries` | Valid times from `from_time` up to but excluding `until_time` |
| What did each successive run predict? | `runs` | Initialization times from `forecasted_from` through `forecasted_until`, both inclusive |
| Which runs were initialized by a historical cutoff? | `timeseries` with `as_of` | Excludes runs initialized after that cutoff |

Use `times_list` instead of a range for specific timestamps on the corresponding axis. Equal bounds on `runs` select a single initialization. Pass timezone-aware datetimes or ISO 8601 strings with an explicit offset. For compatibility, naive datetimes are treated as UTC.

For historical simulations, a run initialized at 06 UTC might still have been processing at 08 UTC. To reproduce an operational decision, use recorded arrival times or clearly label your publication-lag assumption. Neither `as_of` nor `index_updated_at` proves first availability.

## Next steps

- [Find exact selectors](https://github.com/GribStream/python-client/blob/main/examples/selector_lookup_to_query.py) or [resolve a shared variable across models](https://github.com/GribStream/python-client/blob/main/examples/multimodel_shared_compare.py). Selector names, levels and info strings are case-sensitive.
- [Run the examples](https://github.com/GribStream/python-client/tree/main/examples) for ensembles, historical backtests, filtering and streaming.
- Ask an AI assistant to [validate a request using GribStream MCP](https://github.com/GribStream/gribstream-mcp) before querying the API.
- See the [API quickstart](https://gribstream.com/quickstart) and [OpenAPI contract](https://gribstream.com/docs/openapi.yaml) for response columns and request options.

## License

[MIT](https://github.com/GribStream/python-client/blob/main/LICENSE) © 2026 GribStream.
