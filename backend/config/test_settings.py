"""Settings for the test run: the real settings, without needing a secret key."""

import os

os.environ.setdefault("DEBUG", "1")

from config.settings import *  # noqa: E402, F403
