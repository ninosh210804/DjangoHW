"""Constants of the auths app."""

from datetime import timedelta

NAME_MAX_LENGTH = 50

EMAIL_REQUIRED_ERROR = 'The email must be set.'
SUPERUSER_STAFF_ERROR = 'Superuser must have is_staff=True.'
SUPERUSER_FLAG_ERROR = 'Superuser must have is_superuser=True.'
EMAIL_TAKEN_ERROR = 'A user with this email already exists.'
# One message for a wrong email, a wrong password and an inactive user.
INVALID_LOGIN_ERROR = 'Invalid email or password.'

# JWT (Simple JWT) token lifetimes.
ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)
REFRESH_TOKEN_LIFETIME = timedelta(days=1)

# The tokens come in the response headers, not in the body.
ACCESS_TOKEN_HEADER = 'X-Access-Token'
REFRESH_TOKEN_HEADER = 'X-Refresh-Token'
