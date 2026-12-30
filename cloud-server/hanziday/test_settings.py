"""Settings for "manage.py test --settings hanziday.test_settings"."""

import os

os.environ.setdefault("DJANGO_DEBUG", "1")

from .settings import *
from .settings import LOGGING, MIDDLEWARE

# The real hasher is slow on purpose; the tests create many accounts.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]
LOGGING = {**LOGGING, "loggers": {"django": {"level": "ERROR"}}}
