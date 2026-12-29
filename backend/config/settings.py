"""Django settings.

Everything that differs between a laptop, Vercel and Render comes from
environment variables, so the same code runs unchanged in all three.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Off unless explicitly enabled, so a forgotten variable is safe in production.
DEBUG = os.environ.get("DEBUG", "").lower() in {"1", "true"}

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set SECRET_KEY, or set DEBUG=1 for local development.")
    SECRET_KEY = "local-development-only"

# Comma-separated. With DEBUG on, Django also accepts localhost when this is empty.
ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get("ALLOWED_HOSTS", "").split(",") if host.strip()
]

INSTALLED_APPS = ["rest_framework", "planner"]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Nothing is stored: every plan is worked out from live routing and weather data.
DATABASES = {}

# Saves repeat calls to the routing, weather and search services. It lives in
# memory and can vanish at any time, so nothing may depend on it.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

# The API has no user accounts, so DRF's login support is switched off.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "planner.views.handle_error",
    # Per visitor. One plan can use most of a minute's free weather requests, so a
    # script calling it in a loop would block everyone. Each server keeps its own
    # count, so this slows abuse down and is not an exact limit.
    "DEFAULT_THROTTLE_RATES": {"plan": "20/minute", "search": "120/minute"},
}

# Django's default ("same-origin") hides the referrer from other sites, and
# OpenStreetMap can refuse map tiles requested without one.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# All times are stored and calculated in UTC. The browser converts for display.
USE_TZ = True
TIME_ZONE = "UTC"
