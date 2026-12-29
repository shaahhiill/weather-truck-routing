"""Finds up to three clearly different routes, with a time for every mile.

Valhalla gives truck routes. OSRM gives car routes and is the backup, used when
Valhalla is down or the trip is too long for it. No Django code here.
"""

import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate, pairwise

import requests

from planner.geo import Point, decode_polyline, distance_miles, offset_sideways

VALHALLA_URL = "https://valhalla1.openstreetmap.de/route"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
TIMEOUT_SECONDS = 20
METERS_PER_MILE = 1609.344
POUNDS_PER_METRIC_TON = 2204.62

EMPTY_TRUCK_LB = 33_000  # Assumed weight of an empty tractor and trailer.
WANTED_ROUTES = 3
MAX_SHARED = 0.85  # Above this, two routes are really the same road.
MAX_SLOWDOWN = 1.6  # Times the fastest route.
MAX_EXTRA_RETRACED_MILES = 2.0  # Doubling back, beyond what the fastest route does.

# How far to the side to look for another route, as shares of the trip's
# straight-line length. Smaller detours are tried first.
DETOUR_SHARES = (0.08, 0.15, 0.25)

CAR_ROUTES_TOO_LONG = (
    "This trip is too long for the truck routing service. These are car routes and car "
    "travel times, so check them for truck restrictions and allow extra time."
)
CAR_ROUTES_SERVICE_DOWN = (
    "The truck routing service is not available. These are car routes and car travel "
    "times, so check them for truck restrictions and allow extra time."
)


class NoRouteFound(Exception):
    """No road connects the two places."""


class RoutingUnavailable(Exception):
    """The routing service failed, timed out or refused the request."""


class TripTooLong(Exception):
    """The trip is longer than the routing service accepts."""


@dataclass(frozen=True)
class Stretch:
    """Part of a route that the router timed as one piece."""

    end_index: int  # Index of its last point. It starts where the one before ended.
    miles: float
    seconds: float
    road: str


@dataclass(frozen=True)
class Position:
    point: Point
    seconds: float  # Travel time from the start.


@dataclass(frozen=True, eq=False)  # Compared by identity: the shapes are very long.
class Route:
    """A route's full shape, with the miles and seconds from the start at each point."""

    points: tuple[Point, ...]
    miles: tuple[float, ...]
    seconds: tuple[float, ...]
    road_miles: dict[str, float]

    @property
    def length_miles(self) -> float:
        return self.miles[-1]

    @property
    def travel_seconds(self) -> float:
        return self.seconds[-1]

    @property
    def main_roads(self) -> tuple[str, ...]:
        """The three roads that carry most of the route."""
        by_length = sorted(self.road_miles, key=self.road_miles.__getitem__, reverse=True)
        return tuple(by_length[:3])

    def at_mile(self, mile: float) -> Position:
        """Where the truck is, and how long it has driven, at a distance from the start."""
        after = min(bisect_right(self.miles, mile), len(self.miles) - 1)
        before = after - 1
        gap = self.miles[after] - self.miles[before]
        share = min(1.0, (mile - self.miles[before]) / gap) if gap else 0.0

        def blend(a: float, b: float) -> float:
            return a + (b - a) * share

        (lat_a, lon_a), (lat_b, lon_b) = self.points[before], self.points[after]
        return Position(
            point=(blend(lat_a, lat_b), blend(lon_a, lon_b)),
            seconds=blend(self.seconds[before], self.seconds[after]),
        )

    def between(self, start: float, end: float) -> list[tuple[Point, float]]:
        """Every point from one mile to another, with its seconds from the start."""
        inside = range(bisect_right(self.miles, start), bisect_left(self.miles, end))
        first, last = self.at_mile(start), self.at_mile(end)
        return [
            (first.point, first.seconds),
            *((self.points[index], self.seconds[index]) for index in inside),
            (last.point, last.seconds),
        ]


@dataclass(frozen=True)
class RoutingResult:
    routes: tuple[Route, ...]  # Fastest first.
    source: str  # "valhalla" or "osrm"
    notices: tuple[str, ...]  # Things the driver must be told, in plain words.


@dataclass(frozen=True)
class Stop:
    """A place to route to or from."""

    point: Point
    is_detour: bool = False  # Detour points move to the nearest main road.


# Asks a routing service for one or more routes between two stops.
FetchRoutes = Callable[[Stop, Stop, int], list[Route]]


def checkpoint_miles(length: float, interval: int) -> list[float]:
    """Mile 0, every `interval` miles, and the destination.

    A regular checkpoint within 0.1 miles of the destination is left out.
    """
    regular = [float(mile) for mile in range(0, int(length) + 1, interval)]
    return [mile for mile in regular if mile == 0 or length - mile > 0.1] + [length]


def find_routes(origin: Point, destination: Point, load_lb: float) -> RoutingResult:
    """Return up to three distinct routes, using the backup service if needed."""

    def fetch_truck_routes(start: Stop, end: Stop, alternates: int) -> list[Route]:
        return _fetch_valhalla(start, end, alternates, load_lb)

    try:
        routes = _distinct_routes(fetch_truck_routes, origin, destination)
        source, notices = "valhalla", []
    except (TripTooLong, RoutingUnavailable) as problem:
        routes = _distinct_routes(_fetch_osrm, origin, destination)
        too_long = isinstance(problem, TripTooLong)
        source = "osrm"
        notices = [CAR_ROUTES_TOO_LONG if too_long else CAR_ROUTES_SERVICE_DOWN]

    if len(routes) < WANTED_ROUTES:
        found = (
            "1 route was" if len(routes) == 1 else f"{len(routes)} clearly different routes were"
        )
        notices.append(f"Only {found} found for this trip.")
    return RoutingResult(routes=tuple(routes), source=source, notices=tuple(notices))


# --- Choosing distinct routes -------------------------------------------------


def _distinct_routes(fetch: FetchRoutes, origin: Point, destination: Point) -> list[Route]:
    """The service's own routes, topped up with detours until there are three."""
    start, end = Stop(origin), Stop(destination)
    offered = fetch(start, end, WANTED_ROUTES - 1)

    chosen: list[Route] = []
    _add_distinct(chosen, sorted(offered, key=lambda r: r.travel_seconds))
    for share in DETOUR_SHARES:
        if len(chosen) >= WANTED_ROUTES:
            break
        # Try the most different detour first. A route that avoids the same road is
        # more use in a storm than one that is a few minutes quicker.
        detours = _detours(fetch, start, end, chosen[0], share)
        _add_distinct(chosen, sorted(detours, key=lambda r: _most_shared(r, chosen)))
    return sorted(chosen, key=lambda r: r.travel_seconds)


def _add_distinct(chosen: list[Route], candidates: Iterable[Route]) -> None:
    """Add candidates, in the order given, that are really different and sensible."""
    for route in candidates:
        if len(chosen) >= WANTED_ROUTES:
            return
        if not chosen or _is_worth_showing(route, chosen):
            chosen.append(route)


def _is_worth_showing(route: Route, chosen: list[Route]) -> bool:
    # The fastest route sets the standard. If it has to leave the highway and come
    # back somewhere, the others may have to as well.
    fastest = min(chosen, key=lambda r: r.travel_seconds)
    return (
        route.travel_seconds <= MAX_SLOWDOWN * fastest.travel_seconds
        and retraced_miles(route) <= retraced_miles(fastest) + MAX_EXTRA_RETRACED_MILES
        and _most_shared(route, chosen) <= MAX_SHARED
    )


def _most_shared(route: Route, chosen: list[Route]) -> float:
    return max(shared_share(route, other) for other in chosen)


def _detours(
    fetch: FetchRoutes, start: Stop, end: Stop, fastest: Route, share: float
) -> list[Route]:
    """Routes that pass to the left and to the right of the middle of the fastest.

    Each half is requested on its own. Valhalla limits the total distance between
    stops, and a detour point can push a long trip over it: Chicago to Denver fails.
    """
    middle = fastest.at_mile(fastest.length_miles / 2).point
    offset = share * distance_miles(start.point, end.point)
    stops = [
        Stop(offset_sideways(middle, start.point, end.point, side), is_detour=True)
        for side in (offset, -offset)
    ]
    halves = [half for stop in stops for half in ((start, stop), (stop, end))]

    def fetch_half(half: tuple[Stop, Stop]) -> Route | None:
        try:
            return fetch(*half, 0)[0]
        except (NoRouteFound, RoutingUnavailable, TripTooLong):
            return None  # The point may be in a lake. A detour is a bonus, not a need.

    with ThreadPoolExecutor(max_workers=len(halves)) as pool:
        left_in, left_out, right_in, right_out = pool.map(fetch_half, halves)
    pairs = ((left_in, left_out), (right_in, right_out))
    return [_join(first, second) for first, second in pairs if first and second]


def _join(first: Route, second: Route) -> Route:
    """Drive one route and then the other. The second starts where the first ends."""
    road_miles = dict(first.road_miles)
    for road, miles in second.road_miles.items():
        road_miles[road] = road_miles.get(road, 0.0) + miles
    return Route(
        points=first.points + second.points[1:],
        miles=first.miles + tuple(first.length_miles + mile for mile in second.miles[1:]),
        seconds=first.seconds + tuple(first.travel_seconds + s for s in second.seconds[1:]),
        road_miles=road_miles,
    )


# Routes are compared by the small squares of land they cross. Squares are about
# 110 m tall, and neighbours count too, so both sides of a highway match but a
# parallel road a few blocks away does not.
_SAMPLE_MILES = 0.05
_SQUARES_PER_DEGREE = 1000

_Square = tuple[int, int]


@lru_cache(maxsize=16)  # Each route is compared several times while choosing.
def _squares(route: Route) -> list[_Square]:
    """The square the route is in at every 0.05 miles."""
    squares = []
    index = 0
    for step in range(int(route.length_miles / _SAMPLE_MILES) + 1):
        while route.miles[index + 1] < step * _SAMPLE_MILES:
            index += 1
        gap = route.miles[index + 1] - route.miles[index]
        share = (step * _SAMPLE_MILES - route.miles[index]) / gap if gap else 0.0
        (lat_a, lon_a), (lat_b, lon_b) = route.points[index], route.points[index + 1]
        squares.append(
            (
                round((lat_a + (lat_b - lat_a) * share) * _SQUARES_PER_DEGREE),
                round((lon_a + (lon_b - lon_a) * share) * _SQUARES_PER_DEGREE),
            )
        )
    return squares


def _around(square: _Square) -> list[_Square]:
    row, column = square
    return [(row + r, column + c) for r in (-1, 0, 1) for c in (-1, 0, 1)]


def shared_share(route: Route, other: Route) -> float:
    """How much of `route`, from 0 to 1, runs on the same road as `other`."""
    other_squares = set(_squares(other))
    squares = _squares(route)
    shared = sum(any(near in other_squares for near in _around(square)) for square in squares)
    return shared / len(squares)


def retraced_miles(route: Route) -> float:
    """Miles that pass somewhere the route has already been, over 2 miles earlier."""
    first_visit: dict[_Square, int] = {}
    samples_apart = 2 / _SAMPLE_MILES
    retraced = 0
    for step, square in enumerate(_squares(route)):
        retraced += any(
            step - first_visit.get(near, step) > samples_apart for near in _around(square)
        )
        first_visit.setdefault(square, step)
    return retraced * _SAMPLE_MILES


# --- Routing services ---------------------------------------------------------


def _fetch_valhalla(start: Stop, end: Stop, alternates: int, load_lb: float) -> list[Route]:
    """Truck routes for the loaded weight."""
    query = {
        "locations": [_valhalla_location(start), _valhalla_location(end)],
        "costing": "truck",
        "costing_options": {
            "truck": {"weight": round((load_lb + EMPTY_TRUCK_LB) / POUNDS_PER_METRIC_TON, 2)}
        },
        "units": "miles",
        "alternates": alternates,
    }
    status, body = _request_json("POST", VALHALLA_URL, json=query)
    if status != 200:
        code = body.get("error_code")
        if code == 154:
            raise TripTooLong
        if code in (170, 171, 442):  # Unconnected regions, no road nearby, no path.
            raise NoRouteFound
        raise RoutingUnavailable(f"Valhalla returned {status}, error code {code}")
    return _parse_valhalla(body)


def _parse_valhalla(body: dict) -> list[Route]:
    trips = [body["trip"], *(alternate["trip"] for alternate in body.get("alternates", []))]
    return [_from_valhalla(trip) for trip in trips]


def _valhalla_location(stop: Stop) -> dict:
    lat, lon = stop.point
    location: dict = {"lat": lat, "lon": lon}
    if stop.is_detour:
        location |= {"radius": 20_000, "search_filter": {"min_road_class": "primary"}}
    return location


def _from_valhalla(trip: dict) -> Route:
    leg = trip["legs"][0]
    stretches = [
        Stretch(
            end_index=manoeuvre["end_shape_index"],
            miles=manoeuvre["length"],
            seconds=manoeuvre["time"],
            road=_road_name(next(iter(manoeuvre.get("street_names", [])), "")),
        )
        for manoeuvre in leg["maneuvers"]
    ]
    return build_route(decode_polyline(leg["shape"], precision=6), stretches)


def _fetch_osrm(start: Stop, end: Stop, alternates: int) -> list[Route]:
    """Car routes. OSRM has no truck option on its public server."""
    coordinates = ";".join(f"{stop.point[1]},{stop.point[0]}" for stop in (start, end))
    options = {
        "alternatives": alternates or "false",
        "overview": "false",
        "steps": "true",
        "geometries": "polyline",
    }
    status, body = _request_json("GET", f"{OSRM_URL}/{coordinates}", params=options)
    if body.get("code") in ("NoRoute", "NoSegment"):
        raise NoRouteFound
    if status != 200:
        raise RoutingUnavailable(f"OSRM returned {status}, code {body.get('code')}")
    return [_from_osrm(route) for route in body["routes"]]


def _from_osrm(route: dict) -> Route:
    points: list[Point] = []
    stretches = []
    for step in route["legs"][0]["steps"]:
        shape = decode_polyline(step["geometry"], precision=5)
        # Each step repeats the point where the one before it ended.
        points += shape[1:] if points and shape[0] == points[-1] else shape
        stretches.append(
            Stretch(
                end_index=len(points) - 1,
                miles=step["distance"] / METERS_PER_MILE,
                seconds=step["duration"],
                road=_road_name(step.get("ref") or step["name"]),
            )
        )
    return build_route(points, stretches)


def _request_json(method: str, url: str, **options) -> tuple[int, dict]:
    """Call a routing service and return its status and JSON body."""
    try:
        response = requests.request(method, url, timeout=TIMEOUT_SECONDS, **options)
        return response.status_code, response.json()
    except requests.RequestException as error:  # Includes timeouts and bodies that aren't JSON.
        # The full error holds the address, and with it the places in the trip.
        raise RoutingUnavailable(type(error).__name__) from error


def build_route(points: list[Point], stretches: list[Stretch]) -> Route:
    """Spread each stretch's miles and seconds over its points.

    The router's own length and time are kept at the end of every stretch, so an
    ETA uses the speed of the road being driven and not an average for the trip.
    """
    miles, seconds = [0.0], [0.0]
    road_miles: dict[str, float] = {}
    start_index = 0
    for stretch in stretches:
        shape = points[start_index : stretch.end_index + 1]
        distances = list(accumulate(distance_miles(a, b) for a, b in pairwise(shape)))
        total = distances[-1] if distances else 0.0
        shares = [distance / total for distance in distances] if total else [1.0] * len(distances)

        start_miles, start_seconds = miles[-1], seconds[-1]
        miles += [start_miles + stretch.miles * share for share in shares]
        seconds += [start_seconds + stretch.seconds * share for share in shares]
        if stretch.road:
            road_miles[stretch.road] = road_miles.get(stretch.road, 0.0) + stretch.miles
        start_index = stretch.end_index
    return Route(tuple(points), tuple(miles), tuple(seconds), road_miles)


def _road_name(name: str) -> str:
    """Shorten "I 88 West" or "I 88; IL 110" to "I 88", so its miles add up in one place."""
    first = name.split(";")[0].strip()
    return re.sub(r"\s+(North|South|East|West|Expr|Truck)$", "", first)
