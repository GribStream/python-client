# Weather data examples

Install the client from the repository root with `python -m pip install .`. Run commands from that directory. Both wind replays, the energy examples, the DuckDB sample, the payload builder and the public catalog example work without a token. Adding `--live` to a replay that supports it uses API credits. Other examples submit forecast requests using `GRIBSTREAM_API_TOKEN` (or the existing `GRIBSTREAM_API_KEY`) and consume credits.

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

## Keep forecast revisions in DuckDB

At 5 p.m. MST on December 21, 2022, would Denver be below freezing? Three successive NOAA GFS runs gave three different temperatures for that hour. A table keyed only by location and forecast hour would overwrite the earlier answers.

[Run the pipeline](gfs_revisions.py) twice from the repository root. The optional packages below were tested on Python 3.12. The embedded NOAA data needs no API key.

```bash
python -m pip install "dlt[duckdb]==1.34.0" "duckdb==2.0.1"
python examples/gfs_revisions.py
python examples/gfs_revisions.py
```

Both runs print the same result.

```text
noaa | 12 GFS runs at (39.75, -105.0) for 2022-12-22T00:00:00Z
2022-12-20T18:00:00Z  +0.40 to -3.43 °C
2022-12-21T00:00:00Z  -3.43 to +5.50 °C
```

The first timestamp on each crossing line identifies the **new model run**. At 18 UTC on December 20, the forecast dropped below 0°C. Six hours later it rose by 8.92°C. Both forecasts were for midnight UTC on December 22. The [source notebook](../notebooks/gfs-denver-revisions.ipynb) extracts the 2 m temperatures from NOAA GRIB2 files. Checking the actual temperature would require observations.

dlt writes `gfs_revisions.duckdb` and keeps pipeline state in `.gfs_revisions/` in the working directory. The merge key includes source, model, coordinates, variable, run time and valid time. A second load updates the same 12 rows. To see the largest change, open the database in DuckDB and run this query.

```sql
SET TimeZone = 'UTC';
WITH changes AS (
    SELECT run_utc, lead_hours, temp_c,
           temp_c - lag(temp_c) OVER (ORDER BY run_utc) AS delta_c
    FROM weather.revisions
    WHERE source = 'noaa' AND model = 'gfs' AND variable = 't2m'
      AND lat = 39.75 AND lon = -105
      AND valid_utc = TIMESTAMPTZ '2022-12-22 00:00:00+00'
)
SELECT run_utc, lead_hours, round(temp_c, 2) AS forecast_c, round(delta_c, 2) AS change_c
FROM changes ORDER BY abs(delta_c) DESC NULLS LAST LIMIT 1;
```

### Query the archive for another location or hour

Install the client with `python -m pip install .` and set [GRIBSTREAM_API_TOKEN](https://gribstream.com/quickstart) in your environment. **Each command below uses credits for up to 12 requests**, including on repeat runs. The first checks Denver against the NOAA sample within 0.01°C. The second stores a separate series near Boston and skips the Denver comparison.

```bash
python examples/gfs_revisions.py --live
python examples/gfs_revisions.py --live --lat 42.25 --lon -71 --valid 2022-12-22T17:00:00Z
```

Choose an archived UTC hour with all 12 preceding GFS cycles available. The Boston example uses the runs from December 19 at 18 UTC through December 22 at 12 UTC. The leads shrink from 71 to 5 hours to keep the target fixed at 17 UTC. Each request selects one initialization and one lead. If a run is missing or the returned times or location differ, the script stops before writing the batch. For a decision backtest, also account for when each run became available.

## Backtest a day-ahead decision

A desk freezes its December 11 inputs at **20 UTC on December 10**. A run stamped 18 UTC qualifies if the files take 90 minutes to arrive. At 150 minutes they arrive at 20:30, too late. Run [decision_replay.py](decision_replay.py) with `python examples/decision_replay.py` to see what changes in the same Montevideo sample.

| Assumed delay | Latest eligible run | Wind at 18 UTC on December 11 |
| --- | --- | ---: |
| 90 minutes | December 10 at 18 UTC | 7.35 m/s |
| 150 minutes | December 10 at 12 UTC | 6.54 m/s |

The mean absolute difference over eight matched targets is **0.47 m/s**. The later run goes higher at five targets and lower at three. This measures sensitivity to the delay assumption. Scoring accuracy requires observations.

For a machine learning backtest, keep the decision time, run time and valid time with every input. Replace the assumed delay with the time **each required file** became available to your system. Decide in advance whether to skip an incomplete run or fall back to an older one. The script stops on partial coverage so that a silent substitution cannot change the result.

## Solar generation in Denver

Run `python examples/energy.py solar`. How often would a 4 kW inverter limit a horizontal 6 kW DC array in this forecast? The [Denver sample](denver-solar.csv) contains surface shortwave radiation averaged over growing windows. Treating every row as an independent hour would smooth away the midday peak.

| Lead | Reported average | Energy during just that hour |
| --- | ---: | ---: |
| +1 | 113.78 W/m² | 113.78 Wh/m² |
| +2 | 209.42 W/m² | 2 × 209.42 − 113.78 = **305.06 Wh/m²** |
| +7 | 985.92 W/m² | **985.92 Wh/m²** because a new six-hour block starts |

[The code](energy.py) subtracts successive block totals, restarting at +7. The twelve hours sum to 6,027.2 Wh/m². Check that against `6 × (567.888 + 436.64)`, using only the two complete block averages. With a fixed performance ratio of 0.80 and the 4 kW cap, the estimate is **27.59 kWh AC**. Leads +5, +6 and +7 hit the cap. Change the inverter limit in `solar_kwh` to 5 kW and those hours stop clipping.

[Inspect GFS surface radiation](https://gribstream.com/request-builder?dataset=gfs&variable=DSWRF&level=surface&info=) or [try the solar dashboard](https://gribstream.com/demo/fejsolarkwh01/solar-panel-generation-forecast). The dashboard also models temperature and panel orientation. Its live forecast and defaults differ from this historical calculation.

## Wind power in the North Sea

Run `python examples/energy.py wind`. The [offshore sample](north-sea-wind.csv) gives the two horizontal wind components at 100 m. At +1, `hypot(7.96747, 0.186897)` gives 7.97 m/s. An illustrative 3 MW turbine produces 0.845 MW at that speed.

[The power curve](energy.py) rises with the cube of speed between 3 and 12 m/s, holds rated output up to 25 m/s, then shuts down. Applying it to each of twelve speeds and averaging yields **0.291 MW**. Applying it once to the mean speed gives **0.246 MW**. The difference comes from the nonlinear curve. These are sampled powers. To estimate a real farm's energy, use its turbine curves, account for wakes and downtime, then integrate over time.

[Inspect the 100 m eastward component](https://gribstream.com/request-builder?dataset=gfs&variable=UGRD&level=100+m+above+ground&info=) and add `VGRD` at the same height. [Explore the North Sea wind map](https://gribstream.com/demo/north-sea-wind) for spatial context.

### Reproduce the energy samples

Both CSVs are point extracts from [NOAA GFS on AWS](https://registry.opendata.aws/noaa-gfs-bdp-pds/), initialized June 21, 2026 at 12 UTC. For each lead `001` through `012`, use the [file inventory](https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.20260621/12/atmos/gfs.t12z.pgrb2.0p25.f001.idx) to locate the fields. The following commands show the extraction for one downloaded GRIB2 file.

```bash
wgrib2 gfs.t12z.pgrb2.0p25.f001 -match ':DSWRF:surface:' -lon -105 39.75
wgrib2 gfs.t12z.pgrb2.0p25.f001 -match ':(UGRD|VGRD):100 m above ground:' -lon 0 59
```

Alternatively append `--live` to either energy command to query the GribStream archive with your API key. The scripts expect a single run, one site and every hourly lead from 1 to 12. They reject gaps, duplicate times and mixed runs. The equipment and delays in these examples are assumptions. The CSVs contain weather forecasts only.

## Replay a forecast decision

[Inspect the GFS temperature selector](https://gribstream.com/request-builder?dataset=gfs&variable=TMP&level=2+m+above+ground&info=). Run `python examples/as_of_backtest.py`. For Houston temperatures valid from 12 UTC on April 4, 2026 until midnight, it excludes all runs initialized after 00 UTC on April 4. Check the `forecasted_at` and `lead_hours` columns. If a decision was made at 00 UTC and you assume a three-hour publication delay, move the cutoff to 21 UTC on April 3. Label that delay as an assumption. Real availability depends on the file and ingestion history.

## Compare ensemble members

[Explore an ensemble forecast](https://gribstream.com/demo/ensemble-forecast) or [inspect the GEFS temperature selector](https://gribstream.com/request-builder?dataset=gefsatmos&variable=TMP&level=2+m+above+ground&info=). Run `python examples/ensemble_members.py`. Both bounds select the same GEFS initialization. For each valid time, compare the four requested members and check the number available before computing a spread. This subset illustrates differences among members. It cannot establish a calibrated event probability. Omitting `members` selects just the first member.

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
