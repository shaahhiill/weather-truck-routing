"""Shared test tools. Every outside service is replaced, so no test goes online."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import requests
from django.core.cache import cache

from planner import geocode, routing, weather

SERVICE_URLS = {
    "valhalla": routing.VALHALLA_URL,
    "osrm": routing.OSRM_URL,
    "open_meteo": weather.FORECAST_URL,
    "photon": geocode.SEARCH_URL,
}


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._body = body

    def json(self):
        return self._body


def always(status, body):
    return lambda options: FakeResponse(status, body)


def raises(error):
    def handler(options):
        raise error

    return handler


def replay(recording):
    """Answer each Valhalla request with the response saved for the same locations."""
    saved = {json.dumps(call["sent"]["locations"]): call for call in recording}

    def handler(options):
        call = saved[json.dumps(options["json"]["locations"])]
        return FakeResponse(call["status"], call["body"])

    return handler


def made_up_weather(wind=0.0, rain=0.0, snow=0.0):
    """An Open-Meteo stand-in. Each value is a number, or a function of place and hour."""

    def value(source, place, hour):
        return source(place, hour) if callable(source) else source

    def handler(options):
        query = options["params"]
        lats, lons = (
            [float(number) for number in query[key].split(",")] for key in ("latitude", "longitude")
        )
        first, last = (
            int(datetime.fromisoformat(query[key]).replace(tzinfo=UTC).timestamp())
            for key in ("start_hour", "end_hour")
        )
        times = list(range(first, last + 1, 3600))
        hours = [datetime.fromtimestamp(time, UTC) for time in times]
        answers = [
            {
                "hourly": {
                    "time": times,
                    "wind_speed_10m": [value(wind, place, hour) for hour in hours],
                    "wind_gusts_10m": [0.0 for _ in hours],
                    "rain": [value(rain, place, hour) for hour in hours],
                    "showers": [0.0 for _ in hours],
                    "snowfall": [value(snow, place, hour) for hour in hours],
                }
            }
            for place in zip(lats, lons, strict=True)
        ]
        return FakeResponse(200, answers if len(answers) > 1 else answers[0])

    return handler


@pytest.fixture
def waits(monkeypatch):
    """Records how long the code would have waited, without waiting."""
    seconds = []
    monkeypatch.setattr(weather.time, "sleep", seconds.append)
    return seconds


@pytest.fixture
def services(monkeypatch, waits):
    """The replaced services. Set one to a function from the request to a response."""
    cache.clear()
    handlers = {}

    def request(method, url, **options):
        assert options["timeout"] > 0
        name = next(name for name, start in SERVICE_URLS.items() if url.startswith(start))
        assert name in handlers, f"Unexpected call to {name}"
        return handlers[name](options)

    monkeypatch.setattr(requests, "request", request)
    return handlers
