"""Whole trips through the API, with real saved routes and made-up weather."""

from datetime import UTC, datetime, timedelta

import pytest
import requests
from django.core.cache.backends.dummy import DummyCache

from planner import weather
from planner.corridor import forecast_place
from planner.risk import assess
from planner.service import TripPastForecast, TripRequest, plan_trip
from tests.conftest import FakeResponse, always, fixture, made_up_weather, raises, replay

CHICAGO = {"lat": 41.8781, "lon": -87.6298}
MILWAUKEE = {"lat": 43.0389, "lon": -87.9065}
DENVER = {"lat": 39.7392, "lon": -104.9903}

TOMORROW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(days=1)


def trip(**changes):
    return {
        "origin": CHICAGO,
        "destination": MILWAUKEE,
        "departure": TOMORROW.isoformat(),
        "load_lb": 45_000,
        "interval_miles": 10,
    } | changes


@pytest.fixture
def post(client, services):
    """Post a trip. Routing is replayed and the weather is calm unless a test changes it."""
    services["valhalla"] = replay(fixture("valhalla_chicago_milwaukee.json"))
    services["open_meteo"] = made_up_weather()

    def send(**changes):
        return client.post("/api/plan", trip(**changes), content_type="application/json")

    return send


def chicago_to_denver(options):
    """Two real routes. Requests for detours find no road."""
    stops = [(stop["lat"], stop["lon"]) for stop in options["json"]["locations"]]
    if stops == [tuple(CHICAGO.values()), tuple(DENVER.values())]:
        return FakeResponse(200, fixture("valhalla_chicago_denver.json"))
    return FakeResponse(400, fixture("valhalla_errors.json")["unconnected"])


def time(text):
    return datetime.fromisoformat(text)


def test_plan_has_everything_the_page_needs(post):
    response = post()
    plan = response.json()

    assert response.status_code == 200
    assert plan["source"] == "valhalla"
    assert plan["notices"] == []
    assert plan["recommendation"]["route_id"] == "route-1"
    assert plan["recommendation"]["reason"].startswith("This route is as safe as the next best")
    assert [route["id"] for route in plan["routes"]] == ["route-1", "route-2", "route-3"]
    for route in plan["routes"]:
        checkpoints = route["checkpoints"]
        assert checkpoints[0]["mile"] == 0
        assert checkpoints[0]["eta"] == plan["departure"]
        assert checkpoints[-1]["mile"] == route["length_miles"]
        assert checkpoints[-1]["eta"] == route["arrival"]
        assert [checkpoint["mile"] for checkpoint in checkpoints[1:-1]] == [
            10 * number for number in range(1, len(checkpoints) - 1)
        ]
        known = sum(route["miles_by_level"].values())
        assert known + route["unknown_miles"] == pytest.approx(route["length_miles"], abs=0.3)


def test_drawn_line_has_one_stretch_per_checkpoint(post):
    for route in post().json()["routes"]:
        line, segments = route["line"], route["segments"]

        assert len(segments) == len(route["checkpoints"])
        assert segments[0][0] == 0 and segments[-1][1] == len(line) - 1
        for (_, end), (start, _) in zip(segments, segments[1:], strict=False):
            assert end == start
        seconds = [point[2] for point in line]
        assert seconds == sorted(seconds)
        assert seconds[-1] == route["travel_seconds"]


# --- Weather is taken when the truck arrives ---


def test_a_later_storm_only_affects_later_checkpoints(post, services):
    storm_starts = TOMORROW + timedelta(hours=6)
    services["valhalla"] = chicago_to_denver
    services["open_meteo"] = made_up_weather(snow=lambda place, hour: 2.5 * (hour > storm_starts))

    route = post(destination=DENVER).json()["routes"][0]

    before = [c for c in route["checkpoints"] if time(c["eta"]) <= storm_starts]
    after = [c for c in route["checkpoints"] if time(c["eta"]) > storm_starts]
    assert len(before) > 30 and len(after) > 30
    assert {c["level"] for c in before} == {"low"}
    assert {c["level"] for c in after} == {"severe"}
    assert after[0]["causes"] == ["snow"]


def test_a_storm_that_ends_before_the_truck_arrives_is_ignored(post, services):
    services["valhalla"] = chicago_to_denver
    # Denver has a blizzard for 10 hours. The truck needs over 15 to get there.
    services["open_meteo"] = made_up_weather(
        snow=lambda place, hour: 4 * (place[1] < -103 and hour < TOMORROW + timedelta(hours=10))
    )

    assert post(destination=DENVER).json()["routes"][0]["worst_level"] == "low"


@pytest.mark.parametrize("minutes_past", [0, 25])
def test_checkpoints_and_heatmap_agree_at_whole_hours(post, services, minutes_past):
    """Same place, same whole hour: same numbers, so the same level."""

    def varied(scale):
        return lambda place, hour: round(abs(place[0] * 7 + place[1] * 3 + hour.hour) % scale, 2)

    services["open_meteo"] = made_up_weather(wind=varied(60), rain=varied(1.2), snow=varied(3.5))
    departure = TOMORROW + timedelta(minutes=minutes_past)
    plan = post(departure=departure.isoformat()).json()

    heatmap = plan["heatmap"]
    places = [tuple(place) for place in heatmap["places"]]
    checked = 0
    for route in plan["routes"]:
        for checkpoint in route["checkpoints"]:
            hours = (time(checkpoint["eta"]) - time(heatmap["start"])) / timedelta(hours=1)
            place = places.index(forecast_place((checkpoint["lat"], checkpoint["lon"])))
            # Rain and snow always come from the heatmap's own hourly totals.
            total_hour = int(-(-hours // 1))
            assert checkpoint["rain_in_hr"] == heatmap["rain_in_hr"][place][total_hour]
            assert checkpoint["snow_in_hr"] == heatmap["snow_in_hr"][place][total_hour]
            if hours % 1 == 0:
                values = [
                    heatmap[k][place][total_hour] for k in ("wind_mph", "rain_in_hr", "snow_in_hr")
                ]
                level = assess(*values, plan["load_lb"]).level
                assert checkpoint["level"] == level.name.lower()
                checked += 1
    assert checked == (3 if minutes_past == 0 else 0)  # Mile 0 of each route.


# --- The recommendation follows the weather and the load ---


def only_on_fastest(plan):
    """Forecast places used by the first route's checkpoints and by no other route's."""
    used = [
        {forecast_place((c["lat"], c["lon"])) for c in route["checkpoints"]}
        for route in plan["routes"]
    ]
    return used[0] - used[1] - used[2]


def test_a_storm_on_the_fastest_route_changes_the_recommendation(post, services):
    stormy = only_on_fastest(post().json())
    assert stormy
    services["open_meteo"] = made_up_weather(snow=lambda place, hour: 2.5 * (place in stormy))

    # A new departure hour, so the calm forecast is not read from the cache.
    departure = TOMORROW + timedelta(hours=1)
    best = post(departure=departure.isoformat()).json()["recommendation"]

    assert best["route_id"] != "route-1"
    assert "fewer Severe miles than the fastest route" in best["reason"]


def test_a_heavier_load_raises_the_risk(post, services):
    services["open_meteo"] = made_up_weather(wind=40)

    light, heavy = post(load_lb=40_000).json(), post(load_lb=40_001).json()

    assert light["routes"][0]["worst_level"] == "high"
    assert heavy["routes"][0]["worst_level"] == "severe"
    assert heavy["routes"][0]["checkpoints"][0]["raised_by_load"] is True


def test_every_route_unsafe(post, services):
    services["open_meteo"] = made_up_weather(wind=60)

    best = post().json()["recommendation"]

    assert best["do_not_depart"] is True
    assert best["reason"].startswith("Do not depart")


# --- Missing forecasts and limits ---


def test_a_missing_forecast_is_never_low(post, services, monkeypatch):
    monkeypatch.setattr(weather, "PLACES_PER_REQUEST", 10)

    def one_batch_fails(options):
        failed = options["params"]["latitude"].startswith("41.9")
        return (always(500, {}) if failed else made_up_weather())(options)

    services["open_meteo"] = one_batch_fails
    plan = post().json()

    first = plan["routes"][0]["checkpoints"][0]
    assert first["level"] is None and first["wind_mph"] is None
    assert plan["routes"][0]["unknown_miles"] > 0
    assert any("No forecast" in notice for notice in plan["notices"])


def test_slider_hours_past_the_forecast_are_empty(services):
    services["valhalla"] = replay(fixture("valhalla_chicago_milwaukee.json"))
    services["open_meteo"] = made_up_weather()
    now = datetime(2026, 12, 29, 15, tzinfo=UTC)
    request = TripRequest(
        origin=tuple(CHICAGO.values()),
        destination=tuple(MILWAUKEE.values()),
        departure=datetime(2027, 1, 13, 12, tzinfo=UTC),  # 11 hours before the forecast ends.
        load_lb=45_000,
        interval_miles=10,
    )

    # DummyCache never keeps anything, as if every request met a new server.
    plan = plan_trip(request, now, DummyCache("", {}))

    wind = plan["heatmap"]["wind_mph"][0]
    assert plan["heatmap"]["hours"] == len(wind) == 49
    assert wind[11] == 0 and wind[12:] == [None] * 37
    assert plan["routes"][0]["worst_level"] == "low"
    assert any("The forecast ends" in notice for notice in plan["notices"])


def test_a_repeat_trip_is_served_from_the_cache(post, services):
    first = post().json()
    services.clear()  # Any call to a service would now fail the test.

    assert post().json() == first


def test_backup_routes_are_not_cached_while_the_truck_service_is_down(post, services):
    truck_service = services["valhalla"]
    services["valhalla"] = raises(requests.Timeout())
    services["osrm"] = always(200, fixture("osrm_chicago_milwaukee.json"))
    plan = post().json()
    assert plan["source"] == "osrm"
    assert "car routes" in plan["notices"][0]

    services["valhalla"] = truck_service
    assert post().json()["source"] == "valhalla"


# --- Bad input and failures ---


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"departure": (datetime.now(UTC) - timedelta(hours=1)).isoformat()}, "departure"),
        ({"departure": (datetime.now(UTC) + timedelta(days=17)).isoformat()}, "departure"),
        ({"departure": "tomorrow"}, "departure"),
        ({"load_lb": -1}, "load_lb"),
        ({"load_lb": 80_001}, "load_lb"),
        ({"load_lb": None}, "load_lb"),
        ({"destination": CHICAGO}, "destination"),
        ({"origin": {"lat": 41.8}}, "origin"),
        ({"origin": {"lat": "nan", "lon": -87.6}}, "origin"),
        ({"origin": {"lat": 95, "lon": -87.6}}, "origin"),
        ({"interval_miles": 15}, "interval_miles"),
    ],
)
def test_bad_input_names_the_field(post, services, changes, field):
    services.clear()  # Bad input must be refused before any service is called.
    response = post(**changes)

    assert response.status_code == 400
    assert response.json()["message"]
    assert list(response.json()["fields"]) == [field]


@pytest.mark.parametrize("load_lb", [0, 80_000])
def test_load_limits_are_allowed(post, load_lb):
    assert post(load_lb=load_lb).status_code == 200


def test_a_trip_that_would_end_after_the_forecast_is_refused(services):
    services["valhalla"] = chicago_to_denver
    now = datetime(2026, 12, 29, 15, tzinfo=UTC)
    request = TripRequest(
        origin=tuple(CHICAGO.values()),
        destination=tuple(DENVER.values()),
        departure=datetime(2027, 1, 13, 12, tzinfo=UTC),
        load_lb=45_000,
        interval_miles=10,
    )

    with pytest.raises(TripPastForecast):
        plan_trip(request, now, DummyCache("", {}))


@pytest.mark.parametrize(
    ("broken", "status", "words"),
    [
        (
            {"valhalla": always(400, fixture("valhalla_errors.json")["unconnected"])},
            404,
            "No truck route",
        ),
        ({"valhalla": raises(requests.Timeout()), "osrm": always(503, {})}, 503, "routing"),
        ({"open_meteo": always(429, {})}, 503, "busy"),
        ({"open_meteo": raises(requests.ConnectionError())}, 503, "weather service"),
    ],
)
def test_service_failures_have_clear_messages(post, services, broken, status, words):
    services.update(broken)
    response = post()

    assert response.status_code == status
    assert words in response.json()["message"]
