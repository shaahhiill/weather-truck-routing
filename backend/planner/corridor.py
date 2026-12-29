"""Chooses which places need a forecast: near checkpoints, and around the routes.

The number of places is kept within a budget, because the free weather service
allows about 600 a minute.
"""

import math
from collections.abc import Sequence

from planner.geo import MILES_PER_DEGREE, Point
from planner.routing import Route, checkpoint_miles

INTERVALS = (10, 25, 50)  # Miles between checkpoints.
MAX_CHECKPOINT_PLACES = 350
MAX_CORRIDOR_PLACES = 150

# Checkpoints share a forecast if they round to the same place. 0.05 degrees moves
# a point by at most about 2 miles, which is finer than most forecast models.
PLACE_STEP = 0.05

CORRIDOR_MILES = 30  # How far the heatmap reaches either side of a route.
_GRID_STEPS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0, 1.5, 2.0)  # Degrees between grid points.


def forecast_place(point: Point) -> Point:
    """The place whose forecast is used for this point."""
    return _snap(point[0], PLACE_STEP), _snap(point[1], PLACE_STEP)


def choose_interval(routes: Sequence[Route], wanted: int) -> int:
    """The wanted interval, or the next larger one that stays within the budget."""
    for interval in INTERVALS:
        if interval >= wanted and _count_places(routes, interval) <= MAX_CHECKPOINT_PLACES:
            return interval
    return INTERVALS[-1]


def _count_places(routes: Sequence[Route], interval: int) -> int:
    return len(
        {
            forecast_place(route.at_mile(mile).point)
            for route in routes
            for mile in checkpoint_miles(route.length_miles, interval)
        }
    )


def corridor_places(routes: Sequence[Route]) -> list[Point]:
    """An even grid along and either side of the routes, as fine as the budget allows."""
    # Every 5 miles is close enough together to follow the shape of each route.
    centres = {
        forecast_place(route.at_mile(mile).point)
        for route in routes
        for mile in checkpoint_miles(route.length_miles, 5)
    }
    for step in _GRID_STEPS:
        places = _grid_around(centres, step)
        if len(places) <= MAX_CORRIDOR_PLACES:
            break
    return sorted(places)


def _grid_around(centres: set[Point], step: float) -> set[Point]:
    """Points on a grid of `step` degrees that are close to any centre."""
    # In degrees of latitude. At least one full step, so both sides always get a point.
    reach = max(CORRIDOR_MILES / MILES_PER_DEGREE, step)
    places = set()
    for lat, lon in centres:
        east_scale = math.cos(math.radians(lat))
        rows = range(math.ceil((lat - reach) / step), math.floor((lat + reach) / step) + 1)
        for row in rows:
            half_width = math.sqrt(max(0.0, reach**2 - (row * step - lat) ** 2)) / east_scale
            first = math.ceil((lon - half_width) / step)
            last = math.floor((lon + half_width) / step)
            places |= {
                (_snap(row * step, step), _snap(column * step, step))
                for column in range(first, last + 1)
            }
    return places


def _snap(degrees: float, step: float) -> float:
    return round(round(degrees / step) * step, 2)
