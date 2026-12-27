"""Command-line access to the public catalog, point forecasts and account quota."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections.abc import Sequence

import requests

from .client import CLIENT_VERSION, API_KEY_ENV, API_TOKEN_ENV, JSON, GribStreamApiError, GribStreamClient


def _code(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("expected a catalog code")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gribstream",
        description="Query GribStream and write JSON to stdout.",
        epilog=f"Set {API_TOKEN_ENV} or {API_KEY_ENV} for forecasts and quota.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    models = commands.add_parser("models", help="List public datasets without a token.")
    models.add_argument("--provider", help="Filter by provider, e.g. NOAA.")
    models.add_argument("--code", type=_code, help="Filter by dataset code, e.g. gfs.")
    commands.add_parser("quota", help="Show remaining credits and reset time.")
    forecast = commands.add_parser(
        "forecast", help="Get a point forecast. Uses credits unless --dry-run is set.",
        description="Query one location starting at the next whole UTC hour.",
    )
    forecast.add_argument("dataset", type=_code, help="Dataset code from gribstream models.")
    forecast.add_argument("--lat", type=float, required=True)
    forecast.add_argument("--lon", type=float, required=True)
    forecast.add_argument("--variable", type=_code, required=True,
                          help="Use temperature for temperature_2m, or another shared parameter code.")
    forecast.add_argument("--hours", type=int, default=24, help="Length of the forecast window (default 24 hours).")
    forecast.add_argument("--dry-run", action="store_true",
                          help="Look up the public selector and print the request without using credits.")
    return parser


def _forecast(client: GribStreamClient, args: argparse.Namespace) -> object:
    if not -90 <= args.lat <= 90 or not -180 <= args.lon <= 180:
        raise ValueError("Expected --lat between -90 and 90 and --lon between -180 and 180.")
    if args.hours < 1:
        raise ValueError("--hours must be positive.")
    if not args.dry_run and not client.api_key:
        raise ValueError(f"Set {API_TOKEN_ENV} or {API_KEY_ENV}, or use --dry-run.")
    start = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
    try:
        end = start + dt.timedelta(hours=args.hours)
    except OverflowError as exc:
        raise ValueError("--hours is too large.") from exc

    parameter = "temperature_2m" if args.variable == "temperature" else args.variable
    fragment = client.resolve_shared_parameter(parameter, dataset=args.dataset, alias=parameter)
    payload = client.build_timeseries_payload(
        from_time=start, until_time=end,
        coordinates=[client.coordinate(args.lat, args.lon)],
        variables=fragment["variables"], expressions=fragment.get("expressions"),
    )
    if args.dry_run:
        return payload
    return client.query(args.dataset, "timeseries", payload, accept=JSON)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        with GribStreamClient(retries=0) as client:
            client.session.headers["User-Agent"] = f"gribstream-cli/{CLIENT_VERSION}"
            if args.command == "models":
                result = client.list_datasets(code=args.code, provider=args.provider)
            elif args.command == "quota":
                result = client.quota()
            else:
                result = _forecast(client, args)
        print(json.dumps(result, allow_nan=False))
        return 0
    except GribStreamApiError as exc:
        # Response bodies can contain sensitive information.
        hint = {
            401: "Check your API token.",
            403: "Check your token permissions.",
            404: "Check the dataset and variable codes.",
            429: "Check your rate limit and remaining credits.",
        }.get(exc.status_code, "Check the request or try again later.")
        message = f"HTTP {exc.status_code}. {hint}"
    except (requests.exceptions.JSONDecodeError, KeyError, TypeError):
        message = "Unexpected API response."
    except requests.RequestException:
        message = "Request failed. Check your connection and GRIBSTREAM_BASE_URL."
    except ValueError as exc:
        message = str(exc)
    print(f"gribstream: {message}", file=sys.stderr)
    return 1
