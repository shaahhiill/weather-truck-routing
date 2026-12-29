"""Reading the forecast at an exact time, and fetching it in batches."""

from datetime import UTC, datetime, timedelta

import pytest
import requests

from planner import weather
from planner.weather import (
    HOUR,
    Forecast,
    Weather,
    WeatherBusy,
    WeatherUnavailable,
    ceil_hour,
    fetch_forecasts,
    floor_hour,
    forecast_end,
)
from tests.conftest import FakeResponse, always, fixture, made_up_weather, raises

NOON = datetime(2027, 1, 4, 12, tzinfo=UTC)


class DictCache(dict):
    def get_many(self, keys):
        return {key: self[key] for key in keys if key in self}

    def set_many(self, data, timeout):
        self.update(data)


def forecast(wind=(0, 0, 0), rain=(0, 0, 0), snow=(0, 0, 0)):
    return Forecast(NOON, wind_mph=wind, gust_mph=wind, rain_in_hr=rain, snow_in_hr=snow)


def after(minutes):
    return NOON + timedelta(minutes=minutes)


def test_wind_is_blended_between_hours():
    windy = forecast(wind=(10, 20, 40))

    assert windy.at(after(0)).wind_mph == 10
    assert windy.at(after(30)).wind_mph == 15
    assert windy.at(after(60)).wind_mph == 20
    assert windy.at(after(75)).wind_mph == 25


def test_rain_and_snow_use_the_total_for_the_hour_being_driven():
    # Each value covers the hour before it: 0.2 fell from 12:00 to 13:00.
    wet = forecast(rain=(0.1, 0.2, 0.3), snow=(1, 2, 3))

    assert [wet.at(after(m)).rain_in_hr for m in (0, 1, 59, 60, 61)] == [0.1, 0.2, 0.2, 0.2, 0.3]
    assert [wet.at(after(m)).snow_in_hr for m in (0, 1, 60, 61)] == [1, 2, 2, 3]


def test_missing_values_stay_missing():
    gaps = forecast(wind=(10, None, 30), rain=(0, None, 0))

    assert gaps.at(after(0)).wind_mph == 10
    assert gaps.at(after(30)).wind_mph is None
    assert gaps.at(after(30)).rain_in_hr is None
    # Past either end of the forecast.
    assert gaps.at(after(121)) == Weather()
    assert gaps.at(after(-61)) == Weather()


def test_hours_and_forecast_end():
    assert floor_hour(after(59)) == NOON
    assert ceil_hour(after(1)) == NOON + HOUR
    assert ceil_hour(NOON) == NOON
    # Checked against the live service: on 29 December it ended on 13 January at 23:00.
    assert forecast_end(datetime(2026, 12, 29, 15, tzinfo=UTC)) == datetime(
        2027, 1, 13, 23, tzinfo=UTC
    )


@pytest.mark.parametrize(
    ("saved", "places"),
    [("one_place", [(41.9, -87.65)]), ("two_places", [(47.5, -121.4), (39.75, -105.0)])],
)
def test_real_responses_for_one_and_several_places(services, saved, places):
    body = fixture("open_meteo.json")[saved]
    services["open_meteo"] = always(200, body)

    result = fetch_forecasts(places, NOON, NOON + 3 * HOUR, DictCache())

    assert list(result) == places
    answers = body if isinstance(body, list) else [body]
    for forecast_, answer in zip(result.values(), answers, strict=True):
        assert forecast_.start.timestamp() == answer["hourly"]["time"][0]
        assert list(forecast_.wind_mph) == answer["hourly"]["wind_speed_10m"]
        assert len(forecast_.rain_in_hr) == 4


def test_request_uses_the_units_of_the_risk_rules(services):
    sent = []

    def handler(options):
        sent.append(options["params"])
        return made_up_weather()(options)

    services["open_meteo"] = handler
    fetch_forecasts([(41.9, -87.65)], NOON, NOON + HOUR, DictCache())

    assert sent[0]["wind_speed_unit"] == "mph"
    assert sent[0]["precipitation_unit"] == "inch"
    assert sent[0]["timezone"] == "UTC"
    assert (sent[0]["start_hour"], sent[0]["end_hour"]) == ("2027-01-04T12:00", "2027-01-04T13:00")


def test_rain_and_showers_add_up_exactly_to_a_limit(services):
    body = fixture("open_meteo.json")["one_place"]
    hourly = body["hourly"] | {"rain": [0.7, 0.1, None, 0.0], "showers": [0.1, 0.2, 0.1, 0.0]}
    services["open_meteo"] = always(200, body | {"hourly": hourly})

    result = fetch_forecasts([(41.9, -87.65)], NOON, NOON + 3 * HOUR, DictCache())

    # In plain floats, 0.7 + 0.1 is 0.7999... and 0.1 + 0.2 is 0.3000...4.
    assert result[(41.9, -87.65)].rain_in_hr == (0.8, 0.3, None, 0.0)


def test_places_are_batched_and_cached(services, monkeypatch):
    monkeypatch.setattr(weather, "PLACES_PER_REQUEST", 2)
    sizes = []

    def handler(options):
        sizes.append(len(options["params"]["latitude"].split(",")))
        return made_up_weather()(options)

    services["open_meteo"] = handler
    cache = DictCache()
    places = [(40.0, -100.0), (41.0, -100.0), (42.0, -100.0), (40.0, -100.0)]

    first = fetch_forecasts(places, NOON, NOON + HOUR, cache)
    second = fetch_forecasts([*places, (43.0, -100.0)], NOON, NOON + HOUR, cache)

    assert len(first) == 3  # The repeated place is asked for once.
    assert len(second) == 4
    assert sorted(sizes) == [1, 1, 2]  # The second call only asks for the new place.


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (always(429, {}), WeatherBusy),
        (always(500, {}), WeatherUnavailable),
        (raises(requests.Timeout()), WeatherUnavailable),
    ],
)
def test_total_failure_raises(services, handler, error):
    services["open_meteo"] = handler

    with pytest.raises(error):
        fetch_forecasts([(40.0, -100.0)], NOON, NOON + HOUR, DictCache())


def refuse_first(times, retry_after):
    """Refuse the first requests with "limit reached", then answer normally."""
    calls = []

    def handler(options):
        calls.append(options)
        if len(calls) <= times:
            return FakeResponse(429, {}, {"Retry-After": retry_after} if retry_after else {})
        return made_up_weather()(options)

    return handler, calls


@pytest.mark.parametrize(
    ("retry_after", "wait"), [("43", 44), ("600", 60), (None, 60), ("soon", 60)]
)
def test_a_full_limit_is_waited_out_once(services, waits, retry_after, wait):
    services["open_meteo"], calls = refuse_first(1, retry_after)

    result = fetch_forecasts([(40.0, -100.0)], NOON, NOON + HOUR, DictCache())

    assert list(result) == [(40.0, -100.0)]
    assert waits == [wait]
    assert len(calls) == 2


def test_only_refused_batches_are_asked_for_again(services, waits, monkeypatch):
    monkeypatch.setattr(weather, "PLACES_PER_REQUEST", 1)
    monkeypatch.setattr(weather, "PARALLEL_REQUESTS", 1)
    services["open_meteo"], calls = refuse_first(1, "5")
    places = [(40.0, -100.0), (41.0, -100.0), (42.0, -100.0)]

    result = fetch_forecasts(places, NOON, NOON + HOUR, DictCache())

    assert set(result) == set(places)
    assert [call["params"]["latitude"] for call in calls] == ["40.0", "41.0", "42.0", "40.0"]


def test_a_limit_that_stays_full_is_reported(services, waits):
    services["open_meteo"] = always(429, {})

    with pytest.raises(WeatherBusy):
        fetch_forecasts([(40.0, -100.0)], NOON, NOON + HOUR, DictCache())
    assert len(waits) == 1


def test_one_failed_batch_does_not_lose_the_others(services, monkeypatch):
    monkeypatch.setattr(weather, "PLACES_PER_REQUEST", 1)

    def handler(options):
        failed = options["params"]["latitude"] == "41.0"
        return (always(500, {}) if failed else made_up_weather())(options)

    services["open_meteo"] = handler
    cache = DictCache()
    result = fetch_forecasts([(40.0, -100.0), (41.0, -100.0)], NOON, NOON + HOUR, cache)

    assert list(result) == [(40.0, -100.0)]
    assert len(cache) == 1  # The failure is not remembered.
