"""Checks what the browser sends to /api/plan."""

import math
from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

from planner.corridor import INTERVALS
from planner.geo import distance_miles
from planner.service import TripRequest

MAX_LOAD_LB = 80_000
SAME_PLACE_MILES = 0.5
# Allows for the time it takes to fill in the form after choosing "now".
PAST_GRACE = timedelta(minutes=5)


class CoordinateField(serializers.FloatField):
    """A number of degrees. DRF's own limits let "nan" through, so it is refused here."""

    def to_internal_value(self, data: object) -> float:
        value = super().to_internal_value(data)
        if not math.isfinite(value):
            self.fail("invalid")
        return value


class PlaceSerializer(serializers.Serializer):
    lat = CoordinateField(min_value=-85, max_value=85)
    lon = CoordinateField(min_value=-180, max_value=180)

    def to_internal_value(self, data: object) -> tuple[float, float]:
        value = super().to_internal_value(data)
        return value["lat"], value["lon"]


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField()
    load_lb = serializers.IntegerField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "min_value": "Enter a load from 0 to 80,000 lb.",
            "max_value": "Enter a load from 0 to 80,000 lb.",
        },
    )
    interval_miles = serializers.ChoiceField(choices=INTERVALS)

    def validate_departure(self, departure: datetime) -> datetime:
        if departure < timezone.now() - PAST_GRACE:
            raise serializers.ValidationError("Choose a departure time that is not in the past.")
        return departure

    def validate(self, attrs: dict) -> TripRequest:
        if distance_miles(attrs["origin"], attrs["destination"]) < SAME_PLACE_MILES:
            raise serializers.ValidationError(
                {"destination": "Choose a destination that is different from the origin."}
            )
        return TripRequest(**attrs)
