"""Forecasts from Open-Meteo, and the weather at the moment the truck arrives.

No Django code. The cache is passed in, and only saves time: everything works
if it is empty.
"""

import math
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import batched
from typing import Protocol

import requests

from planner.geo import Point

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SECONDS = 20
PLACES_PER_REQUEST = 100
PARALLEL_REQUESTS = 5
CACHE_SECONDS = 30 * 60
MAX_WAIT_SECONDS = 60  # The free limit is counted by the minute.
FORECAST_DAYS = 16  # Counting today.
HOUR = timedelta(hours=1)

_HOURLY_FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")

Series = tuple[float | None, ...]


class WeatherUnavailable(Exception):
    """No forecast could be fetched at all."""


class WeatherBusy(WeatherUnavailable):
    """The free request limit has been reached."""

    def __init__(self, wait_seconds: int) -> None:
        super().__init__(f"The request limit was reached. Ready again in {wait_seconds} s")
        self.wait_seconds = wait_seconds


class Cache(Protocol):
    """The two methods used from Django's cache."""

    def get_many(self, keys: Iterable[str]) -> dict: ...

    def set_many(self, data: dict, timeout: int) -> object: ...


@dataclass(frozen=True)
class Weather:
    """Conditions at one place and time. None means the forecast has no value."""

    wind_mph: float | None = None
    gust_mph: float | None = None
    rain_in_hr: float | None = None
    snow_in_hr: float | None = None


@dataclass(frozen=True)
class Forecast:
    """Hourly values for one place, starting at `start`."""

    start: datetime
    wind_mph: Series
    gust_mph: Series
    rain_in_hr: Series
    snow_in_hr: Series

    def at(self, time: datetime) -> Weather:
        """The weather at an exact time.

        Wind is a reading on the hour, so it is blended between hours. Rain and
        snow are totals for the hour that ends at each reading, so 14:20 uses
        the 15:00 value and exactly 14:00 uses the 14:00 value.
        """
        hours = (time - self.start) / HOUR
        return Weather(
            wind_mph=_blend(self.wind_mph, hours),
            gust_mph=_blend(self.gust_mph, hours),
            rain_in_hr=_value(self.rain_in_hr, math.ceil(hours)),
            snow_in_hr=_value(self.snow_in_hr, math.ceil(hours)),
        )


def _value(series: Series, index: int) -> float | None:
    return series[index] if 0 <= index < len(series) else None


def _blend(series: Series, hours: float) -> float | None:
    before = _value(series, math.floor(hours))
    after = _value(series, math.ceil(hours))
    if before is None or after is None:
        return None
    # One decimal, as shown to the driver, so the level always fits the number shown.
    return round(before + (after - before) * (hours % 1), 1)


def floor_hour(time: datetime) -> datetime:
    return time.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def ceil_hour(time: datetime) -> datetime:
    hour = floor_hour(time)
    return hour if hour == time else hour + HOUR


def forecast_end(now: datetime) -> datetime:
    """The last hour Open-Meteo has a forecast for."""
    today = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=FORECAST_DAYS) - HOUR


def fetch_forecasts(
    places: Sequence[Point], start: datetime, end: datetime, cache: Cache
) -> dict[Point, Forecast]:
    """Hourly forecasts for each place, from one whole hour to another.

    Places are requested in batches, in parallel. Batches refused by the free
    limit are asked for once more, after the wait the service gives. Two long
    trips within a minute are enough to reach it.

    If only some batches fail, their places are left out and show as "No
    forecast". If nothing at all could be fetched, this raises.
    """
    keys = {place: _cache_key(place, start, end) for place in dict.fromkeys(places)}
    cached = cache.get_many(keys.values())
    found = {place: cached[key] for place, key in keys.items() if key in cached}
    batches = list(batched((p for p in keys if p not in found), PLACES_PER_REQUEST))

    fetched, failures = _fetch_batches(batches, start, end)
    refused = [batch for batch, problem in failures if isinstance(problem, WeatherBusy)]
    if refused:
        waits = [p.wait_seconds for _, p in failures if isinstance(p, WeatherBusy)]
        time.sleep(max(waits))
        retried, failures = _fetch_batches(refused, start, end)
        fetched |= retried

    if failures and not found and not fetched:
        raise failures[0][1]
    cache.set_many({keys[place]: value for place, value in fetched.items()}, CACHE_SECONDS)
    return found | fetched


def _fetch_batches(
    batches: Sequence[Sequence[Point]], start: datetime, end: datetime
) -> tuple[dict[Point, Forecast], list[tuple[Sequence[Point], WeatherUnavailable]]]:
    """Fetch batches in parallel. Returns the forecasts, and the batches that failed."""
    fetched: dict[Point, Forecast] = {}
    failures = []
    with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
        results = pool.map(lambda batch: _fetch_batch(batch, start, end), batches)
        for batch, result in zip(batches, results, strict=True):
            if isinstance(result, WeatherUnavailable):
                failures.append((batch, result))
            else:
                fetched |= result
    return fetched, failures


def _cache_key(place: Point, start: datetime, end: datetime) -> str:
    return f"weather:{place[0]}:{place[1]}:{start:%Y%m%d%H}:{end:%Y%m%d%H}"


def _fetch_batch(
    places: Sequence[Point], start: datetime, end: datetime
) -> dict[Point, Forecast] | WeatherUnavailable:
    """Fetch one batch. A failure is returned, not raised, so other batches still count."""
    query = {
        "latitude": ",".join(str(lat) for lat, _ in places),
        "longitude": ",".join(str(lon) for _, lon in places),
        "hourly": ",".join(_HOURLY_FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "UTC",
        "start_hour": f"{start:%Y-%m-%dT%H:%M}",
        "end_hour": f"{end:%Y-%m-%dT%H:%M}",
    }
    try:
        response = requests.request("GET", FORECAST_URL, params=query, timeout=TIMEOUT_SECONDS)
        if response.status_code == 429:
            return WeatherBusy(_wait_seconds(response.headers.get("Retry-After")))
        if response.status_code != 200:
            return WeatherUnavailable(f"Open-Meteo returned {response.status_code}")
        body = response.json()
    except requests.RequestException as error:
        # The full error holds the address, and with it the places in the trip.
        return WeatherUnavailable(type(error).__name__)

    # One place comes back as an object, several as a list in the order asked for.
    answers = body if isinstance(body, list) else [body]
    return {
        place: _parse_forecast(answer["hourly"])
        for place, answer in zip(places, answers, strict=True)
    }


def _wait_seconds(retry_after: str | None) -> int:
    """How long the service asks us to wait, within reason. One second is added to be safe."""
    if retry_after is None or not retry_after.isdecimal():
        return MAX_WAIT_SECONDS
    return min(int(retry_after) + 1, MAX_WAIT_SECONDS)


def _parse_forecast(hourly: dict) -> Forecast:
    return Forecast(
        start=datetime.fromtimestamp(hourly["time"][0], UTC),
        wind_mph=tuple(hourly["wind_speed_10m"]),
        gust_mph=tuple(hourly["wind_gusts_10m"]),
        # Rounding removes float noise, so 0.1 + 0.15 lands exactly on the 0.25 limit.
        rain_in_hr=tuple(
            None if rain is None or showers is None else round(rain + showers, 3)
            for rain, showers in zip(hourly["rain"], hourly["showers"], strict=True)
        ),
        snow_in_hr=tuple(hourly["snowfall"]),
    )
