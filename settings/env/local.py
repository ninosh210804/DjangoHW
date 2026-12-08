"""Local development: DEBUG on, SQLite database."""

from settings.base import *  # noqa: F403
from settings.base import BASE_DIR

DEBUG = True

# The emails are printed to the console (no real SMTP server).
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    },
}
