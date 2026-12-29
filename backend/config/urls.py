"""Top-level URL routes. The whole API lives under /api/."""

from django.urls import include, path

urlpatterns = [path("api/", include("planner.urls"))]
