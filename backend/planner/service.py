"""Plans a trip: joins routing, weather, risk and the recommendation.

Returns plain data that is ready to send as JSON. No Django code.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from planner.corridor import choose_interval, corridor_places, forecast_place
from planner.geo import Point, simplify
from planner.recommend import RiskSummary, RouteOption, midpoints, recommend, summarise_risk
from planner.risk import Assessment, Level, assess
from planner.routing import (
    CAR_ROUTES_SERVICE_DOWN,
    Route,
    RoutingResult,
    checkpoint_miles,
    find_routes,
)
from planner.weather import (
    HOUR,
    Cache,
    Forecast,
    Weather,
    ceil_hour,
    fetch_forecasts,
    floor_hour,
    forecast_end,
)

SLIDER_HOURS = 48
ROUTE_CACHE_SECONDS = 30 * 60
DRAWING_TOLERANCE_MILES = 0.02  # About 30 m: too small to see at trip scale.


class TripPastForecast(Exception):
    """The truck would still be driving when the forecast ends."""

    def __init__(self, end: datetime) -> None:
        super().__init__(f"The forecast ends at {end.isoformat()}")
        self.end = end


@dataclass(frozen=True)
class TripRequest:
    origin: Point
    destination: Point
    departure: datetime
    load_lb: float
    interval_miles: int


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    position: Point
    eta: datetime
    weather: Weather
    risk: Assessment


def plan_trip(trip: TripRequest, now: datetime, cache: Cache) -> dict:
    """Build the whole plan. Raises the errors of the routing and weather modules."""
    last_hour = forecast_end(now)
    if trip.departure > last_hour:
        raise TripPastForecast(last_hour)

    routing = _find_routes(trip, cache)
    routes = routing.routes
    if _arrival(trip, routes[0]) > last_hour:  # The fastest route is first.
        raise TripPastForecast(last_hour)

    interval = choose_interval(routes, trip.interval_miles)
    first_hour = floor_hour(trip.departure)
    slider_end = ceil_hour(trip.departure + timedelta(hours=SLIDER_HOURS))
    needed_until = max(slider_end, *(ceil_hour(_arrival(trip, route)) for route in routes))
    forecasts = fetch_forecasts(
        _places(routes, interval), first_hour, min(needed_until, last_hour), cache
    )

    checkpoints = [_checkpoints(trip, route, interval, forecasts) for route in routes]
    options = [
        RouteOption(
            id=f"route-{number}",
            travel_seconds=route.travel_seconds,
            risk=summarise_risk([c.mile for c in stops], [c.risk.level for c in stops]),
        )
        for number, (route, stops) in enumerate(zip(routes, checkpoints, strict=True), start=1)
    ]
    best = recommend(options)

    notices = list(routing.notices)
    if interval != trip.interval_miles:
        notices.append(
            f"Weather is checked every {interval} miles instead of {trip.interval_miles}, "
            "to stay within the weather service's free limit."
        )
    if any(option.risk.unknown_miles > 0 for option in options):
        notices.append(
            'Part of these routes has no forecast. Those miles are marked "No forecast", '
            "which does not mean they are safe."
        )
    if slider_end > last_hour:
        notices.append(
            f"The forecast ends less than {SLIDER_HOURS} hours after departure. "
            'Later hours on the map show "No forecast".'
        )

    return {
        "departure": _iso(trip.departure),
        "load_lb": trip.load_lb,
        "interval_miles": interval,
        "source": routing.source,
        "notices": notices,
        "recommendation": {
            "route_id": best.ranked_ids[0],
            "ranked_ids": best.ranked_ids,
            "do_not_depart": best.do_not_depart,
            "reason": best.reason,
            "forecast_note": best.forecast_note,
        },
        "routes": [
            _route_json(trip, route, option, stops)
            for route, option, stops in zip(routes, options, checkpoints, strict=True)
        ],
        "heatmap": _heatmap_json(forecasts, first_hour, slider_end),
    }


def _find_routes(trip: TripRequest, cache: Cache) -> RoutingResult:
    """Routes depend only on the places and the load, so a new time or interval reuses them."""
    key = f"routes:{trip.origin}:{trip.destination}:{trip.load_lb}".replace(" ", "")
    cached = cache.get_many([key])
    if key in cached:
        return cached[key]
    routing = find_routes(trip.origin, trip.destination, trip.load_lb)
    # Don't hold on to car routes after the truck service comes back.
    if CAR_ROUTES_SERVICE_DOWN not in routing.notices:
        cache.set_many({key: routing}, ROUTE_CACHE_SECONDS)
    return routing


def _arrival(trip: TripRequest, route: Route) -> datetime:
    return trip.departure + timedelta(seconds=route.travel_seconds)


def _places(routes: Sequence[Route], interval: int) -> list[Point]:
    """Every place that needs a forecast. Checkpoints and the heatmap share them."""
    near_checkpoints = [
        forecast_place(route.at_mile(mile).point)
        for route in routes
        for mile in checkpoint_miles(route.length_miles, interval)
    ]
    return list(dict.fromkeys(near_checkpoints + corridor_places(routes)))


def _checkpoints(
    trip: TripRequest, route: Route, interval: int, forecasts: dict[Point, Forecast]
) -> list[Checkpoint]:
    """Each checkpoint with the weather for the moment the truck reaches it."""
    checkpoints = []
    for mile in checkpoint_miles(route.length_miles, interval):
        position = route.at_mile(mile)
        eta = trip.departure + timedelta(seconds=position.seconds)
        forecast = forecasts.get(forecast_place(position.point))
        weather = forecast.at(eta) if forecast else Weather()
        risk = assess(weather.wind_mph, weather.rain_in_hr, weather.snow_in_hr, trip.load_lb)
        checkpoints.append(Checkpoint(mile, position.point, eta, weather, risk))
    return checkpoints


# --- JSON ---------------------------------------------------------------------


def _iso(time: datetime) -> str:
    return time.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _level_name(level: Level | None) -> str | None:
    return None if level is None else level.name.lower()


def _route_json(
    trip: TripRequest, route: Route, option: RouteOption, checkpoints: Sequence[Checkpoint]
) -> dict:
    risk: RiskSummary = option.risk
    return {
        "id": option.id,
        "length_miles": round(route.length_miles, 1),
        "travel_seconds": round(route.travel_seconds),
        "arrival": _iso(_arrival(trip, route)),
        "main_roads": route.main_roads,
        "miles_by_level": {
            _level_name(level): round(miles, 1) for level, miles in risk.miles_by_level.items()
        },
        "unknown_miles": round(risk.unknown_miles, 1),
        "average_risk": None if risk.average_risk is None else round(risk.average_risk, 2),
        "worst_level": _level_name(risk.worst_level),
        "checkpoints": [_checkpoint_json(checkpoint) for checkpoint in checkpoints],
        **_drawing_json(route, [checkpoint.mile for checkpoint in checkpoints]),
    }


def _checkpoint_json(checkpoint: Checkpoint) -> dict:
    lat, lon = checkpoint.position
    return {
        "mile": round(checkpoint.mile, 1),
        "lat": round(lat, 5),
        "lon": round(lon, 5),
        "eta": _iso(checkpoint.eta),
        "wind_mph": checkpoint.weather.wind_mph,
        "gust_mph": checkpoint.weather.gust_mph,
        "rain_in_hr": checkpoint.weather.rain_in_hr,
        "snow_in_hr": checkpoint.weather.snow_in_hr,
        "level": _level_name(checkpoint.risk.level),
        "causes": checkpoint.risk.causes,
        "raised_by_load": checkpoint.risk.raised_by_load,
    }


def _drawing_json(route: Route, miles: Sequence[float]) -> dict:
    """The simplified line, and where each checkpoint's stretch of it starts and ends.

    `line` is [lon, lat, seconds from departure], so the map can also place the
    truck at any time. Stretch i of `segments` takes the level of checkpoint i.
    """
    line: list[tuple[float, float, int]] = []
    segments: list[tuple[int, int]] = []
    edges = [0.0, *midpoints(miles), route.length_miles]
    for start, end in zip(edges, edges[1:], strict=False):
        first = len(line) - 1 if line else 0  # Stretches share the point where they meet.
        points = route.between(start, end)
        kept = simplify([point for point, _ in points], DRAWING_TOLERANCE_MILES)
        for index in kept[1:] if line else kept:
            (lat, lon), seconds = points[index]
            line.append((round(lon, 5), round(lat, 5), round(seconds)))
        segments.append((first, len(line) - 1))
    return {"line": line, "segments": segments}


def _heatmap_json(
    forecasts: dict[Point, Forecast], first_hour: datetime, last_hour: datetime
) -> dict:
    """Hourly values for every place, padded with None where the forecast ends early."""
    hours = math.ceil((last_hour - first_hour) / HOUR) + 1

    def padded(series: Sequence[float | None]) -> list[float | None]:
        return [*series[:hours], *[None] * (hours - len(series))]

    return {
        "start": _iso(first_hour),
        "hours": hours,
        "places": list(forecasts),
        "wind_mph": [padded(forecast.wind_mph) for forecast in forecasts.values()],
        "rain_in_hr": [padded(forecast.rain_in_hr) for forecast in forecasts.values()],
        "snow_in_hr": [padded(forecast.snow_in_hr) for forecast in forecasts.values()],
    }
