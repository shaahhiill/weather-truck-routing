"""HTTP layer: reads requests, returns responses, and turns failures into clear messages.

Every error has the same shape: {"message": "...", "fields": {"departure": "..."}}.
Planning logic lives in the other modules.
"""

import logging

from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import exception_handler

from planner.geocode import SearchUnavailable, search_places
from planner.routing import NoRouteFound, RoutingUnavailable
from planner.serializers import PlanSerializer
from planner.service import TripPastForecast, plan_trip
from planner.weather import WeatherBusy, WeatherUnavailable

logger = logging.getLogger(__name__)

SEARCH_CACHE_SECONDS = 24 * 60 * 60


class PlanThrottle(AnonRateThrottle):
    scope = "plan"  # The rates are in settings.py.


class SearchThrottle(AnonRateThrottle):
    scope = "search"


@api_view(["GET"])
def health(request: Request) -> Response:
    """Report that the API is running. Deliberately calls no third-party service."""
    return Response({"status": "ok"})


@api_view(["GET"])
@throttle_classes([SearchThrottle])
def geocode(request: Request) -> Response:
    """Suggest places for the text in `q`."""
    query = request.query_params.get("q", "").strip().lower()[:200]
    try:
        places = cache.get_or_set(
            f"places:{query.encode().hex()}", lambda: search_places(query), SEARCH_CACHE_SECONDS
        )
    except SearchUnavailable as problem:
        logger.warning("Place search failed: %s", problem)
        return _error("Place search is not responding. Try again in a moment.", 503)
    return Response({"places": places})


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request: Request) -> Response:
    """Plan a trip: routes, checkpoints, the recommendation and heatmap data."""
    form = PlanSerializer(data=request.data)
    if not form.is_valid():
        fields = {name: _first_message(errors) for name, errors in form.errors.items()}
        return _error("Check the trip details and try again.", 400, fields)

    try:
        return Response(plan_trip(form.validated_data, now=timezone.now(), cache=cache))
    except TripPastForecast as problem:
        message = (
            f"The forecast only runs to {problem.end:%B} {problem.end.day}, and this trip "
            "would end after that. Choose an earlier departure."
        )
        return _error(message, 400, {"departure": message})
    except NoRouteFound:
        return _error("No truck route was found between these places.", 404)
    except RoutingUnavailable as problem:
        logger.warning("Routing failed: %s", problem)
        return _error("The routing services are not responding. Try again in a few minutes.", 503)
    except WeatherBusy:
        return _error("The weather service is busy. Wait a minute and try again.", 503)
    except WeatherUnavailable as problem:
        logger.warning("Weather failed: %s", problem)
        return _error("The weather service is not responding. Try again in a few minutes.", 503)


def handle_error(problem: Exception, context: dict) -> Response | None:
    """Give errors raised before a view runs, such as broken JSON, the usual shape."""
    response = exception_handler(problem, context)
    if response is None:
        return None  # Not a client error. Django logs it and answers with a plain 500.
    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        message = "Too many requests. Wait a minute and try again."
    else:
        message = "The request could not be read."
    response.data = {"message": message, "fields": {}}
    return response


def _error(message: str, code: int, fields: dict[str, str] | None = None) -> Response:
    return Response({"message": message, "fields": fields or {}}, status=code)


def _first_message(errors: object) -> str:
    """The first message in DRF's nested lists and dictionaries of errors."""
    while not isinstance(errors, str):
        errors = next(iter(errors.values() if isinstance(errors, dict) else errors))
    return str(errors)
