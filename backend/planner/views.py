"""HTTP layer: reads requests and returns responses. Planning logic lives elsewhere."""

from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response


@api_view(["GET"])
def health(request: Request) -> Response:
    """Report that the API is running. Deliberately calls no third-party service."""
    return Response({"status": "ok"})
