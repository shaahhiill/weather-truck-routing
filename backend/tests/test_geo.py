"""Distances, polyline decoding and sideways offsets."""

import pytest

from planner.geo import decode_polyline, distance_miles, offset_sideways, simplify

CHICAGO = (41.8781, -87.6298)
DENVER = (39.7392, -104.9903)


def test_distance():
    # One degree of latitude is about 69.1 miles anywhere.
    assert distance_miles((40, -100), (41, -100)) == pytest.approx(69.1, abs=0.05)
    assert distance_miles(CHICAGO, DENVER) == pytest.approx(916, abs=3)
    assert distance_miles(CHICAGO, CHICAGO) == 0


def test_decode_polyline():
    # The worked example from Google's description of the format.
    text = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"

    assert decode_polyline(text, 5) == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    assert decode_polyline(text, 6)[0] == (3.85, -12.02)
    assert decode_polyline("", 5) == []


@pytest.mark.parametrize(("miles", "is_north"), [(50, True), (-50, False)])
def test_offset_is_to_the_left_and_the_right_distance(miles, is_north):
    # Heading east, left is north.
    moved = offset_sideways((40, -100), (40, -101), (40, -99), miles)

    assert (moved[0] > 40) is is_north
    assert moved[1] == pytest.approx(-100)
    assert distance_miles((40, -100), moved) == pytest.approx(50, rel=0.001)


def test_offset_is_at_right_angles_on_a_diagonal():
    origin, start, end = (40.0, -100.0), (39.5, -101.0), (40.5, -99.0)
    moved = offset_sideways(origin, start, end, 30)

    # At right angles, the moved point is as far from the start as from the end.
    assert distance_miles(start, moved) == pytest.approx(distance_miles(moved, end), rel=0.01)
    assert distance_miles(origin, moved) == pytest.approx(30, rel=0.001)


def test_simplify_drops_only_points_that_are_too_close_to_see():
    # The second point is about 7 m off the line, the fourth about 700 m.
    points = [(40.0, -100.0), (40.00006, -99.99), (40.0, -99.98), (40.0063, -99.97), (40.0, -99.96)]

    assert simplify(points, 0.02) == [0, 2, 3, 4]
    assert simplify(points, 1) == [0, 4]
    assert simplify(points[:2], 1) == [0, 1]


def test_simplify_keeps_the_far_end_of_an_out_and_back():
    assert simplify([(40.0, -100.0), (40.1, -100.0), (40.0, -100.0)], 0.02) == [0, 1, 2]
