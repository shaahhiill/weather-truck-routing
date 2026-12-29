"""Choosing forecast places within the free request limit."""

import pytest

from planner.corridor import (
    MAX_CHECKPOINT_PLACES,
    MAX_CORRIDOR_PLACES,
    choose_interval,
    corridor_places,
    forecast_place,
)
from planner.geo import distance_miles
from planner.routing import Stretch, build_route


def straight(lat, miles):
    """A route heading east along one line of latitude."""
    end = (lat, -120.0 + miles / 53)
    points = [(lat, -120.0), end]
    return build_route(points, [Stretch(1, distance_miles(*points), miles * 60, "I 1")])


def test_forecast_place_is_close():
    place = forecast_place((41.8781, -87.6298))

    assert place == (41.9, -87.65)
    assert distance_miles(place, (41.8781, -87.6298)) < 2.5


@pytest.mark.parametrize(
    ("miles", "wanted", "used"),
    [
        (1000, 10, 10),  # About 300 checkpoints.
        (1000, 25, 25),
        (1000, 50, 50),
        (2000, 10, 25),  # 10 miles would need about 600.
        (2500, 25, 25),
    ],
)
def test_interval_grows_only_when_a_trip_is_too_long(miles, wanted, used):
    routes = [straight(lat, miles) for lat in (39.0, 40.0, 41.0)]

    assert choose_interval(routes, wanted) == used


@pytest.mark.parametrize("miles", [5, 90, 1000, 2500])
def test_corridor_covers_both_sides_within_the_budget(miles):
    routes = [straight(39.0, miles), straight(41.0, miles)]
    places = corridor_places(routes)

    assert len(places) <= MAX_CORRIDOR_PLACES
    assert MAX_CHECKPOINT_PLACES + MAX_CORRIDOR_PLACES <= 600
    assert any(lat < 39 for lat, _ in places)
    assert any(lat > 41 for lat, _ in places)
    # No part of a route is left without a forecast place reasonably close to it.
    for route in routes:
        for tenth in range(11):
            point = route.at_mile(route.length_miles * tenth / 10).point
            assert min(distance_miles(point, place) for place in places) < 65
