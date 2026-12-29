"""Routing, replayed from saved Valhalla and OSRM responses. No live calls."""

import json
from pathlib import Path

import pytest
import requests

from planner import routing
from planner.geo import distance_miles
from planner.routing import (
    CAR_ROUTES_SERVICE_DOWN,
    CAR_ROUTES_TOO_LONG,
    NoRouteFound,
    Route,
    RoutingUnavailable,
    Stretch,
    build_route,
    checkpoint_miles,
    find_routes,
    retraced_miles,
    shared_share,
)

CHICAGO = (41.8781, -87.6298)
MILWAUKEE = (43.0389, -87.9065)
DENVER = (39.7392, -104.9903)
LOAD_LB = 45_000


def fixture(name):
    return json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


@pytest.fixture
def services(monkeypatch):
    """Replace both routing services. Each is a function from the request to a response."""
    handlers = {}

    def request(method, url, **options):
        assert options["timeout"] == routing.TIMEOUT_SECONDS
        name = "valhalla" if url.startswith(routing.VALHALLA_URL) else "osrm"
        assert name in handlers, f"Unexpected call to {name}"
        return handlers[name](options)

    monkeypatch.setattr(routing.requests, "request", request)
    return handlers


def replay(recording):
    """Answer each Valhalla request with the response saved for the same locations."""
    saved = {json.dumps(call["sent"]["locations"]): call for call in recording}

    def handler(options):
        call = saved[json.dumps(options["json"]["locations"])]
        return FakeResponse(call["status"], call["body"])

    return handler


def always(status, body):
    return lambda options: FakeResponse(status, body)


def raises(error):
    def handler(options):
        raise error

    return handler


def line(*points, mph=60.0, road="I 1"):
    """A route in straight lines through the points, at one speed."""
    miles = sum(distance_miles(a, b) for a, b in zip(points, points[1:], strict=False))
    return build_route(list(points), [Stretch(len(points) - 1, miles, miles / mph * 3600, road)])


# --- ETAs ---


def test_eta_uses_the_speed_of_each_stretch():
    points = [(40.0, -100.0), (40.0, -99.0), (40.0, -98.0)]
    # 60 miles at 60 mph, then 60 miles at 30 mph.
    route = build_route(points, [Stretch(1, 60, 3600, "I 80"), Stretch(2, 60, 7200, "US 6")])

    assert route.at_mile(0).seconds == 0
    assert route.at_mile(30).seconds == pytest.approx(1800)
    assert route.at_mile(60).seconds == pytest.approx(3600)
    # An average speed for the whole trip would give 8100 here.
    assert route.at_mile(90).seconds == pytest.approx(7200)
    assert route.at_mile(120).seconds == pytest.approx(10800)


def test_position_follows_the_road():
    route = line((40.0, -100.0), (40.0, -99.0), (41.0, -99.0))

    assert route.at_mile(0).point == (40.0, -100.0)
    assert route.at_mile(route.length_miles).point == pytest.approx((41.0, -99.0))
    halfway_up = route.at_mile(route.length_miles - distance_miles((40, -99), (41, -99)) / 2)
    assert halfway_up.point == pytest.approx((40.5, -99.0))


def test_a_stretch_without_length_keeps_its_time():
    points = [(40.0, -100.0), (40.0, -100.0), (40.0, -99.0)]
    route = build_route(points, [Stretch(1, 0, 30, ""), Stretch(2, 50, 3000, "I 80")])

    assert route.travel_seconds == 3030
    assert route.length_miles == 50


# --- Checkpoints ---


@pytest.mark.parametrize(
    ("length", "interval", "expected"),
    [
        (32.5, 10, [0, 10, 20, 30, 32.5]),
        (60, 25, [0, 25, 50, 60]),
        (120, 50, [0, 50, 100, 120]),
        (100, 50, [0, 50, 100]),
        (100.05, 50, [0, 50, 100.05]),
        (4, 10, [0, 4]),
        (0.05, 10, [0, 0.05]),
    ],
)
def test_checkpoint_spacing(length, interval, expected):
    assert checkpoint_miles(length, interval) == expected


# --- Comparing routes ---


def test_shared_share_and_retraced_miles():
    a, b, c = (40.0, -100.0), (40.0, -99.0), (40.5, -99.0)
    straight, turning = line(a, b), line(a, b, c)

    assert shared_share(straight, turning) == 1
    assert shared_share(turning, straight) == pytest.approx(0.6, abs=0.02)
    assert shared_share(straight, line((40.1, -100.0), (40.1, -99.0))) == 0
    assert retraced_miles(turning) == 0
    # Out and back over 53 miles. The 2 miles around the turn are not counted.
    assert retraced_miles(line(a, b, a)) == pytest.approx(53 - 1, abs=0.5)


START, MIDDLE, END = (40.0, -100.0), (40.0, -99.0), (40.0, -98.0)


def via(lat, mph=60.0):
    return line(START, (lat, -99.0), END, mph=mph)


@pytest.mark.parametrize(
    ("candidate", "is_kept"),
    [
        pytest.param(via(40.3), True, id="different road"),
        pytest.param(line(START, MIDDLE, END, mph=59), False, id="same road"),
        pytest.param(via(40.3, mph=30), False, id="far slower"),
        pytest.param(
            line(START, (40.3, -99.5), (40.5, -99.5), (40.3, -99.5), END),
            False,
            id="doubles back",
        ),
    ],
)
def test_only_distinct_sensible_routes_are_kept(candidate, is_kept):
    fastest = line(START, MIDDLE, END)
    chosen: list[Route] = []

    routing._add_distinct(chosen, [fastest, candidate])

    assert chosen == ([fastest, candidate] if is_kept else [fastest])


def test_an_alternate_may_double_back_where_the_fastest_route_does():
    """Seen on Chicago to Denver: both routes leave I-80 and return at the same place."""
    fastest, alternate = routing._parse_valhalla(fixture("valhalla_chicago_denver.json"))
    assert retraced_miles(fastest) > 2 and retraced_miles(alternate) > 2

    chosen: list[Route] = []
    routing._add_distinct(chosen, [fastest, alternate])

    assert chosen == [fastest, alternate]


# --- Whole trips ---


def test_three_distinct_truck_routes(services):
    """Valhalla offers two here, so the third is built from two halves."""
    recording = fixture("valhalla_chicago_milwaukee.json")
    services["valhalla"] = replay(recording)

    result = find_routes(CHICAGO, MILWAUKEE, LOAD_LB)

    assert len(recording[0]["body"]["alternates"]) == 1
    assert len(result.routes) == 3
    assert result.source == "valhalla"
    assert result.notices == ()
    times = [route.travel_seconds for route in result.routes]
    assert times == sorted(times)
    assert times[-1] <= routing.MAX_SLOWDOWN * times[0]
    for i, route in enumerate(result.routes):
        assert distance_miles(route.points[0], CHICAGO) < 0.5
        assert distance_miles(route.points[-1], MILWAUKEE) < 0.5
        assert all(shared_share(route, other) <= 0.85 for other in result.routes[:i])
        # Neither distance nor time ever goes backwards, including where halves join.
        assert list(route.miles) == sorted(route.miles)
        assert list(route.seconds) == sorted(route.seconds)


def test_the_most_different_detour_is_preferred(monkeypatch):
    fastest, second = line(START, MIDDLE, END), via(39.7)
    # Quicker, but shares half its road with the fastest route.
    similar = line(START, MIDDLE, (40.3, -98.5), END, mph=70)
    different = via(40.3)
    monkeypatch.setattr(routing, "_detours", lambda *args: [similar, different])

    routes = routing._distinct_routes(lambda *args: [fastest, second], START, END)

    assert different in routes and similar not in routes


def test_route_totals_match_the_router():
    body = fixture("valhalla_chicago_denver.json")
    route = routing._parse_valhalla(body)[0]

    assert route.length_miles == pytest.approx(body["trip"]["summary"]["length"], abs=0.1)
    assert route.travel_seconds == pytest.approx(body["trip"]["summary"]["time"], abs=1)
    assert route.main_roads == ("I 80", "I 76", "I 88")


def test_truck_weight_is_load_plus_empty_truck_in_metric_tons(services):
    sent = []

    def handler(options):
        sent.append(options["json"])
        return FakeResponse(400, fixture("valhalla_errors.json")["unconnected"])

    services["valhalla"] = handler
    with pytest.raises(NoRouteFound):
        find_routes(CHICAGO, MILWAUKEE, load_lb=45_000)

    assert sent[0]["costing"] == "truck"
    # 45,000 lb + 33,000 lb = 78,000 lb.
    assert sent[0]["costing_options"]["truck"]["weight"] == 35.38


def test_fewer_than_three_routes_is_said_plainly(services):
    whole_trip = fixture("valhalla_chicago_milwaukee.json")[0]
    no_road = FakeResponse(400, fixture("valhalla_errors.json")["unconnected"])

    def handler(options):
        is_whole_trip = options["json"]["locations"] == whole_trip["sent"]["locations"]
        return FakeResponse(200, whole_trip["body"]) if is_whole_trip else no_road

    services["valhalla"] = handler
    result = find_routes(CHICAGO, MILWAUKEE, LOAD_LB)

    assert len(result.routes) == 2
    assert result.notices == ("Only 2 clearly different routes were found for this trip.",)


# --- Backup and failures ---


@pytest.mark.parametrize(
    ("valhalla", "notice"),
    [
        pytest.param(
            always(400, fixture("valhalla_errors.json")["too_long"]),
            CAR_ROUTES_TOO_LONG,
            id="trip too long",
        ),
        pytest.param(raises(requests.Timeout()), CAR_ROUTES_SERVICE_DOWN, id="timeout"),
        pytest.param(raises(requests.ConnectionError()), CAR_ROUTES_SERVICE_DOWN, id="down"),
        pytest.param(always(429, {}), CAR_ROUTES_SERVICE_DOWN, id="rate limited"),
        pytest.param(always(502, {}), CAR_ROUTES_SERVICE_DOWN, id="server error"),
    ],
)
def test_backup_car_routes_come_with_a_notice(services, valhalla, notice):
    body = fixture("osrm_chicago_milwaukee.json")
    services["valhalla"] = valhalla
    services["osrm"] = always(200, body)

    result = find_routes(CHICAGO, MILWAUKEE, LOAD_LB)

    assert result.source == "osrm"
    assert result.notices[0] == notice
    fastest = result.routes[0]
    assert fastest.length_miles == pytest.approx(body["routes"][0]["distance"] / 1609.344, abs=0.1)
    assert fastest.travel_seconds == pytest.approx(body["routes"][0]["duration"], abs=1)
    assert distance_miles(fastest.points[-1], MILWAUKEE) < 0.5


def test_no_road_is_not_sent_to_the_backup(services):
    # A car route would be misleading when no truck route exists.
    services["valhalla"] = always(400, fixture("valhalla_errors.json")["unconnected"])

    with pytest.raises(NoRouteFound):
        find_routes(CHICAGO, MILWAUKEE, LOAD_LB)


def test_both_services_down(services):
    services["valhalla"] = raises(requests.ConnectionError())
    services["osrm"] = always(503, {})

    with pytest.raises(RoutingUnavailable):
        find_routes(CHICAGO, MILWAUKEE, LOAD_LB)


def test_backup_finds_no_road(services):
    services["valhalla"] = raises(requests.Timeout())
    services["osrm"] = always(400, {"code": "NoRoute"})

    with pytest.raises(NoRouteFound):
        find_routes(CHICAGO, MILWAUKEE, LOAD_LB)


@pytest.mark.parametrize(
    ("name", "short"),
    [("I 88 West", "I 88"), ("I 88; IL 110", "I 88"), ("I 80 Expr", "I 80"), ("", "")],
)
def test_road_names_are_shortened(name, short):
    assert routing._road_name(name) == short
