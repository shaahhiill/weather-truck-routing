"""Geometry on the Earth's surface. Points are (latitude, longitude) in degrees."""

import math

Point = tuple[float, float]

_EARTH_RADIUS_MILES = 3958.8
_MILES_PER_DEGREE = math.radians(1) * _EARTH_RADIUS_MILES


def distance_miles(a: Point, b: Point) -> float:
    """Great-circle (haversine) distance."""
    lat_a, lat_b = math.radians(a[0]), math.radians(b[0])
    half_lat = (lat_b - lat_a) / 2
    half_lon = math.radians(b[1] - a[1]) / 2
    h = math.sin(half_lat) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lon) ** 2
    return 2 * _EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def decode_polyline(text: str, precision: int) -> list[Point]:
    """Decode an encoded polyline. Valhalla uses precision 6 and OSRM uses 5."""
    scale = 10**precision
    values: list[int] = []
    value = shift = 0
    for character in text:
        chunk = ord(character) - 63
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk < 0x20:  # The last chunk of this number.
            values.append(~(value >> 1) if value & 1 else value >> 1)
            value = shift = 0

    # Numbers alternate latitude, longitude. Each is a step from the point before.
    points: list[Point] = []
    lat = lon = 0
    for lat_step, lon_step in zip(values[::2], values[1::2], strict=True):
        lat += lat_step
        lon += lon_step
        points.append((lat / scale, lon / scale))
    return points


def offset_sideways(origin: Point, start: Point, end: Point, miles: float) -> Point:
    """Move `origin` at right angles to the line from start to end.

    Positive miles go to the left of the direction of travel. Uses flat-map
    maths, which is close enough for choosing where to look for a road.
    """
    east_scale = math.cos(math.radians(origin[0]))
    north = end[0] - start[0]
    east = (end[1] - start[1]) * east_scale
    length = math.hypot(north, east)
    degrees = miles / _MILES_PER_DEGREE
    return (
        origin[0] + degrees * east / length,
        origin[1] - degrees * north / length / east_scale,
    )
